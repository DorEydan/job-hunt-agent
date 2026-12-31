#!/usr/bin/env python3
"""Read job postings from public endpoints that need no sign-in. Standard library only.

Two kinds of sources:
  - company boards: the public job-board API of an applicant-tracking system, one company at a time
    (Greenhouse, Lever, Ashby, Workable, SmartRecruiters, Recruitee, Teamtailor);
  - feeds: public job APIs that publish many companies' jobs (Himalayas, Jobicy, Remote OK, Arbeitnow,
    Working Nomads, Remotive).

What this module will not do: open sites that need a sign-in or forbid automated reading (LinkedIn, Indeed,
Glassdoor…), follow links found in a posting, solve bot checks, or fetch an address it was handed. Every request
goes to a fixed https host that belongs to the source; redirects are refused; answers are size-capped and treated
as untrusted text.

    python tools/jobsources.py board greenhouse monzo       # print a board's jobs as JSON
    python tools/jobsources.py detect https://jobs.lever.co/acme/123
"""
import datetime as dt
import html
import json
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser

USER_AGENT = "job-hunt-agent/2 (+https://github.com/DorEydan/job-hunt-agent)"
MAX_BYTES = 8_000_000      # the largest board seen is ~3 MB
MAX_TEXT = 12_000          # characters of one posting that are kept
TIMEOUT = 25
PAUSE = 0.6                # seconds between two requests to the same host
TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}")  # a company's id on a board; always used with fullmatch
_SCHEMES = ("https",)      # tests add "http" to talk to a local server
_last_request = {}
_pace_lock = threading.Lock()


class SourceError(Exception):
    """A source could not be read. The message is safe to show to the user."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


_opener = urllib.request.build_opener(_NoRedirect)


# ---------- transport ----------

def _fetch(url, timeout):
    """One GET without redirects. Returns the body, at most MAX_BYTES + 1 bytes."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json",
                                               "Accept-Encoding": "identity"})
    deadline = time.monotonic() + timeout * 2
    try:
        with _opener.open(req, timeout=timeout) as r:
            if (r.headers.get("Content-Encoding") or "identity").lower() not in ("identity", ""):
                raise SourceError("the answer was compressed, which is not accepted")
            chunks, size = [], 0
            while size <= MAX_BYTES:
                if time.monotonic() > deadline:
                    raise SourceError("the answer came too slowly")
                chunk = r.read(65536)
                if not chunk:
                    break
                chunks.append(chunk)
                size += len(chunk)
            return b"".join(chunks)
    except urllib.error.HTTPError as e:
        code = e.code
        e.close()
        if code in (301, 302, 303, 307, 308):
            raise SourceError("the address moved; redirects are not followed")
        if code == 404:
            raise SourceError("not found (404): check the company's id on this board")
        if code == 429:
            raise SourceError("the site asked to slow down (429); try again later")
        raise SourceError(f"the site answered {code}")
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise SourceError(f"could not reach the site: {getattr(e, 'reason', e)}")


def http_get(url, host, timeout=TIMEOUT):
    """GET a URL that must be https on exactly `host` (or one label under it when host starts with a dot),
    on the default port, with no user info. Returns bytes."""
    try:
        u = urllib.parse.urlsplit(url)
        port = u.port
    except ValueError:
        raise SourceError("bad address")
    name = (u.hostname or "").lower()
    ok_host = name == host if not host.startswith(".") else \
        name.endswith(host) and TOKEN.fullmatch(name[:-len(host)]) is not None and "." not in name[:-len(host)]
    if u.scheme not in _SCHEMES or not ok_host or u.username or u.password or \
            (port not in (None, 443) and "http" not in _SCHEMES) or u.fragment:
        raise SourceError("address not allowed for this source")
    with _pace_lock:
        wait = _last_request.get(name, 0) + PAUSE - time.monotonic()
        _last_request[name] = time.monotonic() + max(wait, 0)
    if wait > 0:
        time.sleep(wait)
    body = _fetch(url, timeout)
    if len(body) > MAX_BYTES:
        raise SourceError("the answer was too large")
    return body


def get_json(url, host):
    body = http_get(url, host)
    try:
        return json.loads(body)
    except ValueError:
        raise SourceError("the site did not return JSON (is the company's id right?)")


# ---------- text ----------

class _Text(HTMLParser):
    BLOCK = {"p", "div", "br", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "table", "section"}
    SKIP = {"script", "style", "noscript", "template", "svg", "iframe"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip += 1
        elif tag in self.BLOCK:
            self.out.append("\n- " if tag == "li" else "\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP:
            self.skip = max(0, self.skip - 1)
        elif tag in self.BLOCK and tag != "br":
            self.out.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.out.append(data)


def html_to_text(s, limit=MAX_TEXT):
    """Plain text from a posting's HTML: scripts and styles dropped, blocks and bullets kept as lines."""
    if not isinstance(s, str) or not s:
        return ""
    p = _Text()
    try:
        p.feed(s[:400_000])
        p.close()
    except Exception:  # a broken fragment: keep what was read
        pass
    text = "".join(p.out).replace("\xa0", " ")
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r" ?\n ?", "\n", text)
    text = re.sub(r"\n-\s*\n+", "\n- ", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()[:limit]


def clean(s, n=200):
    """One line of plain text from a field that should be short (title, company, location)."""
    if not isinstance(s, str):
        return ""
    s = html.unescape(re.sub(r"<[^>]{0,200}>", " ", s))
    return re.sub(r"[\x00-\x1f\x7f\s]+", " ", s).strip()[:n]


def web_url(u):
    """A link that is safe to show: http(s), no spaces or control characters. Otherwise ''."""
    if not isinstance(u, str) or len(u) > 600 or re.search(r"[\s\x00-\x1f\x7f<>\"'`]", u):
        return ""
    try:
        p = urllib.parse.urlsplit(u)
    except ValueError:
        return ""
    return u if p.scheme in ("http", "https") and p.hostname else ""


def day(v):
    """YYYY-MM-DD from an ISO date, a 'YYYY-MM-DD HH:MM:SS' text, or a Unix time in seconds or milliseconds."""
    if isinstance(v, bool) or v in (None, ""):
        return ""
    try:
        if isinstance(v, (int, float)):
            v = v / 1000 if v > 1e11 else v
            return dt.datetime.fromtimestamp(v, dt.timezone.utc).date().isoformat()
        m = re.match(r"(\d{4})-(\d{2})-(\d{2})", str(v))
        return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3))).isoformat() if m else ""
    except (ValueError, OverflowError, OSError):
        return ""


def salary(lo, hi, cur="", period=""):
    nums = [n for n in (lo, hi) if isinstance(n, (int, float)) and not isinstance(n, bool) and n > 0]
    if not nums:
        return ""
    txt = "–".join(f"{int(n):,}" for n in dict.fromkeys(nums))
    return " ".join(x for x in (txt, clean(cur, 8), ("/ " + clean(period, 12)) if period else "") if x)


def job(source, sid, title, company, url, **kw):
    """One normalized posting. Returns None when it has no id, title or usable link."""
    title, url, sid = clean(title), web_url(url), clean(str(sid), 120)
    if not title or not url or not sid:
        return None
    remote = kw.get("remote")
    return {
        "uid": f"{source}:{sid}", "source": source, "title": title, "company": clean(company, 120), "url": url,
        "apply_url": web_url(kw.get("apply_url") or "") or url, "location": clean(kw.get("location") or "", 160),
        "remote": remote if isinstance(remote, bool) else None,
        "regions": [clean(r, 60) for r in (kw.get("regions") or []) if isinstance(r, str) and r.strip()][:12],
        "job_type": clean(kw.get("job_type") or "", 40).lower(), "posted": day(kw.get("posted")),
        "description": (kw.get("description") or "")[:MAX_TEXT], "salary": clean(kw.get("salary") or "", 80),
        "tags": [clean(t, 40) for t in (kw.get("tags") or []) if isinstance(t, str) and t.strip()][:15],
    }


def _list(v):
    return v if isinstance(v, list) else []


def _dict(v):
    return v if isinstance(v, dict) else {}


# ---------- company boards ----------

def _greenhouse(token, name):
    j = get_json(f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true", "boards-api.greenhouse.io")
    for x in _list(_dict(j).get("jobs")):
        x = _dict(x)
        yield job("greenhouse", f"{token}:{x.get('id')}", x.get("title"), x.get("company_name") or name,
                  x.get("absolute_url"), location=_dict(x.get("location")).get("name"),
                  posted=x.get("first_published") or x.get("updated_at"),
                  description=html_to_text(html.unescape(x.get("content") or "")))


def _lever(token, name, host="api.lever.co"):
    j = get_json(f"https://{host}/v0/postings/{token}?mode=json&limit=300", host)
    for x in _list(j):
        x = _dict(x)
        cat = _dict(x.get("categories"))
        parts = [x.get("descriptionPlain") or html_to_text(x.get("description") or "")]
        for sec in _list(x.get("lists")):
            sec = _dict(sec)
            parts.append(f"{clean(sec.get('text'), 80)}:\n{html_to_text(sec.get('content') or '')}")
        parts.append(x.get("additionalPlain") or "")
        place = x.get("workplaceType") or ""
        yield job("lever", f"{token}:{x.get('id')}", x.get("text"), name, x.get("hostedUrl"), apply_url=x.get("applyUrl"),
                  location=", ".join(dict.fromkeys(s for s in [cat.get("location")] + _list(cat.get("allLocations")) if isinstance(s, str)))[:160],
                  remote=True if place == "remote" else None, job_type=cat.get("commitment"), posted=x.get("createdAt"),
                  description="\n\n".join(p for p in parts if isinstance(p, str) and p.strip()))


def _lever_eu(token, name):
    yield from _lever(token, name, "api.eu.lever.co")


def _ashby(token, name):
    j = get_json(f"https://api.ashbyhq.com/posting-api/job-board/{token}?includeCompensation=true", "api.ashbyhq.com")
    for x in _list(_dict(j).get("jobs")):
        x = _dict(x)
        if x.get("isListed") is False:
            continue
        comp = _dict(x.get("compensation"))
        yield job("ashby", f"{token}:{x.get('id')}", x.get("title"), name, x.get("jobUrl"), apply_url=x.get("applyUrl"),
                  location=x.get("location"), remote=True if x.get("isRemote") is True else None,
                  job_type=x.get("employmentType"), posted=x.get("publishedAt"),
                  description=x.get("descriptionPlain") or html_to_text(x.get("descriptionHtml") or ""),
                  salary=comp.get("compensationTierSummary") or comp.get("scrapeableCompensationSalarySummary") or "")


def _workable(token, name):
    j = _dict(get_json(f"https://apply.workable.com/api/v1/widget/accounts/{token}?details=true", "apply.workable.com"))
    for x in _list(j.get("jobs")):
        x = _dict(x)
        yield job("workable", f"{token}:{x.get('shortcode')}", x.get("title"), j.get("name") or name, x.get("url"),
                  apply_url=x.get("application_url"),
                  location=", ".join(s for s in (x.get("city"), x.get("state"), x.get("country")) if isinstance(s, str) and s),
                  remote=True if x.get("telecommuting") is True else None, job_type=x.get("employment_type"),
                  posted=x.get("published_on") or x.get("created_at"), description=html_to_text(x.get("description") or ""))


def _smartrecruiters(token, name):
    host = "api.smartrecruiters.com"
    j = _dict(get_json(f"https://{host}/v1/companies/{token}/postings?limit=100", host))
    for x in _list(j.get("content")):
        x = _dict(x)
        loc, pid = _dict(x.get("location")), clean(str(x.get("id") or ""), 40)
        if not re.fullmatch(r"[A-Za-z0-9-]{4,40}", pid):
            continue
        item = job("smartrecruiters", f"{token}:{pid}", x.get("name"), _dict(x.get("company")).get("name") or name,
                   f"https://jobs.smartrecruiters.com/{token}/{pid}",
                   location=loc.get("fullLocation") or ", ".join(s for s in (loc.get("city"), loc.get("country")) if isinstance(s, str) and s),
                   remote=True if loc.get("remote") is True else None,
                   job_type=_dict(x.get("typeOfEmployment")).get("label"), posted=x.get("releasedDate"))
        if item:
            item["_detail"] = ("smartrecruiters", token, pid)  # the list has no description: read it only if the title fits
            yield item


def _smartrecruiters_detail(token, pid):
    host = "api.smartrecruiters.com"
    j = _dict(get_json(f"https://{host}/v1/companies/{token}/postings/{pid}", host))
    secs = _dict(_dict(j.get("jobAd")).get("sections"))
    parts = []
    for key in ("jobDescription", "qualifications", "additionalInformation"):
        sec = _dict(secs.get(key))
        if sec.get("text"):
            parts.append(f"{clean(sec.get('title') or key, 60)}:\n{html_to_text(sec['text'])}")
    return "\n\n".join(parts)[:MAX_TEXT]


def _recruitee(token, name):
    j = _dict(get_json(f"https://{token}.recruitee.com/api/offers/", ".recruitee.com"))
    for x in _list(j.get("offers")):
        x = _dict(x)
        text = html_to_text(x.get("description") or "")
        req = html_to_text(x.get("requirements") or "")
        yield job("recruitee", f"{token}:{x.get('id') or x.get('slug')}", x.get("title"), x.get("company_name") or name,
                  x.get("careers_url"), apply_url=x.get("careers_apply_url"),
                  location=x.get("location") or ", ".join(s for s in (x.get("city"), x.get("country")) if isinstance(s, str) and s),
                  remote=True if x.get("remote") is True else None, job_type=str(x.get("employment_type_code") or "").replace("_", " "),
                  posted=x.get("published_at"), description=text + ("\n\nRequirements:\n" + req if req else ""))


def _teamtailor(token, name):
    j = _dict(get_json(f"https://{token}.teamtailor.com/jobs.json", ".teamtailor.com"))
    for x in _list(j.get("items")):
        x = _dict(x)
        jp = _dict(x.get("_jobposting"))
        loc = jp.get("jobLocation")
        first = _dict(loc[0]) if isinstance(loc, list) and loc else _dict(loc)
        addr = _dict(first.get("address"))
        yield job("teamtailor", f"{token}:{x.get('id')}", x.get("title"), _dict(jp.get("hiringOrganization")).get("name") or name,
                  x.get("url"), location=", ".join(s for s in (addr.get("addressLocality"), addr.get("addressCountry")) if isinstance(s, str) and s),
                  remote=True if jp.get("jobLocationType") == "TELECOMMUTE" else None,
                  job_type=jp.get("employmentType") if isinstance(jp.get("employmentType"), str) else "",
                  posted=x.get("date_published"), description=html_to_text(x.get("content_html") or ""))


# id: (label, reader, example address the user would paste)
BOARDS = {
    "greenhouse": ("Greenhouse", _greenhouse, "https://job-boards.greenhouse.io/acme"),
    "lever": ("Lever", _lever, "https://jobs.lever.co/acme"),
    "lever-eu": ("Lever (EU)", _lever_eu, "https://jobs.eu.lever.co/acme"),
    "ashby": ("Ashby", _ashby, "https://jobs.ashbyhq.com/acme"),
    "workable": ("Workable", _workable, "https://apply.workable.com/acme"),
    "smartrecruiters": ("SmartRecruiters", _smartrecruiters, "https://jobs.smartrecruiters.com/Acme"),
    "recruitee": ("Recruitee", _recruitee, "https://acme.recruitee.com"),
    "teamtailor": ("Teamtailor", _teamtailor, "https://acme.teamtailor.com"),
}
DETAILS = {"smartrecruiters": _smartrecruiters_detail}


def board_jobs(ats, token, name=""):
    """Every open job on one company board, normalized. Raises SourceError."""
    if ats not in BOARDS or not isinstance(token, str) or not TOKEN.fullmatch(token):
        raise SourceError("unknown board")
    return [j for j in BOARDS[ats][1](token, clean(name, 120) or token) if j]


def fill_detail(item):
    """Read the description of a job whose board lists titles only. Changes the job in place."""
    d = item.pop("_detail", None)
    if d and d[0] in DETAILS:
        item["description"] = DETAILS[d[0]](d[1], d[2])
    return item


_BOARD_URLS = [
    (re.compile(r"(?:boards|job-boards)\.greenhouse\.io"), "greenhouse", "path"),
    (re.compile(r"jobs\.eu\.lever\.co"), "lever-eu", "path"),
    (re.compile(r"jobs\.lever\.co"), "lever", "path"),
    (re.compile(r"jobs\.ashbyhq\.com"), "ashby", "path"),
    (re.compile(r"apply\.workable\.com"), "workable", "path"),
    (re.compile(r"(?:jobs|careers)\.smartrecruiters\.com"), "smartrecruiters", "path"),
    (re.compile(r"([a-z0-9][a-z0-9-]{0,62})\.recruitee\.com"), "recruitee", "host"),
    (re.compile(r"([a-z0-9][a-z0-9-]{0,62})\.teamtailor\.com"), "teamtailor", "host"),
]


def detect_board(url):
    """{"ats", "token", "posting"} for a careers-page or posting address on a supported board, or None.
    Only reads the address; nothing is fetched."""
    if not isinstance(url, str) or len(url) > 600:
        return None
    try:
        u = urllib.parse.urlsplit(url.strip() if "://" in url else "https://" + url.strip())
    except ValueError:
        return None
    host = (u.hostname or "").lower().removeprefix("www.")
    segs = [s for s in u.path.split("/") if s]
    for rx, ats, where in _BOARD_URLS:
        m = rx.fullmatch(host)
        if not m:
            continue
        if where == "host":
            token, rest = m.group(1), segs
        else:
            q = urllib.parse.parse_qs(u.query)
            if ats == "greenhouse" and segs[:1] == ["embed"] and q.get("for"):
                token, rest = q["for"][0], ["jobs"] + q.get("token", [])[:1]
            elif not segs:
                return None
            else:
                token, rest = segs[0], segs[1:]
        if token in ("embed", "jobs", "j", "o", "api") or not TOKEN.fullmatch(token):
            return None
        posting = next((s for s in reversed(rest) if re.fullmatch(r"[A-Za-z0-9-]{4,60}", s) and s not in ("jobs", "apply", "application")), "")
        return {"ats": ats, "token": token, "posting": posting}
    return None


def posting_from_url(url):
    """The posting a supported board address points at, read through that board's public API, or None when the
    address is not one of ours or the posting is not on the board any more."""
    d = detect_board(url)
    if not d or not d["posting"]:
        return None
    for item in board_jobs(d["ats"], d["token"]):
        if item["uid"].endswith(":" + d["posting"]) or d["posting"] in item["url"]:
            return fill_detail(item)
    return None


# ---------- feeds ----------

def _terms(cfg, n):
    return [t for t in (cfg.get("search_terms_en") or []) if isinstance(t, str) and t.strip()][:n]


def _himalayas(cfg):
    host, seen = "himalayas.app", set()
    for term in _terms(cfg, 4):
        j = _dict(get_json(f"https://{host}/jobs/api/search?q={urllib.parse.quote(term)}&page=1", host))
        for x in _list(j.get("jobs")):
            x = _dict(x)
            gid = clean(str(x.get("guid") or x.get("applicationLink") or ""), 200)
            if gid in seen:
                continue
            seen.add(gid)
            regions = [r for r in _list(x.get("locationRestrictions")) if isinstance(r, str)]
            yield job("himalayas", gid.rsplit("/", 1)[-1] or gid, x.get("title"), x.get("companyName"),
                      x.get("applicationLink") or x.get("guid"), location=", ".join(regions) or "Worldwide", remote=True,
                      regions=regions, job_type=x.get("employmentType"), posted=x.get("pubDate"),
                      description=html_to_text(x.get("description") or ""),
                      salary=salary(x.get("minSalary"), x.get("maxSalary"), x.get("currency") or "", x.get("salaryPeriod") or ""),
                      tags=[s for s in _list(x.get("seniority")) if isinstance(s, str)])


def _jobicy(cfg):
    host, seen = "jobicy.com", set()
    for term in _terms(cfg, 3):
        j = _dict(get_json(f"https://{host}/api/jobs?count=50&tag={urllib.parse.quote(term)}", host))
        for x in _list(j.get("jobs")):
            x = _dict(x)
            if x.get("id") in seen:
                continue
            seen.add(x.get("id"))
            geo = x.get("jobGeo") if isinstance(x.get("jobGeo"), str) else ""
            yield job("jobicy", x.get("id"), x.get("jobTitle"), x.get("companyName"), x.get("url"), location=geo or "Worldwide",
                      remote=True, regions=[g.strip() for g in geo.split(",")] if geo else [],
                      job_type=", ".join(t for t in _list(x.get("jobType")) if isinstance(t, str)), posted=x.get("pubDate"),
                      description=html_to_text(x.get("jobDescription") or ""),
                      salary=salary(x.get("salaryMin"), x.get("salaryMax"), x.get("salaryCurrency") or "", x.get("salaryPeriod") or ""),
                      tags=[x.get("jobLevel")] if isinstance(x.get("jobLevel"), str) else [])


def _remoteok(cfg):
    for x in _list(get_json("https://remoteok.com/api", "remoteok.com")):
        x = _dict(x)
        if not x.get("position"):
            continue  # the first element is the site's notice
        loc = x.get("location") if isinstance(x.get("location"), str) else ""
        yield job("remoteok", x.get("id"), x.get("position"), x.get("company"), x.get("url"), apply_url=x.get("apply_url"),
                  location=loc or "Worldwide", remote=True, regions=[loc] if loc else [], posted=x.get("date"),
                  description=html_to_text(x.get("description") or ""), salary=salary(x.get("salary_min"), x.get("salary_max"), "USD", "year"),
                  tags=[t for t in _list(x.get("tags")) if isinstance(t, str)])


def _arbeitnow(cfg):
    j = _dict(get_json("https://www.arbeitnow.com/api/job-board-api?page=1", "www.arbeitnow.com"))
    for x in _list(j.get("data")):
        x = _dict(x)
        yield job("arbeitnow", x.get("slug"), x.get("title"), x.get("company_name"), x.get("url"), location=x.get("location"),
                  remote=True if x.get("remote") is True else None,
                  job_type=", ".join(t for t in _list(x.get("job_types")) if isinstance(t, str)), posted=x.get("created_at"),
                  description=html_to_text(x.get("description") or ""), tags=[t for t in _list(x.get("tags")) if isinstance(t, str)])


def _workingnomads(cfg):
    for x in _list(get_json("https://www.workingnomads.com/api/exposed_jobs/", "www.workingnomads.com")):
        x = _dict(x)
        url = x.get("url") if isinstance(x.get("url"), str) else ""
        m = re.search(r"/(\d+)/?$", url)
        loc = x.get("location") if isinstance(x.get("location"), str) else ""
        yield job("workingnomads", m.group(1) if m else url[-60:], x.get("title"), x.get("company_name"), url,
                  location=loc or "Worldwide", remote=True, regions=[r.strip() for r in loc.split(",")] if loc else [],
                  posted=x.get("pub_date"), description=html_to_text(x.get("description") or ""),
                  tags=[t.strip() for t in str(x.get("tags") or "").split(",")])


def _remotive(cfg):
    j = _dict(get_json("https://remotive.com/api/remote-jobs", "remotive.com"))
    for x in _list(j.get("jobs")):
        x = _dict(x)
        loc = x.get("candidate_required_location") if isinstance(x.get("candidate_required_location"), str) else ""
        yield job("remotive", x.get("id"), x.get("title"), x.get("company_name"), x.get("url"), location=loc or "Worldwide",
                  remote=True, regions=[r.strip() for r in loc.split(",")] if loc else [], job_type=str(x.get("job_type") or "").replace("_", " "),
                  posted=x.get("publication_date"), description=html_to_text(x.get("description") or ""),
                  salary=x.get("salary") if isinstance(x.get("salary"), str) else "",
                  tags=[t for t in _list(x.get("tags")) if isinstance(t, str)])


# id: (label, reader, site to credit and link back to, what it covers, hours to wait before asking again)
FEEDS = {
    "himalayas": ("Himalayas", _himalayas, "https://himalayas.app", "Remote jobs worldwide, searched with your terms", 4),
    "jobicy": ("Jobicy", _jobicy, "https://jobicy.com", "Remote jobs, searched with your terms", 4),
    "remoteok": ("Remote OK", _remoteok, "https://remoteok.com", "Remote jobs, mostly tech", 4),
    "arbeitnow": ("Arbeitnow", _arbeitnow, "https://www.arbeitnow.com", "Jobs in Germany and Europe, some remote", 4),
    "workingnomads": ("Working Nomads", _workingnomads, "https://www.workingnomads.com", "Remote jobs", 4),
    "remotive": ("Remotive", _remotive, "https://remotive.com", "Remote jobs (a small free sample, a day behind)", 8),
}
BOARD_HOURS = 1


def feed_jobs(feed, cfg):
    if feed not in FEEDS:
        raise SourceError("unknown feed")
    return [j for j in FEEDS[feed][1](cfg) if j]


# Companies to suggest to someone who has none on their list yet, per country: (board, token, name). Each one had a
# public board with open jobs in that country when it was checked (Israel: 2026-12-31). Boards move, so the search
# simply reports a company whose board stopped answering.
STARTERS = {
    "Israel": [("greenhouse", "catonetworks", "Cato Networks"), ("greenhouse", "wizinc", "Wiz"), ("greenhouse", "jfrog", "JFrog"),
               ("greenhouse", "payoneer", "Payoneer"), ("greenhouse", "via", "Via"), ("greenhouse", "riskified", "Riskified"),
               ("greenhouse", "appsflyer", "AppsFlyer"), ("greenhouse", "similarweb", "Similarweb"),
               ("greenhouse", "connecteam", "Connecteam"), ("greenhouse", "nice", "NICE"), ("lever", "walkme", "WalkMe"),
               ("ashby", "honeybook", "HoneyBook"), ("greenhouse", "axonius", "Axonius"), ("greenhouse", "gongio", "Gong"),
               ("greenhouse", "torq", "Torq"), ("greenhouse", "taboola", "Taboola"),
               ("greenhouse", "transmitsecurity", "Transmit Security"), ("greenhouse", "fireblocks", "Fireblocks")],
}


def catalog():
    """What the panel shows on its sources page."""
    return {"boards": [{"id": k, "label": v[0], "example": v[2]} for k, v in BOARDS.items()],
            "feeds": [{"id": k, "label": v[0], "site": v[2], "about": v[3]} for k, v in FEEDS.items()],
            "starters": {c: [{"ats": a, "token": t, "name": n} for a, t, n in items] for c, items in STARTERS.items()}}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        if sys.argv[1:2] == ["detect"]:
            print(json.dumps(detect_board(sys.argv[2])))
        elif sys.argv[1:2] == ["board"]:
            rows = board_jobs(sys.argv[2], sys.argv[3])
            print(json.dumps([{k: (v[:200] if k == "description" else v) for k, v in r.items()} for r in rows[:5]], ensure_ascii=False, indent=1))
            print(len(rows), "jobs", file=sys.stderr)
        elif sys.argv[1:2] == ["feed"]:
            rows = feed_jobs(sys.argv[2], {"search_terms_en": sys.argv[3:] or ["junior developer"]})
            print(json.dumps([{k: (v[:200] if k == "description" else v) for k, v in r.items()} for r in rows[:5]], ensure_ascii=False, indent=1))
            print(len(rows), "jobs", file=sys.stderr)
        else:
            sys.exit(__doc__)
    except SourceError as e:
        sys.exit(f"Could not read it: {e}")
