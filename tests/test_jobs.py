"""Tests for Find jobs: scoring, the public-source readers and the inbox. No network: readers get recorded-shape
payloads, and the transport is tried against a server on this computer.

Run:  python -m unittest discover -s tests -v
"""
import datetime as dt
import http.client
import http.server
import json
import shutil
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config.json"
_created_config = False
if not CONFIG.exists():
    shutil.copy(ROOT / "config.example.json", CONFIG)
    _created_config = True

sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "ui"))
import jobs  # noqa: E402
import jobsources  # noqa: E402
import scoring  # noqa: E402
import server  # noqa: E402


def tearDownModule():
    if _created_config:
        CONFIG.unlink(missing_ok=True)


TODAY = dt.date(2026, 6, 1)
SKILLS = {"Languages": ["JavaScript", "TypeScript", "Python"], "Frameworks": ["React", "Node.js"], "Tools": ["Docker", "Git", "SQL"]}


def cfg(**over):
    c = {"field": "software", "country": "Israel", "search_location": "Israel", "candidate": {"city": "Tel Aviv, Israel"},
         "target_roles": ["Junior Full Stack Developer", "Junior Backend Developer"],
         "search_terms_en": ["junior developer"], "seniority": {"max_years_required": 2, "exclude_title_words": ["Senior", "Lead"],
                                                               "include_student_positions": True},
         "locations": {"preferred": ["Tel Aviv"], "accept_remote": True, "accept_hybrid": True},
         "job_types": {"full_time": True, "part_time": False, "student": True, "internship": True, "contract": False, "freelance": False}}
    c.update(over)
    return c


POSTING = """About us
We go to market fast every spring, with Kubernetes in our stack.

Requirements:
- 1-2 years of experience with JS and React
- Experience with NodeJS
- AWS, GCP or Azure
- Postgres
- No prior Kubernetes experience required

Nice to have:
- Terraform - an advantage
"""


def job(**over):
    j = {"uid": "t:1", "source": "t", "title": "Junior Full-Stack Engineer", "company": "Acme", "url": "https://acme.example/jobs/1",
         "apply_url": "https://acme.example/jobs/1", "location": "Tel Aviv, Israel", "remote": None, "regions": [], "job_type": "",
         "posted": "2026-05-30", "description": POSTING, "salary": "", "tags": []}
    j.update(over)
    return j


class SkillMatching(unittest.TestCase):
    def test_everyday_words_are_not_skills(self):
        self.assertEqual(scoring.count("Go", "we go to market and go fast"), 0)
        self.assertEqual(scoring.count("Go", "Python, Go and Rust"), 1)
        self.assertEqual(scoring.count("Spring", "starting this spring"), 0)
        self.assertEqual(scoring.count("Spring", "Java with Spring Boot"), 1)
        self.assertEqual(scoring.count("R", "our R&D team"), 0)

    def test_other_spellings_count(self):
        self.assertEqual(scoring.count("JavaScript", "strong js skills"), 1)
        self.assertEqual(scoring.count("Node.js", "NodeJS services"), 1)
        self.assertEqual(scoring.count("SQL", "we use PostgreSQL"), 0)  # a different skill

    def test_years_need_the_word_experience(self):
        self.assertEqual(scoring.years_asked([("25 years in business", "body"), ("2 years of experience", "must")]), 2)
        self.assertIsNone(scoring.years_asked([("founded 10 years ago", "body")]))
        self.assertEqual(scoring.years_asked([("לפחות 3 שנות ניסיון", "must")]), 3)
        self.assertEqual(scoring.years_asked([("3-5 years of experience", "must")]), 3)
        self.assertIsNone(scoring.years_asked([("5 years of experience", "nice")]))

    def test_sections(self):
        lines = dict((line, kind) for line, kind in scoring.split_sections(POSTING))
        self.assertNotIn("We go to market fast every spring, with Kubernetes in our stack.", lines)  # company blurb
        self.assertEqual(lines["- Postgres"], "must")
        self.assertEqual(lines["- Terraform - an advantage"], "nice")
        self.assertFalse(any("No prior Kubernetes" in line for line in lines))  # said it is not needed


class Fields(unittest.TestCase):
    def test_skill_pool_follows_the_field(self):
        tech = scoring.skill_pool("software")
        self.assertIn("AWS", tech)                                    # technical fields share one list
        self.assertNotIn("Recruiting", tech)
        hr = scoring.skill_pool("hr")
        self.assertIn("Recruiting", hr)
        self.assertNotIn("Kubernetes", hr)
        self.assertEqual(scoring.skill_pool("other"), [])             # no list for it: only the candidate's own
        self.assertEqual(scoring.skill_pool("other", ["Phlebotomy", " ", 7]), ["Phlebotomy"])
        self.assertEqual(scoring.skill_pool("software", ["Rust"])[0], "Rust")
        self.assertGreater(len(scoring.skill_pool(None)), len(tech))  # nothing chosen yet: every list
        for name, items in scoring.KNOWN.items():
            self.assertEqual(len(items), len({i.lower() for i in items}), name)

    def test_a_non_tech_posting_is_scored_with_its_own_skills(self):
        posting = "Requirements:\n- 1 year of recruiting experience\n- Sourcing on LinkedIn Recruiter\n- Workday\n- Kubernetes is not needed"
        c = cfg(field="hr", target_roles=["Junior Recruiter"])
        r = scoring.score(job(title="Junior Recruiter", description=posting), c, {"Skills": ["Recruiting", "Sourcing"]}, TODAY)
        self.assertEqual(r["filtered"], "")
        self.assertIn("Recruiting", r["matched"])
        self.assertIn("Workday", r["missing"])
        self.assertNotIn("Kubernetes", r["missing"])

    def test_own_skills_list_for_any_profession(self):
        posting = "Requirements:\n- Phlebotomy certificate\n- Experience with Epic\n- Excel"
        c = cfg(field="other", target_roles=["Nurse"], extra_skills=["Phlebotomy", "Epic"])
        r = scoring.score(job(title="Nurse", description=posting), c, {"Skills": ["Phlebotomy"]}, TODAY)
        self.assertIn("Phlebotomy", r["matched"])
        self.assertIn("Epic", r["missing"])
        self.assertNotIn("Excel", r["missing"])                       # not on the candidate's list, so not looked for


class WhereTheJobIs(unittest.TestCase):
    """A company board gives a location line and no 'remote' flag: the location decides, not a word in the text."""
    TEXT = POSTING + "\nWe work closely with remote teams around the world."

    def reason(self, **over):
        return jobs.evaluate(job(description=self.TEXT, remote=None, **over), cfg(), jobs.settings(cfg()), {"default": SKILLS}, {}, [], TODAY)["filtered"]

    def test_a_job_listed_abroad_is_not_remote_because_the_text_says_remote(self):
        self.assertIn("New York", self.reason(location="New York"))
        self.assertIn("United States", self.reason(location="United States"))
        self.assertEqual(self.reason(location="Tel Aviv"), "")
        self.assertEqual(self.reason(location="Tel Aviv | New York"), "")
        self.assertEqual(self.reason(location=""), "")                      # no location at all: the text is all we have

    def test_remote_for_another_country_on_a_company_board(self):
        for where in ("Remote US", "USA - Remote", "Remote (US)"):
            self.assertIn("remote, but only for", self.reason(location=where), where)
        self.assertEqual(self.reason(location="Remote - EMEA"), "")
        self.assertEqual(self.reason(location="Remote, Israel"), "")


class Starters(unittest.TestCase):
    def test_suggested_companies_are_well_formed(self):
        js = jobsources
        for country, items in js.STARTERS.items():
            self.assertEqual(len(items), len({(a, t) for a, t, _ in items}), country)
            for ats, token, name in items:
                self.assertIn(ats, js.BOARDS)
                self.assertRegex(token, r"^[A-Za-z0-9][A-Za-z0-9_-]{0,60}$")
                self.assertTrue(name.strip())
        self.assertIn("Israel", js.catalog()["starters"])


class Scoring(unittest.TestCase):
    def test_office_only_jobs_can_be_switched_off(self):
        office = job(description=POSTING + "\nThis is an on-site role, five days a week in our office.")
        self.assertEqual(scoring.score(office, cfg(), SKILLS, TODAY)["filtered"], "")
        c = cfg()
        c["locations"]["accept_onsite"] = False
        self.assertIn("on-site", scoring.score(office, c, SKILLS, TODAY)["filtered"])
        self.assertEqual(scoring.score(job(), c, SKILLS, TODAY)["filtered"], "")     # the posting does not say
        hybrid = job(description=POSTING + "\nHybrid: two days on-site.")
        self.assertEqual(scoring.score(hybrid, c, SKILLS, TODAY)["filtered"], "")

    def test_score_and_lists(self):
        r = scoring.score(job(), cfg(), SKILLS, TODAY)
        self.assertEqual(r["filtered"], "")
        self.assertGreaterEqual(r["score"], 70)
        self.assertIn("React", r["matched"])
        self.assertIn("PostgreSQL", r["missing"])
        self.assertEqual(r["missing_nice"], ["Terraform"])
        self.assertNotIn("Kubernetes", r["missing"] + r["missing_nice"])
        self.assertEqual(len({"AWS", "GCP", "Azure"} & set(r["missing"])), 1)  # "AWS, GCP or Azure" is one gap, not three
        self.assertEqual(sum(p["of"] for p in r["parts"]), 100)

    def test_one_of_a_list_is_enough(self):
        r = scoring.score(job(), cfg(), {**SKILLS, "Cloud": ["AWS"]}, TODAY)
        self.assertIn("AWS", r["matched"])
        self.assertNotIn("GCP", r["missing"])

    def test_skill_in_resume_text_counts(self):
        r = scoring.score(job(), cfg(), SKILLS, TODAY, resume_text="Deployed a side project on AWS")
        self.assertIn("AWS", r["matched"])

    def test_a_thin_posting_does_not_outrank_a_detailed_one(self):
        thin = scoring.score(job(description="React."), cfg(), SKILLS, TODAY)
        full = scoring.score(job(), cfg(), SKILLS, TODAY)
        self.assertLess(thin["score"], full["score"])

    def test_one_year_over_the_limit_is_kept_but_capped(self):
        r = scoring.score(job(description=POSTING.replace("1-2 years", "3+ years")), cfg(), SKILLS, TODAY)
        self.assertEqual(r["filtered"], "")
        self.assertLessEqual(r["score"], scoring.CAP_OVER_LIMIT)
        self.assertTrue(r["capped"])
        self.assertIn("asks 3+ years", r["flags"])

    def test_filters(self):
        c = cfg()
        far = scoring.score(job(description=POSTING.replace("1-2 years", "5 years")), c, SKILLS, TODAY)
        self.assertIn("5+ years", far["filtered"])
        self.assertIn("Senior", scoring.score(job(title="Senior Full Stack Developer"), c, SKILLS, TODAY)["filtered"])
        self.assertIn("location", scoring.score(job(location="Berlin, Germany"), c, SKILLS, TODAY)["filtered"])
        self.assertEqual(scoring.score(job(location="Berlin, Germany", remote=True), c, SKILLS, TODAY)["filtered"], "")
        c2 = cfg(exclude_companies=["ACME Ltd"])
        self.assertIn("never apply", scoring.score(job(), c2, SKILLS, TODAY)["filtered"])
        c3 = cfg(job_types={"full_time": True, "internship": False})
        self.assertIn("internship", scoring.score(job(title="Software Engineering Intern"), c3, SKILLS, TODAY)["filtered"])

    def test_title_gate(self):
        c = cfg()
        self.assertTrue(scoring.relevant({"title": "Full Stack Developer"}, c))
        self.assertTrue(scoring.relevant({"title": "מפתח/ת פולסטאק ג'וניור"}, c))
        self.assertFalse(scoring.relevant({"title": "Account Executive"}, c))

    def test_best_resume_version(self):
        name, r = scoring.best_variant(job(), cfg(), {"ops": {"Tools": ["Terraform"]}, "web": SKILLS}, TODAY)
        self.assertEqual(name, "web")


class Addresses(unittest.TestCase):
    def test_detect_board(self):
        d = jobsources.detect_board
        self.assertEqual(d("https://job-boards.greenhouse.io/monzo/jobs/7654321"), {"ats": "greenhouse", "token": "monzo", "posting": "7654321"})
        self.assertEqual(d("https://jobs.lever.co/acme/6ed76ce8-4156-4b60-b120-403538bd66cd/apply")["posting"], "6ed76ce8-4156-4b60-b120-403538bd66cd")
        self.assertEqual(d("https://boards.greenhouse.io/embed/job_app?for=acme&token=123456"), {"ats": "greenhouse", "token": "acme", "posting": "123456"})
        self.assertEqual(d("https://acme.recruitee.com/o/some-job")["ats"], "recruitee")
        self.assertEqual(d("jobs.ashbyhq.com/ramp")["token"], "ramp")
        for bad in ("https://www.linkedin.com/jobs/view/1", "https://evil.example/jobs.lever.co/acme", "https://jobs.lever.co/",
                    "javascript:alert(1)", "", None, "https://jobs.lever.co.evil.example/acme"):
            self.assertIsNone(d(bad), bad)

    def test_only_the_source_s_own_host(self):
        for url, host in (("https://evil.example/x", "api.lever.co"), ("http://api.lever.co/v0/postings/a", "api.lever.co"),
                          ("https://api.lever.co:8443/v0", "api.lever.co"), ("https://user@api.lever.co/v0", "api.lever.co"),
                          ("https://a.b.recruitee.com/api/offers/", ".recruitee.com"), ("https://recruitee.com.evil.example/", ".recruitee.com"),
                          ("file:///etc/passwd", "api.lever.co")):
            with self.assertRaises(jobsources.SourceError, msg=url):
                jobsources.http_get(url, host)
        with self.assertRaises(jobsources.SourceError):
            jobsources.board_jobs("greenhouse", "../../x")
        with self.assertRaises(jobsources.SourceError):
            jobsources.board_jobs("nope", "acme")

    def test_links_and_text(self):
        self.assertEqual(jobsources.web_url("javascript:alert(1)"), "")
        self.assertEqual(jobsources.web_url("https://a.example/x y"), "")
        self.assertEqual(jobsources.web_url("https://a.example/x"), "https://a.example/x")
        text = jobsources.html_to_text("<h2>Req</h2><ul><li>Python</li><li>SQL &amp; <b>Git</b></li></ul><script>steal()</script><p>Bye</p>")
        self.assertIn("- Python", text)
        self.assertIn("SQL & Git", text)
        self.assertNotIn("steal", text)
        self.assertEqual(jobsources.day(1786469891368), "2026-08-11")
        self.assertEqual(jobsources.day("2026-12-29T16:15:03+00:00"), "2026-12-29")
        self.assertEqual(jobsources.day("soon"), "")
        self.assertIsNone(jobsources.job("x", "1", "Title", "Co", "javascript:alert(1)"))


class Readers(unittest.TestCase):
    """Each reader turns its source's JSON into the same posting shape, and survives junk."""

    def read(self, payload, fn, *args):
        with mock.patch.object(jobsources, "get_json", return_value=payload):
            return [j for j in fn(*args) if j]

    def test_greenhouse(self):
        rows = self.read({"jobs": [{"id": 7, "title": "Junior Dev", "company_name": "Acme", "absolute_url": "https://job-boards.greenhouse.io/acme/jobs/7",
                                    "location": {"name": "Tel Aviv"}, "first_published": "2026-05-01T10:00:00-04:00",
                                    "content": "&lt;p&gt;Use &lt;b&gt;React&lt;/b&gt;&lt;/p&gt;"}, {"id": 8}, "junk", None]}, jobsources._greenhouse, "acme", "Acme")
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["uid"], rows[0]["location"], rows[0]["posted"], rows[0]["description"]),
                         ("greenhouse:acme:7", "Tel Aviv", "2026-05-01", "Use React"))

    def test_lever(self):
        rows = self.read([{"id": "ab-1", "text": "Backend Developer", "hostedUrl": "https://jobs.lever.co/acme/ab-1", "applyUrl": "https://jobs.lever.co/acme/ab-1/apply",
                           "categories": {"location": "Haifa", "commitment": "Full-time"}, "workplaceType": "remote", "createdAt": 1786469891368,
                           "descriptionPlain": "Build APIs", "lists": [{"text": "Requirements", "content": "<li>Python</li>"}]}], jobsources._lever, "acme", "Acme")
        self.assertEqual(rows[0]["remote"], True)
        self.assertIn("Requirements:\n- Python", rows[0]["description"])
        self.assertEqual(rows[0]["apply_url"], "https://jobs.lever.co/acme/ab-1/apply")

    def test_ashby_skips_unlisted(self):
        rows = self.read({"jobs": [{"id": "1", "title": "A", "jobUrl": "https://jobs.ashbyhq.com/acme/1", "isListed": False},
                                   {"id": "2", "title": "B", "jobUrl": "https://jobs.ashbyhq.com/acme/2", "descriptionPlain": "x", "publishedAt": "2026-05-02"}]},
                         jobsources._ashby, "acme", "Acme")
        self.assertEqual([r["title"] for r in rows], ["B"])

    def test_remoteok_skips_the_notice(self):
        rows = self.read([{"legal": "notice"}, {"id": "9", "position": "Dev", "company": "Co", "url": "https://remoteok.com/remote-jobs/9",
                                                "location": "Worldwide", "date": "2026-05-03T00:00:00+00:00", "description": "<p>Hi</p>"}],
                         jobsources._remoteok, {})
        self.assertEqual((len(rows), rows[0]["remote"], rows[0]["regions"]), (1, True, ["Worldwide"]))

    def test_wrong_shapes_do_not_crash(self):
        for payload in (None, [], {}, "text", {"jobs": "no"}, [1, 2], {"jobs": [{"title": 5}]}):
            for fn, args in ((jobsources._greenhouse, ("a", "A")), (jobsources._lever, ("a", "A")), (jobsources._ashby, ("a", "A")),
                             (jobsources._workable, ("a", "A")), (jobsources._recruitee, ("a", "A")), (jobsources._teamtailor, ("a", "A")),
                             (jobsources._smartrecruiters, ("a", "A")), (jobsources._remoteok, ({},)), (jobsources._arbeitnow, ({},)),
                             (jobsources._workingnomads, ({},)), (jobsources._remotive, ({},)), (jobsources._himalayas, ({"search_terms_en": ["x"]},)),
                             (jobsources._jobicy, ({"search_terms_en": ["x"]},))):
                self.assertEqual(self.read(payload, fn, *args), [], (fn.__name__, payload))


class Transport(unittest.TestCase):
    """The real fetch code against a server on this computer: redirects, size and errors."""

    @classmethod
    def setUpClass(cls):
        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                if self.path == "/redirect":
                    self.send_response(302)
                    self.send_header("Location", "http://127.0.0.1:1/elsewhere")
                    self.end_headers()
                elif self.path == "/gzip":
                    self.send_response(200)
                    self.send_header("Content-Encoding", "gzip")
                    self.end_headers()
                    self.wfile.write(b"\x1f\x8b")
                elif self.path == "/big":
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(b"x" * 5000)
                elif self.path == "/429":
                    self.send_response(429)
                    self.end_headers()
                else:
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(b'{"ok": true}')
        cls.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def get(self, path):
        with mock.patch.object(jobsources, "_SCHEMES", ("http",)), mock.patch.object(jobsources, "PAUSE", 0):
            return jobsources.get_json(self.base + path, "127.0.0.1")

    def test_plain_answer(self):
        self.assertEqual(self.get("/ok"), {"ok": True})

    def test_redirect_is_refused(self):
        with self.assertRaisesRegex(jobsources.SourceError, "redirect"):
            self.get("/redirect")

    def test_compressed_answer_is_refused(self):
        with self.assertRaisesRegex(jobsources.SourceError, "compressed"):
            self.get("/gzip")

    def test_too_large(self):
        with mock.patch.object(jobsources, "MAX_BYTES", 1000), self.assertRaisesRegex(jobsources.SourceError, "too large"):
            self.get("/big")

    def test_slow_down_and_not_json(self):
        with self.assertRaisesRegex(jobsources.SourceError, "429"):
            self.get("/429")
        with self.assertRaisesRegex(jobsources.SourceError, "JSON"):
            self.get("/big")


class Inbox(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.patches = [mock.patch.object(jobs, "STORE", self.dir / "jobs.json"), mock.patch.object(jobs, "CSV_PATH", self.dir / "applications.csv"),
                        mock.patch.object(jobs, "resume_data", return_value=({"default": SKILLS}, {}, ""))]
        for p in self.patches:
            p.start()
        self.cfg = cfg(watchlist=[{"ats": "greenhouse", "token": "acme", "name": "Acme"}], feeds={k: False for k in jobs.DEFAULT_FEEDS})
        self.board = [job(uid="greenhouse:acme:1"), job(uid="greenhouse:acme:2", title="Senior Backend Developer"),
                      job(uid="greenhouse:acme:3", title="Account Executive")]

    def tearDown(self):
        for p in self.patches:
            p.stop()
        shutil.rmtree(self.dir, ignore_errors=True)

    def search(self, **kw):
        with mock.patch.object(jobsources, "board_jobs", side_effect=lambda *a: [dict(j) for j in self.board]):
            return jobs.search(self.cfg, **kw)

    def test_search_keeps_what_fits_and_says_why_not(self):
        res = self.search()
        self.assertEqual((res["new"], res["sources"][0]["count"], res["sources"][0]["kept"]), (1, 3, 2))
        got = {j["uid"]: j for j in jobs.listing()["jobs"]}
        self.assertEqual(set(got), {"greenhouse:acme:1", "greenhouse:acme:2"})  # the sales job is not stored at all
        self.assertIn("Senior", got["greenhouse:acme:2"]["filtered"])
        self.assertEqual(jobs.get("greenhouse:acme:2")["description"], "")  # left-out postings keep no text
        self.assertTrue(jobs.get("greenhouse:acme:1")["description"])

    def test_hide_survives_the_next_search_and_sources_rest(self):
        self.search()
        jobs.set_state("greenhouse:acme:1", "hidden")
        again = self.search()
        self.assertTrue(again["sources"][0].get("skipped"))  # read a moment ago: not asked again
        res = self.search(force=True)
        self.assertEqual(res["new"], 0)
        self.assertEqual(jobs.get("greenhouse:acme:1")["state"], "hidden")

    def test_posting_gone_from_the_board_is_marked_closed(self):
        self.search()
        self.board = self.board[1:]
        self.search(force=True)
        self.assertTrue(jobs.get("greenhouse:acme:1")["closed"])

    def test_a_failing_source_does_not_stop_the_run(self):
        with mock.patch.object(jobsources, "board_jobs", side_effect=jobsources.SourceError("not found (404)")):
            res = jobs.search(self.cfg)
        self.assertEqual((res["sources"][0]["ok"], res["new"]), (False, 0))
        self.assertIn("404", res["sources"][0]["error"])

    def test_already_in_the_log(self):
        (self.dir / "applications.csv").write_text(
            "id,date_found,date_sent,status,company,role,source,job_url,apply_method,match_score,folder,notes\n"
            f"4,{dt.date.today()},{dt.date.today()},sent,Acme,Junior Full-Stack Engineer,x,https://other.example/1,manual,8,,\n", encoding="utf-8")
        res = self.search()
        self.assertEqual(res["new"], 0)
        self.assertEqual(jobs.get("greenhouse:acme:1")["in_log"], {"id": "4", "status": "sent"})

    def test_remote_for_another_region_is_left_out(self):
        st = jobs.settings(self.cfg)
        self.assertIn("USA", jobs.region_reason(job(remote=True, regions=["USA"]), self.cfg, st))
        self.assertEqual(jobs.region_reason(job(remote=True, regions=["Worldwide"]), self.cfg, st), "")
        self.assertEqual(jobs.region_reason(job(remote=True, regions=["Israel", "USA"]), self.cfg, st), "")
        self.assertIn("US", jobs.region_reason(job(remote=True, location="Remote (US)"), self.cfg, st))
        self.assertEqual(jobs.region_reason(job(remote=True, location="Remote"), self.cfg, st), "")

    def test_a_damaged_store_is_reported_not_replaced(self):
        jobs.STORE.write_text("{not json", encoding="utf-8")
        with self.assertRaises(jobs.StoreError):
            self.search()
        self.assertEqual(jobs.STORE.read_text(encoding="utf-8"), "{not json")

    def test_add_by_hand_and_states(self):
        e = jobs.add_manual(self.cfg, "Beta", "Junior Backend Developer", "", "Requirements:\n- Python\n- 1 year of experience")
        self.assertEqual((e["state"], e["source"], e["url"]), ("saved", "manual", ""))
        with self.assertRaises(jobs.StoreError):
            jobs.set_state(e["uid"], "sent")
        jobs.mark_prepared(e["uid"], "12")
        with self.assertRaises(jobs.StoreError):
            jobs.set_state(e["uid"], "hidden")  # prepared ones are changed on the Applications page

    def test_settings(self):
        self.assertEqual(jobs.validate_settings({}), [])
        self.assertEqual(jobs.validate_settings(json.loads((ROOT / "config.example.json").read_text(encoding="utf-8"))), [])
        self.assertEqual(jobs.settings({})["feeds"], jobs.DEFAULT_FEEDS)
        self.assertEqual(jobs.settings({"inbox": {"keep_days": 9}})["inbox"]["min_score"], 50)
        for bad in ({"watchlist": "Acme"}, {"watchlist": [{"ats": "greenhouse", "token": "../x"}]}, {"watchlist": [{"ats": "nope", "token": "a"}]},
                    {"feeds": {"remoteok": "false"}}, {"feeds": {"unknown": True}}, {"inbox": {"keep_days": 0}}, {"inbox": {"remote_regions": [5]}}):
            self.assertTrue(jobs.validate_settings(bad), bad)
        self.assertEqual(jobs.settings({"watchlist": [{"ats": "lever", "token": "a", "enabled": False}, {"ats": "lever", "token": "b"}]})["watchlist"],
                         [{"ats": "lever", "token": "b", "name": "b"}])


class PanelRoutes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = Path(tempfile.mkdtemp())
        cls.patches = [mock.patch.object(jobs, "STORE", cls.dir / "jobs.json"), mock.patch.object(server, "META_PATH", cls.dir / "meta.json")]
        for p in cls.patches:
            p.start()
        cls.srv = server.PanelServer(("127.0.0.1", 0), server.Handler)
        cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        for p in cls.patches:
            p.stop()
        shutil.rmtree(cls.dir, ignore_errors=True)

    def req(self, method, path, body=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        h = {"Host": f"127.0.0.1:{self.port}", **({"Content-Type": "application/json"} if body is not None else {}), **(headers or {})}
        c.request(method, path, body=None if body is None else json.dumps(body), headers=h)
        r = c.getresponse()
        data = r.read()
        c.close()
        try:
            return r.status, json.loads(data)
        except ValueError:
            return r.status, data

    def test_inbox_page_data(self):
        code, d = self.req("GET", "/api/jobs")
        self.assertEqual(code, 200)
        self.assertEqual(d["jobs"], [])
        self.assertIn("greenhouse", [b["id"] for b in d["catalog"]["boards"]])
        status, small = self.req("GET", "/api/jobs/catalog")
        self.assertEqual(status, 200)
        self.assertEqual(set(small["catalog"]), {"boards", "feeds", "starters"})
        self.assertEqual(self.req("GET", "/api/ping")[1]["app"], "job-hunt-agent")

    def test_new_routes_keep_the_guards(self):
        self.assertEqual(self.req("GET", "/api/jobs", headers={"Host": "evil.example"})[0], 403)
        self.assertEqual(self.req("GET", "/api/jobs", headers={"Sec-Fetch-Site": "cross-site"})[0], 403)
        for path in ("/api/jobs/search", "/api/jobs/prepare", "/api/shutdown", "/api/applications/meta"):
            self.assertEqual(self.req("POST", path, {}, {"Origin": "http://evil.example"})[0], 403, path)
            self.assertEqual(self.req("POST", path, {}, {"Content-Type": "text/plain"})[0], 403, path)

    def test_bad_input_is_refused(self):
        self.assertEqual(self.req("POST", "/api/jobs/state", {"uid": "../../x", "state": "hidden"})[0], 400)
        self.assertEqual(self.req("POST", "/api/jobs/state", {"uid": "greenhouse:acme:404", "state": "hidden"})[0], 400)
        self.assertEqual(self.req("POST", "/api/jobs/prepare", {"uid": 5})[0], 400)
        self.assertEqual(self.req("GET", "/api/jobs/item?uid=nope")[0], 400)
        self.assertEqual(self.req("POST", "/api/jobs/add", {"url": "file:///etc/passwd"})[0], 400)
        self.assertEqual(self.req("POST", "/api/watch/check", {"url": "https://www.linkedin.com/jobs/view/1"})[0], 400)
        self.assertEqual(self.req("GET", "/api/applications/pdf?id=../1")[0], 400)
        self.assertEqual(self.req("GET", "/api/applications/files?id=999999")[0], 400)
        self.assertEqual(self.req("POST", "/api/applications/meta", {"id": "999999", "notes": "x"})[0], 400)

    def test_a_link_that_cannot_be_read_asks_for_the_text(self):
        code, d = self.req("POST", "/api/jobs/add", {"url": "https://www.linkedin.com/jobs/view/123"})
        self.assertEqual((code, d.get("need_text")), (200, True))

    def test_config_with_finder_settings(self):
        c = json.loads((ROOT / "config.example.json").read_text(encoding="utf-8"))
        self.assertEqual(server.validate_config(c), [])
        c["watchlist"] = [{"ats": "greenhouse", "token": "acme", "name": "Acme"}]
        self.assertEqual(server.validate_config(c), [])
        c["watchlist"] = "Acme"
        self.assertEqual(len(server.validate_config(c)), 1)


if __name__ == "__main__":
    unittest.main()
