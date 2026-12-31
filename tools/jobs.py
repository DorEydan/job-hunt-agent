#!/usr/bin/env python3
"""The job inbox: fetch postings from the public sources in config.json, score them against the resume, and keep
them in jobs.json until the candidate saves, hides or prepares them. Nothing here applies to anything.

    python tools/jobs.py search              # fetch from the watchlist and the enabled feeds, print a summary
    python tools/jobs.py list [--min 60]     # the new matches, best first (add --json for the agent)
    python tools/jobs.py show <uid>          # one posting with its full text
    python tools/jobs.py hide <uid>          # not interested
    python tools/jobs.py watch <careers-page-address> [--name Acme]   # add a company board to the watchlist

Sources: `config.json → watchlist` (company boards) and `config.json → feeds`. The control panel's Find jobs page
uses the same functions.
"""
import argparse
import csv
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import jobsources  # noqa: E402
import scoring  # noqa: E402
from common import CONFIG_PATH, ROOT, load_config, resume_variants  # noqa: E402

try:
    import tracker  # noqa: E402  (for "already in your log"; reads config.json when imported)
except BaseException:  # a broken config or log must not take the inbox down
    tracker = None

DATA_ROOT = Path(os.environ.get("JOB_AGENT_ROOT") or ROOT)
STORE = DATA_ROOT / "jobs.json"
CSV_PATH = DATA_ROOT / "applications.csv"
MAX_STORE_BYTES = 60_000_000
MAX_JOBS = 2000
MAX_WATCH = 60
STATES = ("new", "saved", "hidden", "prepared")
DEFAULT_FEEDS = {"himalayas": True, "jobicy": True, "remoteok": True, "workingnomads": True, "arbeitnow": False,
                 "remotive": False}
DEFAULT_INBOX = {"keep_days": 30, "min_score": 50,
                 "remote_regions": ["Worldwide", "Anywhere", "Global", "EMEA"]}
UID = re.compile(r"[a-z-]{2,20}:[^\s\x00-\x1f]{1,200}")


class StoreError(Exception):
    """jobs.json could not be read or written. The message is safe to show."""


# ---------- settings ----------

def settings(cfg):
    """The finder's settings with defaults filled in. Works on configs written before these keys existed."""
    feeds = {**DEFAULT_FEEDS, **{k: v for k, v in (cfg.get("feeds") or {}).items() if k in jobsources.FEEDS and isinstance(v, bool)}} \
        if isinstance(cfg.get("feeds"), dict) or cfg.get("feeds") is None else dict(DEFAULT_FEEDS)
    inbox = {**DEFAULT_INBOX, **(cfg.get("inbox") if isinstance(cfg.get("inbox"), dict) else {})}
    watch = []
    for w in cfg.get("watchlist") if isinstance(cfg.get("watchlist"), list) else []:
        if isinstance(w, dict) and w.get("ats") in jobsources.BOARDS and isinstance(w.get("token"), str) \
                and jobsources.TOKEN.fullmatch(w["token"]) and w.get("enabled", True) is not False:
            watch.append({"ats": w["ats"], "token": w["token"], "name": jobsources.clean(w.get("name") or "", 80) or w["token"]})
    return {"feeds": feeds, "inbox": inbox, "watchlist": watch[:MAX_WATCH]}


def validate_settings(cfg):
    """Problems in the finder's part of a config, as sentences for the candidate. An absent key is fine."""
    errs = []
    wl = cfg.get("watchlist")
    if wl is not None:
        if not isinstance(wl, list) or len(wl) > MAX_WATCH:
            errs.append(f"Companies to watch: a list of up to {MAX_WATCH} boards.")
        else:
            for w in wl:
                if not isinstance(w, dict) or w.get("ats") not in jobsources.BOARDS or not isinstance(w.get("token"), str) \
                        or not jobsources.TOKEN.fullmatch(w["token"]) or not isinstance(w.get("name", ""), str) \
                        or len(w.get("name", "")) > 80 or not isinstance(w.get("enabled", True), bool):
                    errs.append("Companies to watch: one entry is not a board we can read. Add it again from its careers page address.")
                    break
    feeds = cfg.get("feeds")
    if feeds is not None and (not isinstance(feeds, dict) or any(
            k not in jobsources.FEEDS or not isinstance(v, bool) for k, v in feeds.items() if not k.startswith("_"))):
        errs.append("Job feeds: each feed is switched on or off (true / false).")
    inbox = cfg.get("inbox")
    if inbox is not None:
        ok = isinstance(inbox, dict)
        for key, lo, hi in (("keep_days", 3, 180), ("min_score", 0, 100)):
            v = inbox.get(key, lo) if ok else None
            ok = ok and isinstance(v, int) and not isinstance(v, bool) and lo <= v <= hi
        rr = inbox.get("remote_regions", []) if ok else None
        ok = ok and isinstance(rr, list) and len(rr) <= 30 and all(isinstance(r, str) and 0 < len(r.strip()) <= 40 for r in rr)
        if not ok:
            errs.append("Find jobs settings: keep 3-180 days, a minimum score of 0-100, and region names as short text.")
    return errs


# ---------- storage ----------

class FileLock:
    """One writer at a time, across processes (the panel and a scheduled agent run). The OS drops the lock if the
    process dies."""

    def __init__(self, path, timeout=30):
        self.path, self.timeout = path, timeout

    def _lock(self, how):
        if os.name == "nt":
            import msvcrt
            self.f.seek(0)
            msvcrt.locking(self.f.fileno(), msvcrt.LK_NBLCK if how else msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(self.f.fileno(), (fcntl.LOCK_EX | fcntl.LOCK_NB) if how else fcntl.LOCK_UN)

    def __enter__(self):
        deadline = time.monotonic() + self.timeout
        self.f = open(self.path, "a+b")
        while True:
            try:
                self._lock(True)
                return self
            except OSError:
                if time.monotonic() > deadline:
                    self.f.close()
                    raise StoreError("The job inbox is busy (another search is writing). Try again in a moment.")
                time.sleep(0.1)

    def __exit__(self, *exc):
        try:
            self._lock(False)
        except OSError:
            pass
        finally:
            self.f.close()


def _empty():
    return {"version": 1, "jobs": {}, "runs": [], "fetched": {}}


def load():
    """The store as it is on disk. A damaged file is never replaced: the error says what to do."""
    if not STORE.exists():
        return _empty()
    try:
        if STORE.stat().st_size > MAX_STORE_BYTES:
            raise StoreError("jobs.json is too large. Move it away to start a fresh inbox.")
        data = json.loads(STORE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise StoreError("jobs.json could not be read. Move it away (or fix it) to start a fresh inbox.")
    if not isinstance(data, dict) or not isinstance(data.get("jobs"), dict):
        raise StoreError("jobs.json is not an inbox file. Move it away to start a fresh inbox.")
    data["jobs"] = {k: v for k, v in data["jobs"].items() if isinstance(v, dict) and isinstance(v.get("title"), str)}
    data["runs"] = [r for r in data.get("runs", []) if isinstance(r, dict)][-10:] if isinstance(data.get("runs"), list) else []
    data["fetched"] = data["fetched"] if isinstance(data.get("fetched"), dict) else {}
    return data


def mutate(fn):
    """Lock, reload, change, write. `fn(store)` changes the store in place; its return value is passed on.
    Reloading under the lock is what keeps a search from undoing a Hide the candidate clicked meanwhile."""
    with FileLock(STORE.with_name(STORE.name + ".lock")):
        store = load()
        out = fn(store)
        tmp = STORE.with_name(f"{STORE.name}.{os.getpid()}.{time.monotonic_ns()}.tmp")
        try:
            tmp.write_text(json.dumps(store, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            for _ in range(20):
                try:
                    tmp.replace(STORE)
                    break
                except PermissionError:  # a reader has it open (Windows)
                    time.sleep(0.1)
            else:
                raise StoreError("Could not write jobs.json (is it open in another program?).")
        finally:
            tmp.unlink(missing_ok=True)
        return out


# ---------- the candidate's side: resume and log ----------

def docx_text(path, limit=30_000):
    """The resume's words, for "is this skill anywhere on the resume". Empty when it cannot be read."""
    try:
        with zipfile.ZipFile(path) as z:
            info = z.getinfo("word/document.xml")
            if info.file_size > 8_000_000:
                return ""
            xml = z.read(info).decode("utf-8", "replace")
    except (OSError, KeyError, zipfile.BadZipFile, RuntimeError):
        return ""
    xml = re.sub(r"</w:p>|<w:br[^>]*>|<w:tab[^>]*>", "\n", xml)
    return re.sub(r"[ \t]+", " ", jobsources.html.unescape(re.sub(r"<[^>]+>", "", xml)))[:limit]


def resume_data(cfg):
    """({version: skill lines}, {version: full text}, note). The note says why scores have no skills part."""
    variants = resume_variants(cfg)
    if not variants:
        return {"default": {}}, {}, "No resume is set up yet, so scores do not compare skills."
    skills, texts, note = {}, {}, ""
    for name, path in variants.items():
        try:
            p = subprocess.run([sys.executable, str(Path(__file__).with_name("tailor_resume.py")), f"--variant={name}", "--list"],
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60, cwd=ROOT)
            data = json.loads(p.stdout) if p.returncode == 0 else None
        except (OSError, ValueError, subprocess.TimeoutExpired):
            data = None
        if isinstance(data, dict) and data:
            skills[name] = {str(k): [str(i) for i in v] for k, v in data.items() if isinstance(v, list)}
            texts[name] = docx_text(path)
        else:
            note = f"The skills of resume “{name}” could not be read, so it was left out of the scores."
    if not skills:
        return {"default": {}}, {}, note or "The resume's skills could not be read, so scores do not compare skills."
    return skills, texts, note


def tracker_rows():
    """Rows of applications.csv for "already in your log". Empty when there is no log or it cannot be read."""
    if not CSV_PATH.exists():
        return []
    try:
        with CSV_PATH.open(encoding="utf-8-sig", newline="") as f:
            return [r for r in csv.DictReader(f) if r.get("id") and r.get("status")]
    except (OSError, csv.Error, UnicodeDecodeError):
        return []


def in_log(job, rows):
    """{"id", "status"} of the row in the application log that is this job, or None."""
    if not tracker or not rows:
        return None
    try:
        hits = tracker.ghost_rows(rows, job["company"], job["title"], job["url"]) or \
            tracker.blocking_rows(rows, job["company"], job["title"], job["url"])
    except Exception:
        return None
    return {"id": str(hits[0].get("id", ""))[:12], "status": str(hits[0].get("status", ""))[:20]} if hits else None


def region_reason(job, cfg, st):
    """A remote job that only takes people from somewhere else."""
    if job.get("remote") is not True and not scoring.REMOTE.search(f"{job.get('title', '')}\n{job.get('location') or ''}"):
        return ""
    shown = job.get("regions") or []
    if not shown:  # a company board says "remote" next to a place: remote from there, as far as we can tell
        place = re.sub(r"\b(remote|hybrid|hq|office|or|in|only)\b|[-–—/|;()]", " ", job.get("location") or "", flags=re.I)
        place = re.sub(r"\s+", " ", place).strip(" ,")
        shown = [place] if place else []
    regions = [r.lower() for r in shown]
    if not regions:
        return ""
    ok = [r.strip().lower() for r in st["inbox"]["remote_regions"]] + scoring.place_names(cfg)
    if any(o and (o in r or (len(r) > 3 and r in o)) for r in regions for o in ok):
        return ""
    return "remote, but only for: " + ", ".join(shown[:3])


def evaluate(job, cfg, st, skills_by, texts, rows, today=None):
    """Score fields for one posting: what the inbox shows next to it."""
    variant, r = scoring.best_variant(job, cfg, skills_by, today, texts)
    r["filtered"] = r["filtered"] or region_reason(job, cfg, st)
    return {"variant": variant, "in_log": in_log(job, rows),
            **{k: r[k] for k in ("score", "score10", "verdict", "parts", "matched", "missing", "missing_nice", "years",
                                 "place", "flags", "capped", "filtered")}}


# ---------- search ----------

def _now():
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def _due(store, key, hours):
    try:
        last = dt.datetime.fromisoformat(store["fetched"].get(key, ""))
    except (TypeError, ValueError):
        return True
    return (dt.datetime.now(dt.timezone.utc) - last).total_seconds() >= hours * 3600


def search(cfg, progress=None, cancel=None, force=False):
    """Fetch every watched board and enabled feed, score what fits the candidate's target roles, merge into the
    inbox. Returns the run summary. `progress(dict)` is called as it goes; `cancel` is a threading.Event."""
    st = settings(cfg)
    say = progress or (lambda d: None)
    stopped = lambda: bool(cancel and cancel.is_set())  # noqa: E731
    plan = [(f"{w['ats']}:{w['token']}", w["name"], jobsources.BOARD_HOURS, "board", w) for w in st["watchlist"]] + \
           [(f"feed:{k}", jobsources.FEEDS[k][0], jobsources.FEEDS[k][4], "feed", k) for k, on in st["feeds"].items() if on]
    summary = {"at": _now(), "sources": [], "new": 0, "note": ""}
    if not plan:
        summary["note"] = "No sources yet: add a company to watch, or switch a feed on."
        return summary
    say({"step": "Reading your resume", "done": 0, "total": len(plan)})
    skills_by, texts, summary["note"] = resume_data(cfg)
    rows, before = tracker_rows(), load()
    found, complete = {}, set()
    for n, (key, label, hours, kind, ref) in enumerate(plan):
        if stopped():
            break
        say({"step": f"Reading {label}", "done": n, "total": len(plan)})
        line = {"id": key, "label": label, "ok": True, "count": 0, "kept": 0, "error": ""}
        summary["sources"].append(line)
        if not force and not _due(before, key, hours):
            line["error"] = "read less than " + (f"{hours} hours" if hours > 1 else "an hour") + " ago; not asked again yet"
            line["skipped"] = True
            continue
        try:
            items = jobsources.board_jobs(ref["ats"], ref["token"], ref["name"]) if kind == "board" else jobsources.feed_jobs(ref, cfg)
            line["count"] = len(items)
            for job in items:
                if stopped():
                    break
                if not scoring.relevant(job, cfg):
                    continue
                if job["uid"] in found:
                    continue
                req_only = scoring.score(job, cfg, {}, None)  # cheap pass: is it ruled out before a detail request?
                if not req_only["filtered"] and "_detail" in job and not (before["jobs"].get(job["uid"]) or {}).get("description"):
                    try:
                        jobsources.fill_detail(job)
                    except jobsources.SourceError:
                        pass
                job.pop("_detail", None)
                if not job["description"]:
                    job["description"] = (before["jobs"].get(job["uid"]) or {}).get("description", "")
                found[job["uid"]] = job
                line["kept"] += 1
            if kind == "board" and not stopped():
                complete.add(key + ":")
        except jobsources.SourceError as e:
            line.update(ok=False, error=str(e))
        except Exception as e:  # one broken source must not stop the others
            line.update(ok=False, error=f"unexpected answer ({type(e).__name__})")
    say({"step": "Scoring", "done": len(plan), "total": len(plan)})
    today = dt.date.today()
    scored = {uid: evaluate(job, cfg, st, skills_by, texts, rows, today) for uid, job in found.items()}

    def merge(store):
        now, new = _now(), 0
        for uid, job in found.items():
            old = store["jobs"].get(uid)
            entry = {**job, **scored[uid], "first_seen": (old or {}).get("first_seen", now), "last_seen": now,
                     "state": (old or {}).get("state", "new"), "closed": False}
            if old and old.get("tracker_id"):
                entry["tracker_id"] = old["tracker_id"]
            if entry["filtered"] and entry["state"] == "new":
                entry["description"] = ""  # kept only to show why it was left out
            store["jobs"][uid] = entry
            new += 0 if old or entry["filtered"] or entry["in_log"] else 1
        for uid, e in store["jobs"].items():  # a board answered in full and the posting is not on it any more
            if uid not in found and any(uid.startswith(p) for p in complete):
                e["closed"] = True
        for line in summary["sources"]:
            if line["ok"] and not line.get("skipped"):
                store["fetched"][line["id"]] = now
        rescore(store, cfg, st, skills_by, texts, rows, today, skip=found)
        prune(store, st)
        summary["new"] = new
        summary["stopped"] = stopped()
        store["runs"] = (store["runs"] + [summary])[-10:]
        return summary
    return mutate(merge)


def rescore(store, cfg, st, skills_by, texts, rows, today=None, skip=()):
    """Score stored postings again (settings or the resume may have changed since they were found)."""
    for uid, e in store["jobs"].items():
        if uid not in skip and (e.get("description") or e.get("filtered")):
            was_filtered = bool(e.get("filtered"))
            e.update(evaluate(e, cfg, st, skills_by, texts, rows, today))
            if was_filtered and not e.get("description"):
                e["filtered"] = e["filtered"] or "left out earlier; search again to read it"


def prune(store, st):
    """Forget old postings the candidate did not keep, and keep the file bounded."""
    limit = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=st["inbox"]["keep_days"])).isoformat()
    jobs = store["jobs"]
    for uid in [u for u, e in jobs.items() if e.get("state") in ("new", "hidden") and str(e.get("last_seen", "")) < limit]:
        del jobs[uid]
    if len(jobs) > MAX_JOBS:
        order = sorted(jobs, key=lambda u: (jobs[u].get("state") in ("saved", "prepared"), not jobs[u].get("filtered"),
                                            jobs[u].get("score", 0)))
        for uid in order[:len(jobs) - MAX_JOBS]:
            if jobs[uid].get("state") not in ("saved", "prepared"):
                del jobs[uid]


# ---------- reading and changing the inbox ----------

LIST_FIELDS = ("uid", "source", "title", "company", "url", "apply_url", "location", "remote", "job_type", "posted",
               "salary", "score", "score10", "verdict", "matched", "missing", "missing_nice", "flags", "capped",
               "filtered", "variant", "in_log", "state", "closed", "first_seen", "tracker_id", "parts", "years")


def listing(store=None):
    """What the Find jobs page loads: every posting without its text, and the last run."""
    store = store or load()
    return {"jobs": [{k: e.get(k) for k in LIST_FIELDS} for e in store["jobs"].values()],
            "last_run": store["runs"][-1] if store["runs"] else None}


def get(uid):
    e = load()["jobs"].get(uid)
    if not e:
        raise StoreError("That posting is not in the inbox any more.")
    return e


def set_state(uid, state):
    if state not in ("new", "saved", "hidden"):
        raise StoreError("Unknown action.")

    def change(store):
        e = store["jobs"].get(uid)
        if not e:
            raise StoreError("That posting is not in the inbox any more.")
        if e.get("state") == "prepared":
            raise StoreError("This one is already prepared; change it on the Applications page.")
        e["state"] = state
        return state
    return mutate(change)


def mark_prepared(uid, tracker_id):
    def change(store):
        if uid in store["jobs"]:
            store["jobs"][uid].update(state="prepared", tracker_id=str(tracker_id)[:12])
    mutate(change)


def add_manual(cfg, company, title, url, text, location=""):
    """Put a posting the candidate pasted (or one read from a supported board address) in the inbox, scored."""
    key = url or f"{company}|{title}"
    job = jobsources.job("manual", hashlib.sha256(key.encode("utf-8")).hexdigest()[:16], title, company,
                         url or "https://example.invalid/", location=location, description=text)
    if not job:
        raise StoreError("A posting needs at least a title.")
    if not url:
        job["url"] = job["apply_url"] = ""
    return add_job(cfg, job)


def add_job(cfg, job):
    st = settings(cfg)
    skills_by, texts, _ = resume_data(cfg)
    entry = {**job, **evaluate(job, cfg, st, skills_by, texts, tracker_rows())}

    def change(store):
        old = store["jobs"].get(job["uid"]) or {}
        now = _now()
        entry.update(first_seen=old.get("first_seen", now), last_seen=now, closed=False,
                     state=old.get("state") if old.get("state") in ("saved", "prepared") else "saved")
        if old.get("tracker_id"):
            entry["tracker_id"] = old["tracker_id"]
        store["jobs"][job["uid"]] = entry
        return entry
    return mutate(change)


def add_watch(url, name=""):
    """Add the board behind a careers-page address to config.json → watchlist. Returns the entry."""
    d = jobsources.detect_board(url)
    if not d:
        raise StoreError("That address is not a board this tool can read. Supported: " +
                         ", ".join(v[0] for v in jobsources.BOARDS.values()) + ".")
    cfg = load_config()
    wl = cfg.get("watchlist") if isinstance(cfg.get("watchlist"), list) else []
    entry = {"ats": d["ats"], "token": d["token"], "name": jobsources.clean(name, 80) or d["token"]}
    if not any(isinstance(w, dict) and w.get("ats") == d["ats"] and w.get("token") == d["token"] for w in wl):
        cfg["watchlist"] = wl + [entry]
        tmp = CONFIG_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(CONFIG_PATH)
    return entry


def missing_skills(store=None, top=8):
    """Skills the good matches ask for that the resume does not show: [(skill, how many postings)]."""
    counts = {}
    for e in (store or load())["jobs"].values():
        if not e.get("filtered") and e.get("state") != "hidden" and e.get("score", 0) >= 50:
            for s in e.get("missing") or []:
                counts[s] = counts.get(s, 0) + 1
    return sorted(counts.items(), key=lambda kv: -kv[1])[:top]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("search")
    s.add_argument("--force", action="store_true", help="ask every source again, also ones read a moment ago")
    s.add_argument("--json", action="store_true")
    ls = sub.add_parser("list")
    ls.add_argument("--min", type=int, default=None)
    ls.add_argument("--state", default="new", choices=STATES + ("all",))
    ls.add_argument("--json", action="store_true")
    for name in ("show", "hide", "save"):
        sub.add_parser(name).add_argument("uid")
    w = sub.add_parser("watch")
    w.add_argument("url")
    w.add_argument("--name", default="")
    a = ap.parse_args()
    try:
        if a.cmd == "search":
            res = search(load_config(), progress=None if a.json else lambda d: print("  " + d["step"], file=sys.stderr), force=a.force)
            if a.json:
                print(json.dumps(res, ensure_ascii=False))
                return
            for line in res["sources"]:
                print(f"{'ok ' if line['ok'] else 'ERR'} {line['label']}: " +
                      (line["error"] if line["error"] else f"{line['count']} postings, {line['kept']} like your target roles"))
            print(res["note"] or "", f"\n{res['new']} new for the inbox. See them: python tools/jobs.py list")
        elif a.cmd == "list":
            cfg = load_config()
            floor = settings(cfg)["inbox"]["min_score"] if a.min is None else a.min
            jobs = [j for j in listing()["jobs"] if not j["filtered"] and not j["in_log"] and not j["closed"]
                    and (a.state == "all" or j["state"] == a.state) and (j["score"] or 0) >= floor]
            jobs.sort(key=lambda j: -(j["score"] or 0))
            if a.json:
                print(json.dumps(jobs, ensure_ascii=False))
                return
            for j in jobs:
                print(f"{j['score']:3}  {j['title'][:50]:50}  {j['company'][:24]:24}  {j['location'][:22]:22}  {j['uid']}")
            print(f"{len(jobs)} postings with a score of {floor} or more.")
        elif a.cmd == "show":
            e = get(a.uid)
            print(json.dumps({k: e.get(k) for k in LIST_FIELDS + ("description",)}, ensure_ascii=False, indent=1))
        elif a.cmd in ("hide", "save"):
            print(set_state(a.uid, "hidden" if a.cmd == "hide" else "saved"))
        elif a.cmd == "watch":
            e = add_watch(a.url, a.name)
            print(f"Watching {e['name']} on {jobsources.BOARDS[e['ats']][0]}.")
    except (StoreError, jobsources.SourceError) as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
