#!/usr/bin/env python3
"""Application log (applications.csv) with the "no re-send" rules.

  python tools/tracker.py check  --company "Acme" --role "Junior DevOps" [--url URL]
      exit 0 + "OK"            -> allowed (a second line "REPOST ..." means it was seen before: maybe a ghost job)
      exit 3 + "DUPLICATE ..." -> already sent / skipped / open / waiting: do not prepare it
      exit 3 + "GHOST ..."     -> the candidate marked this job (or company) as fake: never prepare it
  python tools/tracker.py add    --company ... --role ... --url ... --source linkedin
                                 --method "linkedin-easy-apply" --score 8 --folder applications/...
                                 [--status prepared|sent|manual|waiting] [--date-sent YYYY-MM-DD] [--force]
      prints the new id
  python tools/tracker.py update --id 12 [--status S] [--expect S] [--notes "..."] [--method M]
                                 [--date-sent YYYY-MM-DD] [--force]
      --expect S: change the row only if its status is S now (exit 4 otherwise). Used to claim a job right
      before submitting it:  update --id 12 --status manual --expect prepared --notes "submitting"
  python tools/tracker.py show   --id 12        (the row, and other rows for the same job that still block)
  python tools/tracker.py folder --company "Acme" --role "Junior DevOps" [--field devops]
      prints the folder for this job's files, following config.json -> resume_tailoring.folder_layout
  python tools/tracker.py list   [--status prepared] [--days 60]
  python tools/tracker.py doctor               (finds rows that need a look; exit 1 if any)

How long a row blocks the same job (same company + similar role, or the same job URL):
  sent, interview, rejected, offer   same URL: always. Company + role: dedup_days (60) from date_sent.
                                     Changing one of these back to another status needs --force.
  skipped                            dedup_days from date_found.
  prepared                           pending_days (14) from date_found, then the job may be offered again.
  failed, manual, waiting            while the row stays in that status (no expiry).
  ghost                              forever (the job, or the whole company if ghost_jobs.block is "company").
A row whose dates can't be read always blocks (fail closed).
date_sent is set once, when a row first becomes sent; only --date-sent changes it later.

JOB_AGENT_ROOT=<folder> keeps the log in another folder (tests, dry runs).
"""
import argparse
import csv
import datetime as dt
import difflib
import errno
import json
import os
import re
import sys
import time
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT, load_config  # noqa: E402

DATA_ROOT = Path(os.environ.get("JOB_AGENT_ROOT") or ROOT)
CONFIG = json.loads((DATA_ROOT / "config.json").read_text(encoding="utf-8")) \
    if DATA_ROOT != ROOT and (DATA_ROOT / "config.json").exists() else load_config(allow_example=True)
CONFIG = {"dedup_days": 60, "pending_days": 14, **CONFIG}
CSV_PATH = DATA_ROOT / "applications.csv"
FIELDS = ["id", "date_found", "date_sent", "status", "company", "role", "source", "job_url",
          "apply_method", "match_score", "folder", "notes", "company_key", "role_key"]
STATUSES = {"prepared", "sent", "skipped", "manual", "failed", "waiting", "ghost", "interview", "rejected", "offer"}
SENT_LIKE = {"sent", "interview", "rejected", "offer"}
OPEN_NO_EXPIRY = {"failed", "manual", "waiting"}
ADD_STATUSES = ("prepared", "sent", "manual", "waiting")
TEXT_FIELDS = ("company", "role", "source", "job_url", "apply_method", "match_score", "folder", "notes")
GHOST = {"ask_when_reposted": True, "repost_times": 2, "block": "role", **(CONFIG.get("ghost_jobs") or {})}
LAYOUTS = {"date_company_role", "company_role", "field_company_role", "role_company"}

EXIT_DUPLICATE = 3
EXIT_REFUSED = 4

COMPANY_NOISE = re.compile(r"\b(ltd|inc|llc|corp|co|group|israel|technologies|בע\"?מ|בעמ)\b", re.I)
TRACKING_PARAMS = re.compile(
    r"^(utm_.*|gh_src|gh_jid_src|trk|trackingid|refid|ref|src|source|lipi|origin|fbclid|gclid)$", re.I)


def norm(s):
    s = s.lower().replace("״", '"').replace("׳", "'")
    s = re.sub(r"[^\w\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def company_key(s):
    s = s.replace("״", '"').replace("׳", "'")  # Hebrew gershayim before the noise words
    return norm(COMPANY_NOISE.sub(" ", s))


def role_key(s):
    return norm(s)


def url_key(u):
    if not u:
        return ""
    try:
        p = urlsplit(u.strip())
        host = (p.hostname or "").removeprefix("www.").removeprefix("il.").removeprefix("m.")
    except ValueError:  # e.g. an unbalanced "[" in the host
        return u.strip().lower()
    path = p.path.rstrip("/")
    if host == "linkedin.com" or host.endswith(".linkedin.com"):
        m = re.search(r"/jobs/view/(?:[^/]*-)?(\d+)(?:/|$)", path + "/")  # id only, with or without a slug
        if m:
            return f"linkedin/{m.group(1)}"
        q = dict(parse_qsl(p.query))
        if q.get("currentJobId", "").isdigit():
            return f"linkedin/{q['currentJobId']}"
    if host == "comeet.co":
        host = "comeet.com"
    query = urlencode(sorted((k, v) for k, v in parse_qsl(p.query, keep_blank_values=True)
                             if not TRACKING_PARAMS.match(k)))
    frag = p.fragment if p.fragment.startswith(("/", "!/")) else ""  # hash-routed career sites: #/jobs/101
    return urlunsplit(("", host, path, query, frag))


def same_role(a, b):
    if a == b:
        return True
    short, long_ = sorted((a, b), key=len)
    if len(short) >= 10 and short in long_:
        return True
    ta, tb = set(a.split()), set(b.split())
    if ta and tb and len(ta & tb) / len(ta | tb) >= 0.75:  # same words, any order
        return True
    return difflib.SequenceMatcher(None, " ".join(sorted(ta)), " ".join(sorted(tb))).ratio() >= 0.85


def excel_safe(v):
    """Text from job pages must not turn into an Excel formula when the candidate opens the CSV."""
    return "'" + v if v and (v[0] in "=+-@\t\r\n" or v.lstrip()[:1] in ("=", "+", "-", "@")) else v


# ---------- storage ----------

class Locked:
    """One writer at a time. An OS lock on a lock file: the OS releases it if the process dies,
    so a crashed run never leaves a stale lock behind."""

    def __init__(self, timeout=60):
        self.timeout = timeout
        self.path = CSV_PATH.with_name(CSV_PATH.name + ".lock")

    def _try(self):
        if os.name == "nt":
            import msvcrt
            self.f.seek(0)
            msvcrt.locking(self.f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(self.f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)

    def __enter__(self):
        deadline = time.monotonic() + self.timeout
        self.f = open(self.path, "a+b")
        while True:
            try:
                self._try()
                return self
            except OSError:
                if time.monotonic() > deadline:
                    self.f.close()
                    sys.exit("The application log is busy (another run is writing). Try again later.")
                time.sleep(0.1)

    def __exit__(self, *exc):
        try:
            if os.name == "nt":
                import msvcrt
                self.f.seek(0)
                msvcrt.locking(self.f.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.f.fileno(), fcntl.LOCK_UN)
        finally:
            self.f.close()


def _read_rows():
    with CSV_PATH.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, strict=True)
        if reader.fieldnames != FIELDS:
            sys.exit(f"Unexpected columns in {CSV_PATH.name}: {reader.fieldnames}. Not touching it.")
        rows = list(reader)
    seen = set()
    for n, r in enumerate(rows, start=2):
        if None in r or any(v is None for v in r.values()):
            sys.exit(f"{CSV_PATH.name} row {n} has a wrong number of fields. Fix it by hand; not touching it.")
        if not (r["id"].isascii() and r["id"].isdigit()) or r["id"] in seen:
            sys.exit(f"{CSV_PATH.name} row {n}: bad or repeated id {r['id']!r}. Fix it by hand; not touching it.")
        seen.add(r["id"])
    return rows


def load():
    if not CSV_PATH.exists():
        return []
    if CSV_PATH.stat().st_size == 0:
        sys.exit(f"{CSV_PATH.name} is empty (0 bytes). Restore it from a backup before going on.")
    for _ in range(20):
        try:
            return _read_rows()
        except PermissionError:  # being replaced by a writer, or open in Excel
            time.sleep(0.25)
        except UnicodeDecodeError:
            sys.exit(f"{CSV_PATH.name} is not UTF-8 (was it saved from Excel?). Restore it from a backup; not touching it.")
        except csv.Error as e:
            sys.exit(f"{CSV_PATH.name} is damaged ({e}). Fix it by hand; not touching it.")
    sys.exit(f"Could not read {CSV_PATH.name}: it is locked (open in Excel?).")


def save(rows):
    tmp = CSV_PATH.with_name(f"{CSV_PATH.name}.{os.getpid()}.{time.monotonic_ns()}.tmp")
    try:
        with tmp.open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=FIELDS)
            w.writeheader()
            w.writerows(rows)
            f.flush()
            os.fsync(f.fileno())
        for _ in range(20):
            try:
                tmp.replace(CSV_PATH)
                return
            except PermissionError:  # a reader has it open for a moment, or Excel
                time.sleep(0.25)
            except OSError as e:
                if e.errno != errno.EBUSY:
                    raise
                time.sleep(0.25)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    tmp.unlink(missing_ok=True)
    sys.exit(f"Could not write {CSV_PATH.name}: it is locked (open in Excel?). Close it and run again.")


# ---------- rules ----------

def parse_date(s):
    if not isinstance(s, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        return None
    try:
        return dt.date.fromisoformat(s)
    except (TypeError, ValueError):
        return None


def valid_send_date(s):
    d = parse_date(s)
    if not d or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        sys.exit(f"--date-sent must be YYYY-MM-DD (got {s!r}). Many sites show DD/MM/YYYY: convert it.")
    if d > dt.date.today():
        sys.exit(f"--date-sent {s} is in the future")
    return d.isoformat()


def _keys(r):
    ck = company_key(r["company"]) if r.get("company") else r.get("company_key", "")
    rk = role_key(r["role"]) if r.get("role") else r.get("role_key", "")
    return ck, rk


def matches(r, company, role, url):
    uk = url_key(url)
    if uk and uk == url_key(r.get("job_url", "")):
        return "url"
    ck = company_key(company)
    rck, rrk = _keys(r)
    if ck and ck == rck and same_role(role_key(role), rrk):
        return "company+role"
    return None


def blocks(r, today, same_url=False):
    """Is this (non-ghost) row still blocking a new application to the same job?"""
    st = r["status"]
    if st in OPEN_NO_EXPIRY or st not in STATUSES:
        return True
    sent = parse_date(r.get("date_sent", ""))
    if r.get("date_sent") and not sent:
        return True  # unreadable date: fail closed
    found = parse_date(r.get("date_found", ""))
    if st in SENT_LIKE:
        if same_url:
            return True
        ref = sent or found
        return not ref or (today - ref).days < CONFIG["dedup_days"]
    if sent and (today - sent).days < CONFIG["dedup_days"]:
        return True  # it was sent once, whatever happened to the row later
    if not found:
        return True
    window = CONFIG["pending_days"] if st == "prepared" else CONFIG["dedup_days"]
    return (today - found).days < window


def blocking_rows(rows, company, role, url, skip_id=None):
    today = dt.date.today()
    hits = []
    for r in rows:
        if r["status"] == "ghost" or (skip_id and r.get("id") == skip_id):
            continue  # ghosts: ghost_rows
        how = matches(r, company, role, url)
        if how and blocks(r, today, same_url=(how == "url")):
            hits.append(r)
    return hits


def ghost_rows(rows, company, role, url):
    ck = company_key(company)
    return [r for r in rows if r["status"] == "ghost" and (
        matches(r, company, role, url) or (GHOST.get("block") == "company" and ck and ck == _keys(r)[0]))]


def earlier_sightings(rows, company, role, url):
    """Earlier rows of the same job outside the blocking windows: the posting keeps coming back."""
    return [r for r in rows if r["status"] != "ghost" and matches(r, company, role, url)]


def find(rows, rid):
    for r in rows:
        if r["id"] == str(rid).strip():
            return r
    sys.exit(f"id {rid} not found")


def doctor(rows):
    problems = []
    today = dt.date.today()
    for r in rows:
        i, st = r["id"], r["status"]
        if st not in STATUSES:
            problems.append(f"id {i}: unknown status {st!r}")
        if st in SENT_LIKE and not parse_date(r["date_sent"]):
            problems.append(f"id {i}: {st} but no valid date_sent ({r['date_sent']!r})")
        if st not in SENT_LIKE and st != "ghost" and r["date_sent"]:
            problems.append(f"id {i}: status {st} but has date_sent {r['date_sent']} (was it sent?)")
        found = parse_date(r["date_found"])
        if not found:
            problems.append(f"id {i}: bad date_found {r['date_found']!r}")
        elif st in ("prepared", "failed") and (today - found).days > 30:
            problems.append(f"id {i}: {st} for {(today - found).days} days: send, skip or park it (waiting)")
        if st == "manual" and "submitting" in r["notes"].split(" | ")[-1]:
            problems.append(f"id {i}: a submit was started and never confirmed: check the site / the Sent folder")
        if r["folder"]:
            folder = DATA_ROOT / r["folder"].replace("\\", "/")
            if not folder.is_dir():
                problems.append(f"id {i}: folder missing: {r['folder']}")
            elif st in ("prepared", "failed") and not any(folder.glob("*.pdf")):
                problems.append(f"id {i}: no resume PDF in {r['folder']}")
    return problems


WIN_RESERVED = re.compile(r"(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])", re.I)


def safe_part(s, n=60):
    """One folder name from untrusted text (company or role from a posting): no separators, no '..', no device names."""
    s = re.sub(r'[<>:"/\\|?*\x00-\x1f\x7f]', "-", s).strip(" .")
    s = s[:n].rstrip(" .") or "unknown"
    if WIN_RESERVED.fullmatch(s.split(".", 1)[0].strip()):
        s = "_" + s
    return s


def job_folder(company, role, field="", date=""):
    """applications/<...> for one job's files, in the layout the candidate chose."""
    if date and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        raise ValueError("date must look like 2026-01-31")
    day = dt.date.fromisoformat(date).isoformat() if date else dt.date.today().isoformat()
    layout = (CONFIG.get("resume_tailoring") or {}).get("folder_layout", "date_company_role")
    c, r = safe_part(company), safe_part(role)
    parts = {"company_role": [c, r, day], "field_company_role": [safe_part(field or CONFIG.get("field") or "general"), c, r, day],
             "role_company": [r, c, day]}.get(layout, [f"{day}_{c}_{r}"])
    return "applications/" + "/".join(parts)


# ---------- commands ----------

def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(allow_abbrev=False)
    sub = ap.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("check", allow_abbrev=False)
    c.add_argument("--company", required=True)
    c.add_argument("--role", required=True)
    c.add_argument("--url", default="")

    a = sub.add_parser("add", allow_abbrev=False)
    for f in ("company", "role"):
        a.add_argument(f"--{f}", required=True)
    for f in ("url", "source", "method", "score", "folder", "notes"):
        a.add_argument(f"--{f}", default="")
    a.add_argument("--status", default="prepared", choices=ADD_STATUSES)
    a.add_argument("--date-sent", default=None, help="real send date (YYYY-MM-DD), with --status sent")
    a.add_argument("--force", action="store_true", help="add even if it is a duplicate")

    u = sub.add_parser("update", allow_abbrev=False)
    u.add_argument("--id", required=True)
    u.add_argument("--status", choices=sorted(STATUSES))
    u.add_argument("--expect", choices=sorted(STATUSES), help="only if the status is this now (exit 4 otherwise)")
    u.add_argument("--notes", default=None)
    u.add_argument("--method", default=None)
    u.add_argument("--date-sent", default=None, help="real send date (YYYY-MM-DD)")
    u.add_argument("--force", action="store_true", help="allow changing a sent row back to another status")

    s = sub.add_parser("show", allow_abbrev=False)
    s.add_argument("--id", required=True)

    fo = sub.add_parser("folder", allow_abbrev=False)
    fo.add_argument("--company", required=True)
    fo.add_argument("--role", required=True)
    fo.add_argument("--field", default="")
    fo.add_argument("--date", default="")

    l = sub.add_parser("list", allow_abbrev=False)
    l.add_argument("--status")
    l.add_argument("--days", type=int)

    sub.add_parser("doctor", allow_abbrev=False)

    args = ap.parse_args()

    if args.cmd == "check":
        rows = load()
        ghosts = ghost_rows(rows, args.company, args.role, args.url)
        if ghosts:
            g = ghosts[0]
            print(f"GHOST id={g['id']} company={g['company']} role={g['role']} - marked as a fake job, skip it")
            sys.exit(EXIT_DUPLICATE)
        hits = blocking_rows(rows, args.company, args.role, args.url)
        if hits:
            h = hits[0]
            print(f"DUPLICATE id={h['id']} status={h['status']} company={h['company']} "
                  f"role={h['role']} found={h['date_found']} sent={h['date_sent']}")
            sys.exit(EXIT_DUPLICATE)
        print("OK")
        seen = earlier_sightings(rows, args.company, args.role, args.url)
        if seen and len(seen) + 1 >= int(GHOST.get("repost_times", 2)):
            last = max((r["date_found"] for r in seen), default="")
            print(f"REPOST times={len(seen) + 1} last={last} ids={','.join(r['id'] for r in seen)}"
                  + (" - ask the candidate whether this is a ghost job" if GHOST.get("ask_when_reposted") else ""))

    elif args.cmd == "folder":
        print(job_folder(args.company, args.role, args.field, args.date))

    elif args.cmd == "add":
        if args.date_sent and args.status != "sent":
            sys.exit("--date-sent is only for --status sent")
        date_sent = (valid_send_date(args.date_sent) if args.date_sent else dt.date.today().isoformat()) \
            if args.status == "sent" else ""
        with Locked():
            rows = load()
            hits = ghost_rows(rows, args.company, args.role, args.url) + \
                blocking_rows(rows, args.company, args.role, args.url)
            if hits and not args.force:
                print(f"DUPLICATE id={hits[0]['id']} status={hits[0]['status']} - not added")
                sys.exit(EXIT_DUPLICATE)
            new_id = str(max((int(r["id"]) for r in rows), default=0) + 1)
            row = {
                "id": new_id, "date_found": dt.date.today().isoformat(), "date_sent": date_sent,
                "status": args.status, "company": args.company, "role": args.role,
                "source": args.source, "job_url": args.url, "apply_method": args.method,
                "match_score": args.score, "folder": args.folder, "notes": args.notes,
                "company_key": company_key(args.company), "role_key": role_key(args.role),
            }
            for f in TEXT_FIELDS:
                row[f] = excel_safe(row[f])
            rows.append(row)
            save(rows)
        print(new_id)

    elif args.cmd == "update":
        if args.status is None and args.notes is None and args.method is None and args.date_sent is None:
            ap.error("update needs at least one of --status, --notes, --method, --date-sent")
        date_sent = valid_send_date(args.date_sent) if args.date_sent else None
        with Locked():
            rows = load()
            r = find(rows, args.id)
            old = r["status"]
            new = args.status or old
            if args.expect and old != args.expect:
                print(f"REFUSED id={r['id']} status is {old}, not {args.expect}: someone else changed it")
                sys.exit(EXIT_REFUSED)
            if old in SENT_LIKE and new not in SENT_LIKE and not args.force:
                print(f"REFUSED id={r['id']} was sent (on {r['date_sent']}); use --force only if it was never sent")
                sys.exit(EXIT_REFUSED)
            if date_sent and new not in SENT_LIKE:
                sys.exit("--date-sent is only for a row that is (or becomes) sent")
            r["status"] = new
            if new in SENT_LIKE:
                if date_sent:
                    r["date_sent"] = date_sent
                elif not r["date_sent"] and old not in SENT_LIKE:
                    r["date_sent"] = dt.date.today().isoformat()  # just confirmed now
            elif old in SENT_LIKE:  # forced correction: it was never really sent
                r["date_sent"] = ""
            if args.notes is not None:
                r["notes"] = excel_safe((r["notes"] + " | " if r["notes"] else "") + args.notes)
            if args.method:
                r["apply_method"] = excel_safe(args.method)
            save(rows)
        print(f"updated id={r['id']} -> {new}" + (f" (sent {r['date_sent']})" if new in SENT_LIKE else ""))

    elif args.cmd == "show":
        rows = load()
        r = find(rows, args.id)
        today = dt.date.today()
        out = dict(r)
        out["blocking_now"] = r["status"] == "ghost" or blocks(r, today, same_url=bool(url_key(r["job_url"])))
        ghosts = {g["id"] for g in ghost_rows(rows, r["company"], r["role"], r["job_url"])}
        others = []
        for o in rows:
            if o["id"] == r["id"]:
                continue
            how = matches(o, r["company"], r["role"], r["job_url"])
            if o["id"] in ghosts:
                others.append({"id": o["id"], "status": "ghost", "date_sent": o["date_sent"], "match": how or "company"})
            elif how and o["status"] != "ghost" and blocks(o, today, same_url=how == "url"):
                others.append({"id": o["id"], "status": o["status"], "date_sent": o["date_sent"], "match": how})
        out["other_rows_for_this_job"] = others
        if r["folder"]:
            job_md = DATA_ROOT / r["folder"].replace("\\", "/") / "job.md"
            out["job_md"] = str(job_md) if job_md.exists() else None
        print(json.dumps(out, ensure_ascii=False, indent=2))

    elif args.cmd == "list":
        today = dt.date.today()
        for r in load():
            if args.status and r["status"] != args.status:
                continue
            d = parse_date(r["date_sent"]) or parse_date(r["date_found"])
            still_open = r["status"] in OPEN_NO_EXPIRY or r["status"] == "prepared"
            if args.days is not None and d and (today - d).days > args.days and not still_open:
                continue
            print(f"{r['id']:>4} | {r['status']:<9} | found {r['date_found']} | sent {r['date_sent'] or '-':<10} | "
                  f"{r['company']} | {r['role']} | {r['source']} | {r['job_url']}")

    elif args.cmd == "doctor":
        problems = doctor(load())
        for p in problems:
            print(p)
        print("OK" if not problems else f"{len(problems)} problem(s)")
        sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
