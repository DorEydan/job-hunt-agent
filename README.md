# Job-Hunt Agent

[![tests](https://github.com/DorEydan/job-hunt-agent/actions/workflows/tests.yml/badge.svg)](https://github.com/DorEydan/job-hunt-agent/actions/workflows/tests.yml)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

An AI agent that runs a job search end to end, with **any AI** (Claude, GPT, Gemini, a local model…) or **none**: it searches the job boards of your
country on your schedule, filters and scores postings, tailors the resume for each job, and sends applications
**only after you approve them**. A local control panel handles setup and tracking, and a first-run wizard sets
everything up from your resume.

![Control panel – home](docs/screenshot-home.png)

## Quick start

1. **Get it:** `git clone https://github.com/DorEydan/job-hunt-agent.git` (or Code → Download ZIP).
2. **Open the control panel**, either way:
   - **Windows:** double-click `start.bat`. The first time it creates a Python environment and installs two packages.
     The panel opens in a window of its own (Edge or Chrome app mode, in your normal browser profile, so links to job
     sites open signed in). Closing it stops the panel; `start.bat --console` keeps the old console + browser tab.
   - **Docker (any OS):** `docker compose up -d`, then open <http://localhost:8765>. See [Docker](#docker).
3. **Follow the setup wizard** that opens on the first run (about 5 minutes):

   | Step | What happens |
   |------|--------------|
   | Resume | Upload your `.docx`. The wizard **reads it and fills in** your name, contact details, LinkedIn/GitHub/portfolio, country and city, field, level and years of relevant experience, degree, job titles and the skills it may reorder. You confirm each one in the next steps |
   | About you | Check the details; pick the country you're looking in |
   | Your work | Field (software, DevOps, data, QA, IT, security, design, product, marketing, sales…) and level (student to senior) → suggested job titles and search terms |
   | Location | How far you'll travel (your city only, 15/30/50/100 km or anywhere), remote / hybrid / relocation |
   | Sites | **The job boards of your country**, e.g. Pracuj.pl and Just Join IT for Poland, StepStone for Germany, Naukri for India, Drushim and AllJobs for Israel (12 countries), plus LinkedIn, Indeed (your country's domain), Glassdoor and remote boards |
   | Cover letter | Optional: upload a `.docx`/`.pdf`/`.txt` cover letter; it's attached where a form asks for one |
   | Applying | Allowed ways to apply and the common form answers (notice period, salary, work permit) |
   | Schedule | Every day, workdays, 3×/2×/once a week, and the time; the look-back window follows automatically |

   No resume yet, or want a new design? The wizard links to the **resume builder**.
4. **Schedule it:** the *Schedule* tab gives you the exact prompt to paste into Claude Code.

| You need | For |
|----------|-----|
| Python 3.11+ (Windows) **or** Docker | The tools and the control panel |
| Microsoft Word (Windows) **or** LibreOffice (included in the Docker image) | Exporting the tailored resume to PDF |
| Optional: an AI ([AI tab](#ai-any-provider-or-none)) | Smarter matching, wording, interview prep and suggestions in the panel |
| Optional: an agent tool that reads [AGENTS.md](AGENTS.md) (Claude Code, OpenAI Codex, Gemini CLI, Cursor…) | Fully automatic search and applying |
| Optional: a browser tool for that agent (e.g. Claude in Chrome) | Sites that need your sign-in: LinkedIn, job boards, Gmail |

## Find jobs

The **Find jobs** page looks for postings itself, with no agent and no AI:

- **Sources.** Public job-board APIs that need no sign-in: the boards of companies you choose to watch (Greenhouse,
  Lever, Ashby, Workable, SmartRecruiters, Recruitee, Teamtailor: paste a careers-page address on *Companies and
  feeds*) and public feeds (Himalayas, Jobicy, Remote OK, Working Nomads, Arbeitnow, Remotive). Sites that need a
  sign-in or forbid automated reading (LinkedIn, Indeed, Glassdoor…) are never fetched; they stay links for you and
  for the agent. Each posting links back to where it came from.
- **A score you can read.** Every posting gets 0–100 from five parts: skills 40, title 20, level 20, location 10,
  freshness 10, each with its reason. It compares against every resume version and picks the best one. Skills from
  the "nice to have" part weigh less, a company's "about us" stack is ignored, "AWS, GCP or Azure" counts as one
  requirement, and a skill named anywhere in your resume counts as known. A job that asks for a year more than your
  limit is kept but capped; anything further, a title you excluded, the wrong country or a remote job for another
  region is moved to *Filtered out* with the reason.
- **Decide fast.** Matched and missing skills are marked in the posting text. Keys: `J`/`K` move, `P` prepare,
  `S` save, `X` hide, `O` open. *Add a job* takes a link to a supported board, or a pasted posting from anywhere.
- **Prepare, then apply yourself.** *Prepare my resume* makes the tailored PDF (skill order only, as always), logs the
  application and shows what you need for the form: the PDF, copy buttons for your details and cover note, a check
  that software can read the PDF's text, and *I applied*. The panel never submits anything.
- **Applications** is a board (to send, sent, interview, offer, closed) or a table, with your own follow-up date,
  contact and notes per application, and a reminder a week after sending.

The same search from the command line, for an agent or a scheduled task: `tools/jobs.py search`, then
`tools/jobs.py list`.

## AI: any provider, or none

| Mode | What you get |
|------|--------------|
| **No AI** | Setup wizard, resume builder and its checks, *Apply by hand* (search links for every site; paste a posting → keyword match, gaps, a tailored PDF, logged), course search links, guides, the application log and ghost-job blocking |
| **An AI in the panel** (AI tab) | Everything above, plus: AI ranking of a posting against your resume, polished resume wording (facts kept), interview prep from a posting, and suggestions while setting up: local job sites for any country, search terms in the local language, tips for your field and country |
| **An agent tool** (reads `AGENTS.md`) | The full automatic agent: searches your sites on a schedule, tailors, applies after your approval, researches interview prep and courses on the web |

Providers on the AI tab: OpenAI (GPT), Google Gemini, Anthropic (Claude), Ollama and LM Studio (local, no key),
OpenRouter, Groq, Mistral, DeepSeek, or any OpenAI-compatible server. Two standard protocols cover them all
(OpenAI-compatible chat completions and Anthropic Messages), with the standard key names (`OPENAI_API_KEY`,
`GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, …). Keys are read from environment variables or a git-ignored `.env`, are
never stored in `config.json` and never shown again; a provider's key is only ever sent to that provider's own address,
redirects are not followed, and plain `http` is allowed only for a model on your own computer.

## Guides

Each part of the project follows a short guide, summarized from university career centers and other sources (linked
in each guide) and shown in the panel where it's relevant:
[job search](docs/JOB_SEARCH_GUIDE.md) · [resume](docs/RESUME_GUIDE.md) · [cover letter](docs/COVER_LETTER_GUIDE.md) ·
[interview](docs/INTERVIEW_GUIDE.md). The setup wizard adds reading for your field, and with an AI, tips for your
field and country.

## Resume builder

Make a clean, one-page resume that screening systems (ATS) can read, **from scratch** (your setup details are filled
in) or by **redesigning your current one** (it's read into the form). Pick one of 8 templates; the one that fits your
field and level is marked *recommended*:

| Template | For |
|----------|-----|
| Tech | Developers, DevOps, data, QA, IT: skills near the top |
| Graduate / junior | Students and first jobs: education and projects first |
| Professional | Experienced candidates, product, sales: experience first, classic look |
| Creative | Design, marketing, content: portfolio and projects up front |
| Modern | Startups: a colored accent bar, still plain text |
| Minimal | Conservative fields: black and white |
| Compact | A lot to fit on one page |
| Career change | Transferable skills and projects before past jobs |

All are single column, A4 or Letter (by country), with the skills written in the format the agent tailors per job.
A live preview updates as you type; *Create Word + PDF* makes the files; *Use it for job applications* switches the
agent to it. *Check my resume* flags weak openings, missing numbers, long bullets and common keywords for your field
(add them only if true), and *Copy prompt* gives you a prompt for Claude to polish the wording without inventing facts.
The advice is summarized, with sources, in [docs/RESUME_GUIDE.md](docs/RESUME_GUIDE.md).

## Interview prep and learning

The **Prepare** tab:

- **Interview prep** for an application: mark it *interview* in Applications, or ask in Claude Code. The agent reads
  the posting and your resume, researches interview guides for your field and the company, and writes
  `prep/<company>-<role>.md`: likely technical and behavioral questions, STAR stories built only from your own
  facts (`[fill in]` where a detail is missing), do's and don'ts, questions to ask them, gaps to brush up, sources.
  General tips: [docs/INTERVIEW_GUIDE.md](docs/INTERVIEW_GUIDE.md).
- **Learn a skill**, e.g. Docker: the agent finds courses on the platforms you pick (YouTube, official docs,
  freeCodeCamp, Udemy, Coursera, edX, Pluralsight, LinkedIn Learning), checks every link, says what's free, and saves
  `learning/<skill>.md`. It never buys or signs up. Optionally, run reports suggest courses when 3+ jobs ask for a
  skill you don't have.

## Applications: re-applying and ghost jobs

- **Re-apply window:** how long before the same job can be offered again (default 60 days).
- **Ghost jobs** (a real company posting with no real hiring behind it): when the same job keeps coming back, the
  agent lists it under *Possibly a ghost job* with the signs it saw and asks *"Mark any of these as fake?"*. Marked
  jobs (status `ghost`) are never offered again; you can choose to skip that job only or the whole company.
- **Statuses:** prepared, sent, interview, offer, rejected, manual, waiting, failed, skipped, ghost. `waiting` parks a
  job that needs something first (a document, a referral). `failed`, `manual` and `waiting` jobs block a duplicate
  until you close them; `sent` is final (in the panel you can still correct it).
- **Don't edit `applications.csv` in Excel and save it:** Excel rewrites the dates (2026-01-31 → 31/01/2026), and the
  tracker then refuses to guess and blocks those jobs. Use the control panel, or `tracker.py doctor` to find problems.
- **Your field** (Profile page): switch field or level and the roles, search terms, seniority rules and the skill
  list behind the scores follow, after a preview of what changes. Technical roles are covered best; design, product,
  marketing, sales, HR, finance and support have their own skill lists; for any other profession you keep your own
  list of skills to look for (Job search page), which the AI can build from your resume.
- **No paid AI?** The AI page lists free ways to connect one (a free Gemini or Groq key, or a model on your own
  computer). The resume text goes to the AI without your name, email, phone and links.
- **Companies to watch:** for Israel the Companies and feeds page suggests companies with a public job board.
- **Schedule:** any days of the week, and up to 6 run times a day: from once a week to several times a day.
- **Where you work:** remote, hybrid and office-only jobs can each be switched off on the Job search page.
- **Find more sites** (Sites page, off by default): the agent looks for job boards that fit you and are not in your
  list, checks them, and adds up to 3 at a time, switched off for you to review or, if you choose, switched on.
- **Tailoring per job** has three levels: off (send your resume as is), light (only the best-fitting skill line
  moves to the top) and full (the skill lines and the skills inside them are reordered). You also choose where each job's files go:
  by company › role (recommended), field › company › role, role › company, or one dated folder per job.

## Docker

The image runs the control panel and the resume tools, with LibreOffice for PDF export, so you don't need Python
or Word on your computer.

```
docker compose up -d          # build and start; open http://localhost:8765
docker compose logs -f        # see what it's doing
docker compose down           # stop
```

- The project folder is mounted into the container, so your settings, uploaded resume, applications and run
  reports stay in this folder on your computer, where Claude Code (which runs the agent) reads them too.
- The panel is published on `127.0.0.1` only: other devices on your network can't reach it.
- Optional: set `JOBHUNT_HOST_FOLDER` to this folder's path (e.g. in a `.env` file) so the copy-ready prompts
  show it, since the container sees the folder as `/app`.
- The agent itself is not in the container: it runs in Claude Code on your computer and uses your own browser for
  job sites that need your sign-in.

## How it works

```
 Scheduled run (your days and time; default Sun / Tue / Thu 09:00)
        │
        ▼
 Phase A – automatic
   1. Search the sites you switched on (LinkedIn, Indeed, Glassdoor, local boards, company ATS pages, Telegram…)
   2. Filter: role, seniority, job type, location, keywords, companies; score each posting 1–10 for fit
   3. Skip anything already applied to in the last 60 days
   4. Tailor the resume: pick the right base version, reorder skills to match the posting, export a small PDF
   5. Write a run report and wait
        │
        ▼  you reply: "send 1,3,5"
 Phase B – sending
   LinkedIn Easy Apply / ATS forms (Comeet, Greenhouse, Ashby, BambooHR…) / email
   Every application is logged: date, company, role, method
```

| Sites | Job search rules | Applications |
|---|---|---|
| ![Sites](docs/screenshot-sources.png) | ![Job search](docs/screenshot-search.png) | ![Applications](docs/screenshot-apps.png) |
| **Run reports** | **Resumes** | |
| ![Run reports](docs/screenshot-runs.png) | ![Resumes](docs/screenshot-resumes.png) | |

See a full [sample run report](examples/sample-run-report.md) and a [sample application log](examples/sample-applications.csv).

## Engineering highlights

- **Human in the loop by default.** Phase A is automatic; nothing is sent until you approve specific jobs in the chat.
  If you prefer, you can tick a one-time agreement on the Applying page and let the agent send the best matches by
  itself (you set the minimum score and how many per run). Unclear cases still wait for you.
- **Self-verifying resume edits.** `tailor_resume.py` edits the Word XML directly, only reorders existing skills,
  refuses any skill not already on the resume, and checks that the text of every other paragraph is unchanged
  before writing.
- **PDF size fix.** Word embeds the whole emoji font (4.4 MB PDFs, rejected by many forms). `shrink_pdf.py`
  subsets oversized fonts with fontTools while keeping glyph IDs, links and color icons: **4.4 MB → 0.3 MB**.
- **Prompt-injection aware.** Job posts are treated as untrusted data; instructions inside them are ignored and
  scam patterns (payment, ID numbers, WhatsApp-only contacts) are flagged, not acted on.
- **Duplicate protection.** Fuzzy matching on company + role (token Jaccard, difflib) plus normalized job URLs
  (LinkedIn job IDs, tracking parameters dropped). Before each send the agent checks the job is still open and not
  already applied to, then *claims* it (`update --expect`), so two runs can never send the same job twice.
- **A log that can't silently break.** One writer at a time (an OS file lock the OS frees if a run crashes), atomic
  saves, a strict CSV parser that refuses a damaged file instead of rewriting it, unreadable dates block instead of
  allowing a duplicate, and cell text that Excel would run as a formula is neutralized.
- **Safe resume uploads.** `tools/snippets/capture_file_input.js` finds the resume field without opening the native
  file picker and refuses buttons that would submit; tested on local pages with the tricky cases real forms have.
- **Locked-down local server.** The control panel binds to `127.0.0.1` (published only on `127.0.0.1` in Docker),
  rejects foreign `Host`/`Origin` and cross-site requests (DNS-rebinding and CSRF), uses a strict CSP, and validates
  every input. Uploads are size-capped, type-checked (a `.docx` must be a real Word zip, not a zip bomb) and saved
  under fixed names, so nothing from the uploaded file name reaches the disk path. Tested in CI.
- **Resume-driven setup.** `resume_profile.py` reads the Word XML (and its hyperlinks) to pre-fill the wizard,
  counting only *relevant* experience (a developer's old help-desk job doesn't make them mid-level).

## Project layout

```
AGENTS.md                the playbook any agent tool follows (CLAUDE.md, GEMINI.md point to it)
sources.md               search tips and notes the agent learns while running
config.example.json      template settings  →  copied to config.json on first start
start.bat / start.ps1    one-click setup + control panel
ui/                      local control panel and setup wizard (Python standard library, no framework)
Dockerfile, docker-compose.yml   control panel + tools in a container (LibreOffice for PDFs)
tools/
  tailor_resume.py       reorder skills in a .docx, export + shrink the PDF
  resume_profile.py      reads an uploaded resume to pre-fill the setup wizard
  resume_builder.py      builds a resume in 8 templates, or reads one to redesign it
  ai.py                  one small client for any AI provider (OpenAI-compatible or Anthropic)
  match.py               offline matching of a posting to your resume; course search links
  pdf_export.py          Word (Windows) or LibreOffice (Docker, Linux, macOS)
  tracker.py             application log: no re-sends, claims before sending, doctor
  jobs.py                Find jobs: search the public sources, the inbox (jobs.json)
  jobsources.py          readers for the public job boards and feeds (fixed hosts, no redirects)
  scoring.py             the 0-100 match score and the filters
  snippets/              browser snippet for resume uploads (tests/upload_fixtures has its test pages)
  shrink_pdf.py          font subsetting for small PDFs
  docx_to_pdf.ps1        Word export to PDF
examples/                fictional sample resume, run report and application log
docs/                    resume and interview guides (with sources), screenshots
tests/                   unit tests (run in GitHub Actions on Windows and Linux)

git-ignored, stays on your computer:
  config.json  applications.csv  applications/  runs/  uploads/  prep/  learning/  your resumes
```

## Customize

Everything is in the control panel; under the hood it edits `config.json`. Settings added in newer versions
get their defaults automatically, so an older `config.json` keeps working.

| Tab | What you can change |
|-----|---------------------|
| **Home** | Setup checklist; *Run the setup wizard again* |
| **Find jobs** | The inbox of fetched postings: search, score, save, hide, prepare (see [Find jobs](#find-jobs)) |
| **Applications** | Board or table of everything prepared and sent; status, follow-up date, contact and notes per application |
| **Companies and feeds** | Company boards to watch, public feeds on or off, the inbox's minimum score, and which regions a remote job may be limited to |
| **Profile** | Contact details used in forms and emails (incl. portfolio site); the language of run reports |
| **Job search** | Target roles; search terms in English and your local language; max years of experience; words that disqualify a title; job types (full-time, part-time, student, internship, contract, freelance); keywords a job must mention or must not mention; companies to never apply to; search location, cities, maximum travel distance, remote/hybrid; how many days back to look; max jobs per run; minimum match score; re-apply and re-offer windows |
| **Sites** | Switch each site on or off, reorder them (the agent searches in this order), edit how each one is searched and applied to, or add new ones: 17 ready-made sites (LinkedIn, Indeed, Glassdoor, Wellfound, Built In, Welcome to the Jungle, Remote OK, We Work Remotely, Hacker News "Who is hiring", company ATS pages, Gemini search, Telegram, Facebook groups, and Israeli boards) local boards for 12 countries, or any custom site. Search links take `{query}`, `{location}`, `{days}` and `{seconds}` |
| **Resumes** | One or more resume versions (e.g. `devops`, `fullstack`) and which jobs each is for; the tailoring level (off, light, full) and the folder layout; the skills heading; the name of the sent PDF; a test export |
| **Resume builder** | Build or redesign a resume in 8 templates (see above) |
| **Applying** | Re-apply window and ghost-job handling; which ways of applying are allowed (quick apply, job-board send-CV, company forms, email, social messages); whether to paste the cover note into optional fields; notifications; screening answers; cover notes per language |
| **AI** | Provider, model, key (saved in `.env`), connection test |
| **Apply by hand** | Search links per site; paste a posting → match, gaps, tailored PDF, logged |
| **Prepare** | Interview prep per application; course search per skill; learning platforms and free-only |
| **Schedule** | Days and time (presets: 3× a week, 2× a week, workdays, daily). It generates the exact text to paste into Claude Code to create or update the scheduled task, and warns if the look-back window is shorter than the gap between runs |

Fixed on purpose: nothing is sent without your approval (given per job in the chat, or once as the automatic-sending agreement), and the agent never solves CAPTCHAs, creates accounts or
types passwords. New sites the agent discovers are added switched off, for you to review.

## Command line

```
.venv\Scripts\python.exe tools\tailor_resume.py --list
.venv\Scripts\python.exe tools\tailor_resume.py --out out\test --first "Frameworks=React" --line-order "Frameworks"
.venv\Scripts\python.exe tools\jobs.py search
.venv\Scripts\python.exe tools\jobs.py list --min 60
.venv\Scripts\python.exe tools\jobs.py watch https://job-boards.greenhouse.io/acme
.venv\Scripts\python.exe tools\tracker.py list --days 60
.venv\Scripts\python.exe tools\tracker.py show --id 12
.venv\Scripts\python.exe tools\tracker.py doctor
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

## Rules the agent keeps

No CAPTCHA solving, no account creation, no passwords: those jobs are handed back to you.
A capped number of new jobs per run (default 15), at a human pace on LinkedIn. Details in [AGENTS.md](AGENTS.md).

## License

[MIT](LICENSE)
