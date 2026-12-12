"""Tests for tools/tracker.py (the application log). They never touch a real applications.csv:
every test runs the tool with JOB_AGENT_ROOT pointing at a temporary folder with its own config.json.

Run:  python -m unittest discover -s tests -v
"""
import csv
import datetime as dt
import importlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
TRACKER = PROJECT / "tools" / "tracker.py"
FIELDS = ["id", "date_found", "date_sent", "status", "company", "role", "source", "job_url",
          "apply_method", "match_score", "folder", "notes", "company_key", "role_key"]
TODAY = dt.date.today()

if os.name == "nt":
    LOCK_CODE = "import msvcrt,sys; f=open(sys.argv[1],'a+b'); f.seek(0); msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)"
else:
    LOCK_CODE = "import fcntl,sys; f=open(sys.argv[1],'a+b'); fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)"


def ago(days):
    return (TODAY - dt.timedelta(days=days)).isoformat()


def row(i, status, company, role, found, sent="", url="", notes="", folder=""):
    return {"id": str(i), "date_found": found, "date_sent": sent, "status": status,
            "company": company, "role": role, "source": "test", "job_url": url,
            "apply_method": "manual", "match_score": "7", "folder": folder, "notes": notes,
            "company_key": "", "role_key": ""}


class TrackerTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="tracker-test-"))
        (self.root / "config.json").write_text(json.dumps(
            {"dedup_days": 60, "pending_days": 14, "ghost_jobs": {"block": "role", "repost_times": 2}}), encoding="utf-8")

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    # helpers
    def write(self, rows):
        sys.path.insert(0, str(PROJECT / "tools"))
        os.environ["JOB_AGENT_ROOT"] = str(self.root)
        try:
            import tracker as tr
            tr = importlib.reload(tr)
            for r in rows:  # company_key / role_key from the tool's own functions
                r["company_key"], r["role_key"] = tr.company_key(r["company"]), tr.role_key(r["role"])
        finally:
            os.environ.pop("JOB_AGENT_ROOT", None)
            sys.path.pop(0)
            importlib.reload(tr)
        with (self.root / "applications.csv").open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=FIELDS)
            w.writeheader()
            w.writerows(rows)

    def read(self):
        with (self.root / "applications.csv").open(encoding="utf-8-sig", newline="") as f:
            return {r["id"]: r for r in csv.DictReader(f)}

    def run_tool(self, *args):
        env = dict(os.environ, JOB_AGENT_ROOT=str(self.root), PYTHONIOENCODING="utf-8")
        p = subprocess.run([sys.executable, str(TRACKER), *args], capture_output=True, text=True,
                           encoding="utf-8", env=env)
        return p.returncode, (p.stdout + p.stderr).strip()

    def check(self, company, role, url=""):
        return self.run_tool("check", "--company", company, "--role", role, "--url", url)[0]

    # ---- duplicate check ----
    def test_check_blocks_recent_sent_by_company_role_and_url(self):
        self.write([row(1, "sent", "Acme", "Backend Engineer", ago(5), ago(5),
                        url="https://www.linkedin.com/jobs/view/111/")])
        self.assertEqual(self.check("Acme Ltd", "backend engineer"), 3)
        self.assertEqual(self.check("Other", "X", "https://il.linkedin.com/jobs/view/junior-dev-at-acme-111?trk=a"), 3)
        self.assertEqual(self.check("Beta", "Backend Engineer"), 0)

    def test_sent_expires_after_dedup_days(self):
        self.write([row(1, "sent", "Acme", "Junior Dev", ago(70), ago(61))])
        self.assertEqual(self.check("Acme", "Junior Dev"), 0)

    def test_open_rows(self):
        self.write([row(1, "failed", "Acme", "Junior Dev", ago(40)), row(2, "manual", "Beta", "Junior Dev", ago(90)),
                    row(3, "waiting", "Gamma", "Junior Dev", ago(400)), row(4, "prepared", "Delta", "Junior Dev", ago(5)),
                    row(5, "prepared", "Eps", "Junior Dev", ago(20)), row(6, "skipped", "Zeta", "Junior Dev", ago(61))])
        for c in ("Acme", "Beta", "Gamma", "Delta"):  # failed/manual/waiting: no expiry; prepared: pending_days
            self.assertEqual(self.check(c, "Junior Dev"), 3, c)
        for c in ("Eps", "Zeta"):
            self.assertEqual(self.check(c, "Junior Dev"), 0, c)

    def test_sent_same_url_blocks_forever_company_role_for_dedup_days(self):
        self.write([row(1, "interview", "Acme", "Junior Dev", ago(200), ago(200), url="https://acme.com/jobs/1")])
        self.assertEqual(self.check("X", "Y", "https://acme.com/jobs/1?utm_source=li"), 3)
        self.assertEqual(self.check("Acme", "Junior Dev"), 0)

    def test_unreadable_dates_fail_closed(self):  # e.g. after a spreadsheet re-saved the CSV as DD/MM/YYYY
        self.write([row(1, "sent", "Acme", "Junior Dev", "12/11/2026", "12/11/2026"),
                    row(2, "skipped", "Beta", "Junior Dev", "bad")])
        self.assertEqual(self.check("Acme", "Junior Dev"), 3)
        self.assertEqual(self.check("Beta", "Junior Dev"), 3)

    def test_url_normalisation(self):
        self.write([row(1, "sent", "A", "R", ago(1), ago(1), url="https://www.linkedin.com/jobs/view/555/")])
        for u in ("https://www.linkedin.com/jobs/view/555/apply/?openSDUIApplyFlow=true",
                  "https://www.linkedin.com/jobs/search/?currentJobId=555&keywords=dev",
                  "https://il.linkedin.com/jobs/view/junior-dev-at-a-555?trk=x"):
            self.assertEqual(self.check("B", "S", u), 3, u)
        self.write([row(1, "sent", "A", "R", ago(1), ago(1), url="https://jobs.example.com/apply?JobID=1")])
        self.assertEqual(self.check("B", "S", "https://jobs.example.com/apply?JobID=2"), 0)

    def test_linkedin_rule_only_for_linkedin_hosts(self):
        self.write([row(1, "sent", "A", "R", ago(1), ago(1), url="https://example.com/jobs/view/123")])
        self.assertEqual(self.check("B", "S", "https://www.linkedin.com/jobs/view/123/"), 0)

    def test_row_that_was_sent_once_still_blocks(self):
        self.write([row(1, "failed", "Acme", "Junior Full Stack Developer", ago(20), ago(20))])
        self.assertEqual(self.check("Acme", "Junior Full Stack Developer"), 3)

    def test_hebrew_company_and_role(self):
        self.write([row(1, "sent", "חברה בע\"מ", "מתכנת/אנליסט", ago(2), ago(2))])
        self.assertEqual(self.check("חברה", "מתכנת אנליסט"), 3)
        self.assertEqual(self.check("חברה בע״מ", "מתכנת אנליסט"), 3)  # gershayim

    def test_ghost_blocks_check_and_add(self):
        self.write([row(1, "ghost", "Acme", "Junior Dev", ago(500))])
        code, out = self.run_tool("check", "--company", "Acme", "--role", "Junior Dev")
        self.assertEqual(code, 3)
        self.assertIn("GHOST", out)
        self.assertEqual(self.run_tool("add", "--company", "Acme", "--role", "Junior Dev")[0], 3)

    def test_url_edge_cases(self):
        self.write([row(1, "sent", "A", "R", ago(1), ago(1), url="https://careers.acme.com/#/jobs/101")])
        self.assertEqual(self.check("B", "S", "https://careers.acme.com/#/jobs/202"), 0)  # hash routes differ
        self.assertEqual(self.check("B", "S", "https://careers.acme.com/#/jobs/101"), 3)
        self.assertEqual(self.check("B", "S", "https://[bad/job"), 0)  # malformed URL: no crash
        self.write([row(1, "sent", "A", "R", ago(1), ago(1), url="https://www.linkedin.com/jobs/view/77/")])
        self.assertEqual(self.check("B", "S", "https://www.linkedin.com:443/jobs/view/77"), 3)

    def test_values_starting_with_dash_and_compact_dates(self):
        self.write([row(1, "sent", "A", "R", "20260115", "20260115")])  # not YYYY-MM-DD: unreadable, blocks
        self.assertEqual(self.check("A", "R"), 3)
        code, out = self.run_tool("add", "--company=- Stealth", "--role=Dev", "--notes=- pending")
        self.assertEqual(code, 0, out)
        r = self.read()["2"]
        self.assertEqual((r["company"], r["notes"]), ("'- Stealth", "'- pending"))

    def test_show_reports_company_wide_ghost(self):
        cfg = json.loads((self.root / "config.json").read_text(encoding="utf-8"))
        cfg["ghost_jobs"]["block"] = "company"
        (self.root / "config.json").write_text(json.dumps(cfg), encoding="utf-8")
        self.write([row(1, "ghost", "Acme", "Data Analyst", ago(3)), row(2, "prepared", "Acme", "Junior Dev", ago(1))])
        data = json.loads(self.run_tool("show", "--id", "2")[1])
        self.assertEqual([(o["id"], o["status"]) for o in data["other_rows_for_this_job"]], [("1", "ghost")])

    def test_non_utf8_csv_refused(self):
        raw = (",".join(FIELDS) + "\n1,2026-01-01,,prepared,\xe9,R,s,u,m,7,,n,a,r\n").encode("cp1252")
        (self.root / "applications.csv").write_bytes(raw)
        code, out = self.run_tool("update", "--id", "1", "--notes", "x")
        self.assertNotEqual(code, 0)
        self.assertIn("not UTF-8", out)
        self.assertEqual((self.root / "applications.csv").read_bytes(), raw)

    # ---- add ----
    def test_add_and_duplicate_refused(self):
        self.write([])
        code, out = self.run_tool("add", "--company", "Acme", "--role", "Junior Dev", "--url", "https://a.com/1")
        self.assertEqual((code, out), (0, "1"))
        self.assertEqual(self.run_tool("add", "--company", "Acme", "--role", "Junior Dev")[0], 3)
        r = self.read()["1"]
        self.assertEqual((r["status"], r["date_sent"]), ("prepared", ""))

    def test_add_sent_found_on_site_keeps_real_date(self):
        self.write([])
        self.assertEqual(self.run_tool("add", "--company", "Acme", "--role", "Dev", "--status", "sent", "--date-sent", ago(9))[0], 0)
        self.assertEqual(self.read()["1"]["date_sent"], ago(9))
        self.assertNotEqual(self.run_tool("add", "--company", "X", "--role", "Y", "--date-sent", ago(1))[0], 0)
        future = (TODAY + dt.timedelta(days=1)).isoformat()
        self.assertNotEqual(self.run_tool("add", "--company", "X", "--role", "Y", "--status", "sent", "--date-sent", future)[0], 0)
        self.assertNotEqual(self.run_tool("add", "--company", "X", "--role", "Y", "--status", "sent", "--date-sent", "12/03/2026")[0], 0)

    # ---- update ----
    def test_resending_sent_keeps_the_first_date(self):
        self.write([row(1, "sent", "Acme", "Full Stack", ago(20), ago(20))])
        self.assertEqual(self.run_tool("update", "--id", "1", "--status", "sent", "--notes", "late")[0], 0)
        r = self.read()["1"]
        self.assertEqual(r["date_sent"], ago(20))
        self.assertTrue(r["notes"].endswith("late"))

    def test_notes_only_update(self):
        self.write([row(1, "sent", "Acme", "Full Stack", ago(20), ago(20), notes="a")])
        self.assertEqual(self.run_tool("update", "--id", "1", "--notes", "b")[0], 0)
        r = self.read()["1"]
        self.assertEqual((r["status"], r["date_sent"], r["notes"]), ("sent", ago(20), "a | b"))
        self.assertNotEqual(self.run_tool("update", "--id", "1")[0], 0)  # nothing to change

    def test_sent_is_terminal_without_force(self):
        self.write([row(1, "sent", "Acme", "Dev", ago(12), ago(12))])
        code, out = self.run_tool("update", "--id", "1", "--status", "failed", "--notes", "closed")
        self.assertEqual(code, 4, out)
        self.assertEqual(self.read()["1"]["status"], "sent")
        self.assertEqual(self.run_tool("update", "--id", "1", "--status", "interview")[0], 0)  # sent -> interview is fine
        self.assertEqual(self.read()["1"]["date_sent"], ago(12))
        self.assertEqual(self.run_tool("update", "--id", "1", "--status", "skipped", "--force")[0], 0)
        r = self.read()["1"]
        self.assertEqual((r["status"], r["date_sent"]), ("skipped", ""))

    def test_mark_sent_today_and_with_real_date(self):
        self.write([row(1, "prepared", "A", "R", ago(2)), row(2, "manual", "B", "S", ago(5))])
        self.run_tool("update", "--id", "1", "--status", "sent")
        self.assertEqual(self.read()["1"]["date_sent"], TODAY.isoformat())
        self.run_tool("update", "--id", "2", "--status", "sent", "--date-sent", ago(4))
        self.assertEqual(self.read()["2"]["date_sent"], ago(4))
        self.run_tool("update", "--id", "2", "--date-sent", ago(3))  # correcting the date explicitly
        self.assertEqual(self.read()["2"]["date_sent"], ago(3))
        self.assertNotEqual(self.run_tool("update", "--id", "1", "--status", "waiting", "--date-sent", ago(1), "--force")[0], 0)

    def test_restoring_an_overwritten_sent_row_keeps_its_date(self):
        self.write([row(1, "failed", "Acme", "Dev", ago(12), ago(12))])
        self.assertEqual(self.run_tool("update", "--id", "1", "--status", "sent", "--notes", "repaired")[0], 0)
        self.assertEqual(self.read()["1"]["date_sent"], ago(12))

    def test_expect_is_a_claim(self):
        self.write([row(1, "prepared", "A", "R", ago(1))])
        args = ("update", "--id", "1", "--status", "manual", "--expect", "prepared", "--notes", "submitting")
        self.assertEqual(self.run_tool(*args)[0], 0)
        code, out = self.run_tool(*args)
        self.assertEqual(code, 4, out)  # a second run cannot claim it
        self.assertIn("submit was started", self.run_tool("doctor")[1])

    def test_notes_on_legacy_sent_row_do_not_invent_a_date(self):
        self.write([row(1, "sent", "A", "R", ago(30), "")])
        self.run_tool("update", "--id", "1", "--notes", "x")
        self.assertEqual(self.read()["1"]["date_sent"], "")

    def test_excel_formula_text_is_neutralised(self):
        self.write([])
        self.run_tool("add", "--company", "=HYPERLINK(1)", "--role", "R", "--notes", "+cmd")
        r = self.read()["1"]
        self.assertEqual((r["company"], r["notes"]), ("'=HYPERLINK(1)", "'+cmd"))

    def test_damaged_csv_is_refused_and_left_alone(self):
        good = self.root / "applications.csv"
        header = ",".join(FIELDS)
        for body in ('1,2026-12-01,,sent,"A,R\n2,2026-12-01,2026-12-01,sent,B,S,x,u,m,7,f,n,b,s\n',  # unterminated quote
                     "1,2026-12-01,,prepared,A\n",  # short row
                     "x,2026-12-01,,prepared,A,R,s,u,m,7,f,n,a,r\n"):  # bad id
            raw = ("﻿" + header + "\n" + body).encode("utf-8")
            good.write_bytes(raw)
            code, out = self.run_tool("update", "--id", "1", "--notes", "x")
            self.assertNotEqual(code, 0, out)
            self.assertEqual(good.read_bytes(), raw)
        good.write_bytes(b"")
        self.assertNotEqual(self.run_tool("add", "--company", "A", "--role", "R")[0], 0)
        self.assertEqual(good.read_bytes(), b"")

    def test_unexpected_columns_refused(self):
        (self.root / "applications.csv").write_text("id,foo\n1,2\n", encoding="utf-8")
        code, out = self.run_tool("update", "--id", "1", "--notes", "x")
        self.assertNotEqual(code, 0)
        self.assertIn("Unexpected columns", out)

    def test_unknown_id(self):
        self.write([row(1, "sent", "A", "R", ago(1), ago(1))])
        code, out = self.run_tool("update", "--id", "99", "--notes", "x")
        self.assertNotEqual(code, 0)
        self.assertIn("not found", out)

    # ---- show / doctor ----
    def test_show(self):
        (self.root / "applications" / "f").mkdir(parents=True)
        (self.root / "applications" / "f" / "job.md").write_text("x", encoding="utf-8")
        self.write([row(7, "waiting", "A", "R", ago(100), folder="applications/f"),
                    row(8, "sent", "A", "R", ago(1), ago(1))])
        code, out = self.run_tool("show", "--id", "7")
        self.assertEqual(code, 0, out)
        data = json.loads(out)
        self.assertTrue(data["blocking_now"])
        self.assertTrue(data["job_md"].endswith("job.md"))
        self.assertEqual([o["id"] for o in data["other_rows_for_this_job"]], ["8"])

    def test_doctor(self):
        self.write([row(1, "sent", "A", "R", ago(1), ""), row(2, "failed", "B", "S", ago(1), ago(1)),
                    row(3, "weird", "C", "T", ago(1)), row(4, "prepared", "D", "U", ago(1), folder="applications/nope")])
        code, out = self.run_tool("doctor")
        self.assertEqual(code, 1)
        for needle in ("id 1: sent but no valid date_sent", "id 2: status failed but has date_sent",
                       "id 3: unknown status", "id 4: folder missing"):
            self.assertIn(needle, out)
        self.write([row(1, "sent", "A", "R", ago(1), ago(1))])
        self.assertEqual(self.run_tool("doctor")[0], 0)

    # ---- file safety ----
    def test_round_trip_keeps_hebrew_quotes_and_multiline_notes(self):
        tricky = 'line1\nline2, "quoted" | עברית, =SUM(A1)'
        self.write([row(1, "manual", "חברה", 'Role, "x"', ago(1), notes=tricky)])
        before = self.read()
        self.run_tool("update", "--id", "1", "--status", "waiting")
        after = self.read()
        self.assertEqual(after["1"]["notes"], tricky)
        self.assertEqual({k: v for k, v in before["1"].items() if k != "status"},
                         {k: v for k, v in after["1"].items() if k != "status"})
        self.assertTrue((self.root / "applications.csv").read_bytes().startswith(b"\xef\xbb\xbf"))  # BOM for Excel

    def test_parallel_writers_lose_nothing(self):
        self.write([row(i, "prepared", f"C{i}", "R", ago(1)) for i in range(1, 6)])

        def job(n):
            if n % 2:
                return self.run_tool("add", "--company", f"New{n}", "--role", f"Role{n}")
            return self.run_tool("update", "--id", str(n % 5 + 1), "--notes", f"n{n}")

        with ThreadPoolExecutor(max_workers=8) as ex:
            results = list(ex.map(job, range(16)))
        self.assertTrue(all(code == 0 for code, _ in results), results)
        rows = self.read()
        self.assertEqual(len(rows), 5 + 8)
        notes = " ".join(r["notes"] for r in rows.values())
        for n in range(0, 16, 2):
            self.assertIn(f"n{n}", notes)
        self.assertEqual(list(self.root.glob("*.tmp")), [])

    def test_lock_from_a_dead_process_does_not_block(self):
        self.write([row(1, "prepared", "A", "R", ago(1))])
        # a process takes the lock and dies holding it: the OS releases the lock
        subprocess.run([sys.executable, "-c", LOCK_CODE + "; import os; os._exit(0)",
                        str(self.root / "applications.csv.lock")], check=True)
        self.assertEqual(self.run_tool("update", "--id", "1", "--notes", "x")[0], 0)

    def test_held_lock_makes_writers_wait(self):
        self.write([row(1, "prepared", "A", "R", ago(1))])
        holder = subprocess.Popen([sys.executable, "-c", LOCK_CODE + "; print('locked', flush=True); import time; time.sleep(2)",
                                   str(self.root / "applications.csv.lock")], stdout=subprocess.PIPE, text=True)
        self.assertEqual(holder.stdout.readline().strip(), "locked")
        t0 = time.monotonic()
        self.assertEqual(self.run_tool("update", "--id", "1", "--notes", "x")[0], 0)
        self.assertGreater(time.monotonic() - t0, 1.0)
        holder.wait()
        holder.stdout.close()


if __name__ == "__main__":
    unittest.main()
