#!/usr/bin/env python3
"""Match a job posting to the resume without AI: which of your skills it asks for, in what order, and what's missing.

Used by the control panel's "Prepare a resume for a job" when no AI is set up (and as a first pass when one is).
Pure keyword matching: it never adds a skill, it only orders the ones already on the resume.

    python tools/match.py posting.txt            # uses the configured resume version
"""
import json
import sys
from pathlib import Path
from urllib.parse import quote_plus

sys.path.insert(0, str(Path(__file__).resolve().parent))

from scoring import KNOWN, count, term_re, variants  # noqa: F401  (shared with the job inbox's scoring)


def match(skills, posting, field=None):
    """skills: {label: [items]} from the resume. Returns the order to use, matches, gaps and a 1-10 score."""
    text = posting[:100_000]
    hits = {lbl: {i: count(i, text) for i in items} for lbl, items in skills.items()}
    first = {lbl: [i for i in sorted(items, key=lambda x: -hits[lbl][x]) if hits[lbl][i]] for lbl, items in skills.items()}
    line_order = sorted(skills, key=lambda l: -sum(hits[l].values()))
    matched = [i for lbl in skills for i in skills[lbl] if hits[lbl][i]]
    have = set()
    for items in skills.values():
        for i in items:
            have |= variants(i)
    pool = list(dict.fromkeys(KNOWN.get(field, []) + [k for v in KNOWN.values() for k in v]))  # field first
    gaps = [k for k in pool if not (variants(k) & have) and count(k, text)]
    asked = len(matched) + len(gaps)
    score = round(1 + 9 * len(matched) / asked) if asked else 5
    return {"first": {l: v for l, v in first.items() if v}, "line_order": line_order, "matched": matched,
            "gaps": gaps, "score": score}


def learning_links(skill):
    """Course search links per platform, for when no AI agent can research courses."""
    q = quote_plus(skill)
    return {
        "youtube": f"https://www.youtube.com/results?search_query={q}+full+course",
        "udemy": f"https://www.udemy.com/courses/search/?q={q}&sort=highest-rated",
        "coursera": f"https://www.coursera.org/search?query={q}",
        "edx": f"https://www.edx.org/search?q={q}",
        "freecodecamp": f"https://www.freecodecamp.org/news/search/?query={q}",
        "pluralsight": f"https://www.pluralsight.com/search?q={q}",
        "linkedin-learning": f"https://www.linkedin.com/learning/search?keywords={q}",
        "official-docs": f"https://duckduckgo.com/?q={q}+official+documentation+getting+started",
    }


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import subprocess
    out = subprocess.run([sys.executable, str(Path(__file__).with_name("tailor_resume.py")), "--list"],
                         capture_output=True, text=True, encoding="utf-8", check=True).stdout
    print(json.dumps(match(json.loads(out), Path(sys.argv[1]).read_text(encoding="utf-8")), ensure_ascii=False, indent=2))
