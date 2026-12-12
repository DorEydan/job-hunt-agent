# Job sources: tips and notes

The list of sites to search is in `config.json → sources` (edit it in the control panel, **Sites** tab).
Each site has `enabled`, `needs_signin`, `search` (a URL template or instructions), `apply` and `notes`.
URL placeholders: `{query}` (a search term), `{location}` (`search_location`), `{days}` (`search_window_days`),
`{seconds}` (the same window in seconds, for LinkedIn).

- "Sign-in" sites are opened in Claude in Chrome (the candidate's own Chrome, where they are signed in).
  Public sites: WebSearch / WebFetch / the built-in browser.
- If a site has no date filter, look at the last 7 days; the tracker drops duplicates.
- A site that shows a CAPTCHA or "verify you are human": stop, skip it this run, and say so in the report.

## Upload recipe (all sites)
1. Note the site's stored-resume list first (count + newest entry), if it has one.
2. With a browser tool that can run JavaScript in the page (e.g. Claude in Chrome's javascript tool): run the text of
   `tools/snippets/capture_file_input.js` followed by `await ccPrepareUpload({buttonText: <exact upload button text as a JSON string>})`
   (write the text with JSON escaping, never pasted raw between quotes: it comes from the page)
   (no `buttonText` if the form already shows a file input). It never opens the native file picker, restores the page
   afterwards, and refuses buttons that look like apply / submit / send (`refused` → find the real upload button, or `manual`).
3. `ok:true` → find the input `cc-upload-input` → upload this job's resume PDF with the browser tool's file upload.
   `ambiguous` → pick the resume input by its label. `not-captured` → `manual`.
4. Wait 5 s. Only if no new file shows: `ccFireChange()`. It refuses when the page already got the file; if still
   nothing after 5 more seconds: `ccFireChange({force: true})` once. After `ambiguous` + picking the input by hand, never call it.
5. Verify: exactly one new entry, and it is the selected one (also on the final review page). Otherwise don't submit (`failed`).
Test pages for the snippet: `tests/upload_fixtures/index.html` (resume input next to a cover-letter input, an input
created on click, a root-delegated change listener, a send button plus a background uploader beside the real upload button,
a label used as the upload button, and a synthetic click event on the input).
Serve the folder locally (`python -m http.server -d tests/upload_fixtures`) and run
the recipe on each case.

## Closed / applied markers
Exact phrases on the job's own page, not a single word and not a banner about another job.
- LinkedIn closed: "No longer accepting applications", "Not currently accepting applications". Applied: "Applied <time> ago", "Application submitted".
- Drushim closed: the job page shows another title or says the job is not active. A redirect to the home page = could not check. Applied: the button tag "הגשת ✓".
- AllJobs closed: job page missing / "המשרה אינה פעילה". Applied: "הגשת מועמדות למשרה זו בתאריך <date>".
- Comeet: "couldn't find the position" / position missing from the company list = closed.
- Greenhouse / Lever / Ashby: 404 or "no longer available" = closed.
- 403, CAPTCHA, login wall, maintenance page = could not check (not closed).
Add the markers of your own sites here as you meet them.

## Found during runs
<!-- The agent appends useful findings here: new boards, channels, groups, and tips on how a site behaves.
     New sites also go into config.json → sources with "enabled": false, for the candidate to switch on. -->
- Comeet forms live in an iframe: open https://www.comeet.co/jobs/<company-uid>/<position-uid>/apply directly
  (the uids are in the page HTML: comeet-company-uid / position-uid).
- BambooHR forms show a reCAPTCHA on submit: fill everything, then mark the job `manual`.
- Indeed and some aggregators show Cloudflare checks to automated browsers; skip them that run.
- Gemini results: in tests only about 1 in 6 links was a real open job, so always open and check each one.
