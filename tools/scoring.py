#!/usr/bin/env python3
"""Read what a job posting asks for, filter it by the candidate's rules and score the fit, without AI.

Everything here is plain text matching, so the score can always be explained: each part says what it found.
It never changes the resume and never adds a skill; it only compares.

The score is out of 100: skills 40, title 20, level 20, location 10, freshness 10. Missing information gets a
neutral value instead of being ignored, so a three-line posting cannot outrank a detailed one, and a job that asks
for more experience than the candidate's limit is capped however well the skills match.

    python tools/scoring.py posting.txt            # prints what the posting asks for and the score
"""
import datetime as dt
import json
import re
import sys
from pathlib import Path

# Common skills per field, to spot what a posting asks for that the resume doesn't mention.
KNOWN = {
    "software": ["JavaScript", "TypeScript", "Python", "Java", "C#", ".NET", "Go", "Kotlin", "PHP", "Ruby", "React",
                 "Angular", "Vue", "Next.js", "Node.js", "Express", "Spring", "Django", "Flask", "REST API", "GraphQL",
                 "SQL", "PostgreSQL", "MySQL", "MongoDB", "Redis", "Git", "Docker", "Microservices", "HTML", "CSS"],
    "devops": ["Linux", "Bash", "Docker", "Kubernetes", "Helm", "Terraform", "Ansible", "CI/CD", "Jenkins",
               "GitHub Actions", "GitLab CI", "ArgoCD", "AWS", "Azure", "GCP", "Prometheus", "Grafana", "Python",
               "Networking", "Nginx", "ELK"],
    "data": ["SQL", "Python", "Pandas", "NumPy", "Excel", "Power BI", "Tableau", "Looker", "ETL", "Airflow", "Spark",
             "Snowflake", "BigQuery", "dbt", "Statistics", "Machine Learning", "R"],
    "qa": ["Selenium", "Cypress", "Playwright", "Postman", "API testing", "Jira", "TestRail", "Python", "Java", "SQL",
           "CI/CD", "Test automation"],
    "it": ["Windows Server", "Active Directory", "Microsoft 365", "Azure AD", "Networking", "TCP/IP", "DNS", "DHCP",
           "VMware", "Linux", "PowerShell", "Intune", "ITIL"],
    "security": ["SIEM", "Splunk", "SOC", "Incident response", "Firewalls", "Networking", "Linux", "Python",
                 "Vulnerability management", "IAM", "OWASP"],
    "design": ["Figma", "Sketch", "Adobe XD", "Photoshop", "Illustrator", "InDesign", "After Effects", "Prototyping",
               "User research", "Wireframing", "Design systems", "Usability testing", "Accessibility",
               "Interaction design", "Information architecture", "Motion design", "Webflow", "Framer"],
    "product": ["Jira", "Confluence", "Roadmap", "A/B testing", "Analytics", "SQL", "Agile", "Scrum", "Kanban",
                "User stories", "KPIs", "OKRs", "PRD", "User research", "Go-to-market", "Mixpanel", "Amplitude",
                "Stakeholder management", "Backlog"],
    "marketing": ["SEO", "SEM", "PPC", "Google Ads", "Google Analytics", "Meta Ads", "LinkedIn Ads",
                  "Content marketing", "Email marketing", "Marketing automation", "HubSpot", "Marketo", "Mailchimp",
                  "Copywriting", "Social media", "CRM", "WordPress", "Canva", "Lead generation"],
    "sales": ["CRM", "Salesforce", "HubSpot", "Lead generation", "Prospecting", "Cold calling", "Outbound",
              "Negotiation", "B2B", "B2C", "SaaS", "Pipeline management", "Account management", "Forecasting",
              "Customer success", "Upselling", "Renewals", "LinkedIn Sales Navigator"],
    "hr": ["Recruiting", "Sourcing", "Talent acquisition", "ATS", "Greenhouse", "Workday", "LinkedIn Recruiter",
           "Onboarding", "Employee relations", "Employer branding", "HRIS", "BambooHR", "HiBob", "Payroll",
           "Performance management", "Labor law"],
    "finance": ["Excel", "Accounting", "Bookkeeping", "Payroll", "Financial reporting", "Financial modeling",
                "Budgeting", "Forecasting", "Accounts payable", "Accounts receivable", "Reconciliation", "Tax", "VAT",
                "Audit", "IFRS", "GAAP", "SAP", "Priority", "NetSuite", "QuickBooks", "Xero", "ERP", "CPA", "SQL",
                "Power BI"],
    "support": ["Zendesk", "Intercom", "Freshdesk", "Salesforce", "Jira", "Ticketing", "Customer service",
                "Technical support", "Troubleshooting", "SLA", "Knowledge base", "Live chat", "Excel",
                "Process improvement", "Logistics", "Scheduling", "Vendor management", "CRM", "SQL"],
}
TECH_FIELDS = ("software", "devops", "data", "qa", "it", "security")
MAX_EXTRA_SKILLS = 60

# Other ways postings write the same skill. Keys and values are compared in lower case.
ALIASES = {
    "javascript": ["js", "ecmascript", "es6"],
    "typescript": ["ts"],
    "node.js": ["node", "nodejs"],
    "react": ["react.js", "reactjs"],
    "vue": ["vue.js", "vuejs"],
    "angular": ["angularjs", "angular.js"],
    "next.js": ["nextjs"],
    "express": ["express.js", "expressjs"],
    "c#": ["c sharp", "csharp"],
    ".net": ["dotnet", "dot net", "asp.net", ".net core"],
    "asp.net": ["asp.net core", "aspnet"],
    "go": ["golang"],
    "kubernetes": ["k8s"],
    "postgresql": ["postgres"],
    "mongodb": ["mongo"],
    "sql": ["t-sql", "pl/sql"],
    "sql server": ["mssql", "ms sql", "microsoft sql server"],
    "ci/cd": ["cicd", "ci cd", "continuous integration", "continuous delivery", "continuous deployment"],
    "aws": ["amazon web services"],
    "gcp": ["google cloud", "google cloud platform"],
    "azure": ["microsoft azure"],
    "rest api": ["rest apis", "restful", "restful api", "restful apis", "rest"],
    "html5": ["html"],
    "html": ["html5"],
    "css": ["css3", "scss", "sass"],
    "machine learning": ["ml"],
    "power bi": ["powerbi"],
    "github actions": ["gh actions"],
    "microsoft 365": ["office 365", "m365", "o365"],
    "active directory": ["ad ds"],
    "test automation": ["automated testing", "automation testing"],
    "ai agents": ["agentic", "llm agents", "ai agent", "agents"],
    "prompt engineering": ["prompt design", "prompting"],
    "mcp": ["model context protocol"],
}

# Names that are also everyday words: matched only with their capital letter ("Spring Boot", not "spring 2026").
CAPITALIZED = {"spring", "swift", "spark", "chef", "puppet", "express", "flask", "rust", "ruby", "react", "looker",
               "sketch", "content", "analytics", "roadmap", "negotiation", "statistics", "networking", "accessibility",
               "priority", "framer", "illustrator"}
# And the shortest ones only inside a list of technologies ("Python, Go and Rust"), never "go to market".
LIST_ONLY = {"go", "r", "c"}

NICE_HEADING = re.compile(
    r"nice[\s-]to[\s-]have|advantages?\b|bonus( points)?\b|preferred\b|a plus\b|\bpluses\b|good to have|"
    r"would be great|יתרון|יתרונות", re.I)
MUST_HEADING = re.compile(
    r"requirements?\b|must[\s-]haves?\b|qualifications\b|what you('ll)? (bring|need)|who you are|you have\b|"
    r"skills (needed|required)|about you\b|דרישות|חובה|כישורים נדרשים", re.I)
BODY_HEADING = re.compile(
    r"^(responsibilities|what you('ll| will) do|the role|about the (role|job|position)|your (role|mission)|"
    r"תיאור התפקיד|תחומי אחריות)\b", re.I)
OTHER_HEADING = re.compile(
    r"^(about (us|the (company|team))|who we are|our (stack|story|values|mission)|benefits|perks|what we offer|"
    r"why (join )?us|how to apply|equal opportunity|על החברה|מה אנחנו מציעים)\b", re.I)
NOT_NEEDED = re.compile(r"\bno (prior |previous )?[^.\n]{0,40}(required|needed|necessary)\b|\bnot (required|needed|necessary)\b|"
                        r"\bwithout (prior|previous)\b|לא נדרש|אין צורך", re.I)
SECTION_WEIGHT = {"must": 1.0, "body": 0.7, "nice": 0.35}

YEARS_EN = re.compile(
    r"(?<![\w.$€£(])(\d{1,2})\s*(?:\+|plus)?\s*(?:(?:-|–|—|to)\s*(\d{1,2})\s*\+?\s*)?(?:years?|yrs?)(?![\w-])", re.I)
YEARS_HE = re.compile(r"(?<![\w.])(\d{1,2})\s*\+?\s*(?:(?:-|–|עד)\s*(\d{1,2})\s*\+?\s*)?שנ(?:ים|ות|ה|ת)")
YEARS_HE_WORDS = [(re.compile(r"שנתיים"), 2), (re.compile(r"שנת ניסיון|שנה של ניסיון|שנה ניסיון"), 1)]
EXPERIENCE_NEAR = re.compile(r"experience|experienced|working with|hands[\s-]on|background|ניסיון", re.I)
NOT_EXPERIENCE = re.compile(r"in business|founded|anniversary|degree|studies|old\b|warranty|contract of|ותק החברה", re.I)
JUNIOR_WORDS = re.compile(
    r"\b(junior|jr\.?|entry[\s-]level|new[\s-]grad(uate)?s?|graduates?|grad|intern(ship)?|student|trainee|"
    r"no experience|0\s*[-–]\s*[12] years?|early[\s-]career)\b|ג'וניור|ג׳וניור|ללא ניסיון|סטודנט|מתמחה|בוגר", re.I)
REMOTE = re.compile(r"\b(fully[\s-]remote|remote|work from home|wfh|work from anywhere|distributed team)\b|עבודה מהבית|מרחוק", re.I)
HYBRID = re.compile(r"\bhybrid\b|היברידי", re.I)
ONSITE = re.compile(r"\b(on[\s-]?site|in[\s-]office|office[\s-]based)\b|מהמשרד|במשרדי החברה", re.I)
JOB_TYPES = {
    "internship": re.compile(r"\b(intern|internship)\b|התמחות", re.I),
    "student": re.compile(r"\b(student|working student|werkstudent)\b|סטודנט", re.I),
    "part_time": re.compile(r"\bpart[\s-]time\b|משרה חלקית", re.I),
    "contract": re.compile(r"\b(contract|contractor|fixed[\s-]term|temporary)\b", re.I),
    "freelance": re.compile(r"\bfreelance(r)?\b|פרילנס", re.I),
}
FLAGS = [
    ("security clearance", re.compile(r"security clearance|סיווג ביטחוני", re.I)),
    ("no visa sponsorship", re.compile(r"\b(no|not|unable to|cannot|can't|won't)\b[^.\n]{0,40}\bsponsor", re.I)),
    ("citizens or residents only", re.compile(r"\b(must be (a )?(us|u\.s\.|eu|uk) (citizen|resident)|citizens only)\b", re.I)),
    ("shift work", re.compile(r"\b(night shifts?|shift work|rotating shifts?)\b|משמרות", re.I)),
]
# Words that say how senior a title is, or nothing at all: ignored when comparing a title with the target roles.
TITLE_NOISE = {"junior", "jr", "entry", "level", "graduate", "grad", "intern", "internship", "student", "trainee",
               "associate", "senior", "sr", "mid", "ii", "iii", "i", "the", "a", "an", "and", "of", "for", "in", "at",
               "remote", "hybrid", "m", "f", "d", "w", "x", "new"}
TITLE_SAME = {"engineer": "developer", "programmer": "developer", "dev": "developer", "swe": "software developer",
              "fullstack": "full stack", "full-stack": "full stack", "frontend": "front end", "front-end": "front end",
              "backend": "back end", "back-end": "back end", "sre": "site reliability developer",
              "sdet": "qa automation developer", "tester": "qa",
              "מפתח": "developer", "מפתחת": "developer", "מהנדס": "developer", "מהנדסת": "developer",
              "פולסטאק": "full stack", "ג'וניור": "junior"}
POINTS = {"skills": 40, "title": 20, "level": 20, "location": 10, "freshness": 10}
PART_LABELS = {"skills": "Skills", "title": "Title", "level": "Level", "location": "Location", "freshness": "Freshness"}
CAP_OVER_LIMIT = 60  # a job that asks one year more than the candidate's limit never scores above this
THIN_POSTING, CAP_THIN = 200, 65  # a posting with fewer characters than this never scores above the cap


# ---------- skill matching ----------

def term_re(term):
    """Whole-word match that also works for C#, .NET, Node.js, CI/CD."""
    t = re.escape(term.lower()).replace(r"\ ", r"[\s-]?")
    return re.compile(r"(?<![\w.#+])" + t + r"(?![\w#+])")


def variants(term):
    """The term and the other common ways to write it, lower case."""
    t = term.strip().lower()
    out = {t, t.replace(".js", "js"), t.replace(" ", "")} if len(t) > 1 else {t}
    out.update(ALIASES.get(t, []))
    out.discard("")
    return out


_re_cache = {}


def count(term, text):
    """How many times the text mentions the skill, in any of its spellings.

    Names that are also everyday words (Go, Spring, Swift…) must be written with their capital letter, and the
    shortest ones (Go, R, C) must also sit in a list of technologies, so "go to market" is not a language."""
    key = term.strip().lower()
    if key in LIST_ONLY:
        rx = _re_cache.get("=" + key)
        if rx is None:
            name = re.escape(term.strip())
            rx = _re_cache["=" + key] = re.compile(
                r"(?:[,/(|•·:]\s*|\b(?:in|with|and|or)\s+)" + name + r"(?![\w#+.-])|"
                r"(?<![\w.#+-])" + name + r"(?=\s*[,/)|]|\s+(?:and|or|developers?|engineers?|programming|language|experience)\b)")
        best = len(rx.findall(text))
        low = text.lower()
        for v in variants(term) - {key}:
            best = max(best, len(_cached(v).findall(low)))
        return best
    if key in CAPITALIZED:
        rx = _re_cache.get("^" + key)
        if rx is None:
            rx = _re_cache["^" + key] = re.compile(r"(?<![\w.#+])" + re.escape(term.strip()[:1].upper() + term.strip()[1:]) + r"(?![\w#+])")
        return len(rx.findall(text))
    low = text.lower()
    return max(len(_cached(v).findall(low)) for v in variants(term))


def _cached(v):
    rx = _re_cache.get(v)
    if rx is None:
        rx = _re_cache[v] = term_re(v)
    return rx


# ---------- reading a posting ----------

def split_sections(text):
    """[(line, kind)] with kind must / body / nice. Company blurbs and benefits are left out: the stack a company
    lists about itself is not a requirement."""
    out, mode = [], "body"
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        bare = line.strip("#*:-–•· \t")
        bullet = bool(re.match(r"[-*•·–]\s|\d{1,2}[.)]\s", line))
        heading = not bullet and len(bare) <= 60 and (
            line.endswith(":") or line.startswith("#") or (len(bare.split()) <= 5 and not bare.endswith(".")))
        head, colon, rest = line.partition(":")
        if colon and rest.strip() and not bullet and len(head) <= 40:  # "Bonus: Terraform" = heading + content
            kind = "nice" if NICE_HEADING.search(head) else "must" if MUST_HEADING.search(head) else None
            if kind:
                mode = kind
                out.append((rest.strip(), kind))
                continue
        if heading:
            kind = "nice" if NICE_HEADING.search(bare) else "must" if MUST_HEADING.search(bare) else \
                "other" if OTHER_HEADING.search(bare) else "body" if BODY_HEADING.search(bare) else None
            if kind:
                mode = kind
                continue
        if mode == "other" or NOT_NEEDED.search(line):
            continue
        out.append((line, "nice" if mode == "nice" or NICE_HEADING.search(line) else mode))
    return out


def years_asked(lines):
    """The most years of experience one requirement asks for (the low end of a range), or None."""
    found = []
    for line, kind in lines:
        if kind == "nice":
            continue
        for rx in (YEARS_EN, YEARS_HE):
            for m in rx.finditer(line):
                lo = int(m.group(1))
                near = line[max(0, m.start() - 60):m.end() + 60]
                if 0 < lo <= 20 and EXPERIENCE_NEAR.search(near) and not NOT_EXPERIENCE.search(near):
                    found.append(lo)
        for rx, n in YEARS_HE_WORDS:
            if rx.search(line):
                found.append(n)
    return max(found) if found else None


def requirements(title, text, location=""):
    """What the posting asks for, as far as plain text shows it."""
    lines = split_sections(text)
    both = f"{title}\n{location}\n{text}"
    types = [k for k, rx in JOB_TYPES.items() if rx.search(title)] or \
            [k for k in ("internship", "student", "part_time") if JOB_TYPES[k].search(text[:600])]
    place = "remote" if REMOTE.search(both) and not ONSITE.search(title) else None
    if HYBRID.search(both):
        place = "hybrid"
    elif place is None and ONSITE.search(both):
        place = "onsite"
    return {"years": years_asked(lines), "junior_words": bool(JUNIOR_WORDS.search(title) or JUNIOR_WORDS.search(text[:500])),
            "job_types": types or ["full_time"], "place": place,
            "flags": [name for name, rx in FLAGS if rx.search(both)], "lines": lines}


def title_tokens(s):
    s = s.lower().replace("״", '"').replace("׳", "'")
    for a, b in TITLE_SAME.items():
        s = re.sub(r"(?<![\w'])" + re.escape(a) + r"(?![\w'])", b, s)
    return {t for t in re.findall(r"[\w#+.']+", s) if t.strip(".'") and t.strip(".'") not in TITLE_NOISE}


def title_fit(title, roles):
    """0..1: how much of the closest target role's wording the title has."""
    tt = title_tokens(title)
    best = 0.0
    for role in roles or []:
        rt = title_tokens(re.sub(r"\(.*?\)", " ", role))
        if rt and tt:
            best = max(best, len(tt & rt) / len(rt))
    return best


# ---------- filters ----------

def _word(w):
    return re.compile(r"(?<![\w])" + re.escape(w.strip().lower()) + r"(?![\w])")


def _company_key(s):
    s = re.sub(r"\b(ltd|inc|llc|corp|co|group|gmbh|plc|technologies|בע\"?מ|בעמ)\b", " ", s.lower())
    return re.sub(r"[^\w]+", " ", s).strip()


def max_years(cfg):
    mx = (cfg.get("seniority") or {}).get("max_years_required")
    return mx if isinstance(mx, int) and not isinstance(mx, bool) else 2


def place_names(cfg):
    """Lower-case place names that count as 'here': the country, the search location, the city, preferred cities."""
    cand = cfg.get("candidate") or {}
    names = [cfg.get("country", ""), cfg.get("search_location", "")] + (cand.get("city", "") or "").split(",") + \
        list((cfg.get("locations") or {}).get("preferred") or [])
    return [n.strip().lower() for n in names if isinstance(n, str) and len(n.strip()) >= 2]


def is_remote_job(job, place_guess):
    """Remote for real: the source says so, or the title or location line does. A posting whose text merely mentions
    remote work ("we collaborate with remote teams") counts only when it names no location at all: a job listed in
    New York is in New York."""
    if job.get("remote") is True:
        return True
    if place_guess != "remote":
        return False
    where = job.get("location") or ""
    return not where.strip() or bool(REMOTE.search(f"{job.get('title', '')}\n{where}"))


def filter_reason(job, req, cfg):
    """Why the candidate's own rules rule this job out, or '' when it passes."""
    title, text = job.get("title", ""), job.get("description", "")
    low_title, both = title.lower(), f"{title}\n{text}"
    low_all = both.lower()
    sen, loc = cfg.get("seniority") or {}, cfg.get("locations") or {}
    for w in sen.get("exclude_title_words") or []:
        if w.strip() and _word(w).search(low_title):
            return f"title has “{w.strip()}”"
    mx = max_years(cfg)
    if req["years"] is not None and req["years"] > mx + 1:  # one year over is kept, flagged and capped
        return f"asks {req['years']}+ years (your limit is {mx})"
    ck = _company_key(job.get("company", ""))
    for c in cfg.get("exclude_companies") or []:
        if c.strip() and _company_key(c) == ck:
            return "a company you never apply to"
    for k in cfg.get("exclude_keywords") or []:
        if k.strip() and _word(k).search(low_all):
            return f"mentions “{k.strip()}”"
    must = [k for k in cfg.get("must_have_keywords") or [] if k.strip()]
    if must and not any(count(k, both) for k in must):
        return "none of your must-have keywords"
    allowed = cfg.get("job_types") or {}
    types = req["job_types"]
    if allowed and not any(allowed.get(t, False) for t in types):
        return f"job type: {types[0].replace('_', '-')}"
    if "student" in types and not sen.get("include_student_positions", True):
        return "student position"
    if req["place"] == "hybrid" and loc.get("accept_hybrid") is False:
        return "hybrid (switched off)"
    place = job.get("location", "").lower()
    here = place_names(cfg)
    is_remote = is_remote_job(job, req["place"])
    if is_remote and loc.get("accept_remote") is False and not any(h in place for h in here):
        return "remote (switched off)"
    if req["place"] == "onsite" and not is_remote and loc.get("accept_onsite") is False:
        return "on-site only (switched off)"
    if not is_remote and place and here and not any(h in place for h in here):
        return f"location: {job.get('location', '')[:40]}"
    return ""


# ---------- score ----------

def freshness(posted, today=None):
    """(0..1, note). An unknown date is neutral, not good."""
    try:
        days = ((today or dt.date.today()) - dt.date.fromisoformat(posted)).days
    except (TypeError, ValueError):
        return 0.5, "date unknown"
    v = 1.0 if days <= 2 else 0.7 if days <= 7 else 0.4 if days <= 14 else 0.1 if days <= 30 else 0.0
    return v, "posted today" if days <= 0 else f"posted {days} day{'s' if days != 1 else ''} ago"


def skill_pool(field, extra_skills=()):
    """The skills to look for in a posting beyond the resume's own. The technical fields share one list (a developer
    posting asks for AWS too); any other known field has its own; the candidate's own list (extra_skills) is always
    added. A field we have no list for ("other") uses only the candidate's list, and no field at all means every list."""
    own = [s.strip() for s in extra_skills or () if isinstance(s, str) and s.strip()][:MAX_EXTRA_SKILLS]
    if field in TECH_FIELDS:
        fields = TECH_FIELDS
    elif field in KNOWN:
        fields = (field,)
    elif field and (field == "other" or own):
        fields = ()
    else:
        fields = tuple(KNOWN)
    return list(dict.fromkeys(own + [k for f in fields for k in KNOWN[f]]))


def skills_asked(lines, resume_skills, field, resume_text="", extra_skills=()):
    """{skill: (weight, have)} for every skill the posting names. weight: 1 in a requirements section, 0.7 in the
    body, 0.35 when it is nice-to-have. have: it is on the resume (a skill line, or anywhere in its text).
    In an "A, B or C" line, one that the candidate has covers the others."""
    have_all = set()
    for s in resume_skills:
        have_all |= variants(s)
    pool = skill_pool(field, extra_skills)
    extra = [k for k in pool if not (variants(k) & have_all)]
    in_resume = {k for k in extra if resume_text and count(k, resume_text)}
    found = {}
    for line, kind in lines:
        w = SECTION_WEIGHT[kind]
        here = [(s, True) for s in resume_skills if count(s, line)] + [(k, k in in_resume) for k in extra if count(k, line)]
        if len(here) > 1 and re.search(r"\bor\b|/|\bאו\b", line, re.I):  # alternatives: one of them is enough
            here = [(s, h) for s, h in here if h] or here[:1]  # none known: one gap, not three
        for s, h in here:
            if s not in found or found[s][0] < w:
                found[s] = (w, h)
    return found


def verdict(total, matched, missing, flags, fresh_note):
    word = "Strong fit" if total >= 75 else "Possible fit" if total >= 55 else "Weak fit"
    if any(f.startswith("posted over") for f in flags):  # still listed, but old: say so before anything else
        word = "Old posting, check it is still open. On paper a " + word.lower()
        flags = [f for f in flags if not f.startswith("posted over")]
    bits = [word + (": " + ", ".join(matched[:3]) if matched else "")]
    if fresh_note.startswith("posted"):
        bits.append(fresh_note)
    watch = flags[:2] + (["asks for " + ", ".join(missing[:2])] if missing else [])
    if watch:
        bits.append("watch out: " + "; ".join(watch))
    return " · ".join(bits)


def score(job, cfg, skills, today=None, resume_text=""):
    """Score one job for one resume version. skills: {label: [items]} from the resume's skill lines; resume_text:
    the whole resume as text (optional), so a skill named in a project counts as known.

    Returns {"score": 0-100, "score10": 1-10, "verdict", "parts": [...], "matched", "missing", "missing_nice",
    "years", "flags", "filtered": reason or ""}."""
    title, text = job.get("title", ""), job.get("description", "") or ""
    req = requirements(title, text, job.get("location", ""))
    flat = list(dict.fromkeys(i for items in skills.values() for i in items))
    found = skills_asked([(title, "must")] + req["lines"], flat, cfg.get("field"), resume_text, cfg.get("extra_skills"))
    matched = [s for s, (w, h) in found.items() if h]
    missing = [s for s, (w, h) in found.items() if not h and w >= 0.7]
    missing_nice = [s for s, (w, h) in found.items() if not h and w < 0.7]
    w_have = sum(w for w, h in found.values() if h)
    w_all = sum(w for w, _ in found.values())
    parts, flags, cap = {}, list(req["flags"]), 100
    # Smoothed: 1 of 1 is not a perfect match, and a posting that names no skills gets a neutral 40%.
    parts["skills"] = ((w_have + 1.0) / (w_all + 2.5),
                       (f"{len(matched)} of {len(found)} skills it names are on your resume" +
                        ("; it names few, so this part stays below full marks" if len(matched) == len(found) < 6 else ""))
                       if found else "names no skills we know, so this part is neutral")
    tf = title_fit(title, cfg.get("target_roles"))
    parts["title"] = (tf, "close to one of your target roles" if tf >= 0.99 else
                      "partly like your target roles" if tf >= 0.5 else "not like your target roles")
    mx, y = max_years(cfg), req["years"]
    if y is not None and y > mx:
        parts["level"] = (0.0, f"asks {y}+ years, above your limit of {mx}")
        flags.insert(0, f"asks {y}+ years")
        cap = CAP_OVER_LIMIT
    elif y is not None:
        parts["level"] = (1.0 if y < mx or req["junior_words"] else 0.75, f"asks {y}+ year{'s' if y != 1 else ''} of experience")
    elif req["junior_words"]:
        parts["level"] = (1.0, "says junior / entry level")
    else:
        parts["level"] = (0.5, "level not stated")
    loc_cfg = cfg.get("locations") or {}
    place = job.get("location", "").lower()
    preferred = [p.strip().lower() for p in loc_cfg.get("preferred") or [] if p.strip()]
    city = ((cfg.get("candidate") or {}).get("city", "") or "").split(",")[0].strip().lower()
    if place and (any(p in place for p in preferred) or (city and city in place)):
        parts["location"] = (1.0, "in one of your preferred cities")
    elif is_remote_job(job, req["place"]):
        parts["location"] = (1.0 if loc_cfg.get("accept_remote", True) else 0.0, "remote")
    elif place and any(h in place for h in place_names(cfg)):
        parts["location"] = (0.7, "in your country; check the distance")
    else:
        parts["location"] = (0.5, "location not stated" if not place else job.get("location", "")[:40])
    parts["freshness"] = freshness(job.get("posted", ""), today)
    if parts["freshness"][1].startswith("posted") and parts["freshness"][0] == 0.0:
        flags.append("posted over a month ago")

    if len(text.strip()) < THIN_POSTING:  # a title and two lines: not enough to call it a strong fit
        cap = min(cap, CAP_THIN)
        flags.append("very little text to judge by")
    total = min(cap, round(sum(POINTS[k] * v for k, (v, _) in parts.items())))
    return {
        "score": total, "score10": max(1, min(10, round(total / 10))),
        "verdict": verdict(total, matched, missing, flags, parts["freshness"][1]),
        "parts": [{"key": k, "label": PART_LABELS[k], "points": round(POINTS[k] * parts[k][0]), "of": POINTS[k],
                   "note": parts[k][1]} for k in POINTS],
        "matched": matched[:20], "missing": missing[:12], "missing_nice": missing_nice[:8],
        "years": y, "place": req["place"], "job_types": req["job_types"], "flags": flags, "capped": cap < 100,
        "filtered": filter_reason(job, req, cfg),
    }


def best_variant(job, cfg, skills_by_variant, today=None, texts=None):
    """Score the job against every resume version; return (variant name, its result). Ties keep the first version."""
    best = None
    for name, skills in skills_by_variant.items():
        r = score(job, cfg, skills, today, (texts or {}).get(name, ""))
        if best is None or r["score"] > best[1]["score"]:
            best = (name, r)
    return best


def relevant(job, cfg):
    """A cheap first gate for feeds that return every job: does the title look like what the candidate wants?"""
    title = job.get("title", "")
    if title_fit(title, cfg.get("target_roles")) >= 0.5:
        return True
    tt = title_tokens(title)
    for term in (cfg.get("search_terms_en") or []) + (cfg.get("search_terms_local") or []):
        words = title_tokens(term)
        if words and words <= tt:
            return True
    return False


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from common import load_config
    posting = Path(sys.argv[1]).read_text(encoding="utf-8")
    first, _, rest = posting.partition("\n")
    import subprocess
    out = subprocess.run([sys.executable, str(Path(__file__).with_name("tailor_resume.py")), "--list"],
                         capture_output=True, text=True, encoding="utf-8", check=True).stdout
    print(json.dumps(score({"title": first.strip("# "), "description": rest}, load_config(allow_example=True),
                           json.loads(out)), ensure_ascii=False, indent=2))
