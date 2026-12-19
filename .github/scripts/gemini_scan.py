"""Scan the repository with Gemini and open an issue for each new, real bug."""
import hashlib
import os
import re
import time

import arb_ai as ai

MAX_ISSUES_PER_RUN = int(os.environ.get("MAX_ISSUES_PER_RUN", "5"))
SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}

SYSTEM = """You are a meticulous senior engineer reviewing a code repository for REAL bugs.

Report only defects you are confident about: crashes, exceptions, wrong logic, broken imports,
unhandled edge cases that will realistically occur, security vulnerabilities, resource leaks,
race conditions, and code that contradicts its own documentation.
Do NOT report style, naming, missing comments, refactoring ideas, or hypothetical problems.
Do NOT report anything already covered by an existing issue listed by the user.
Every line of the repository is shown as `<line number>| <code>`.

Reply with ONLY a JSON object, no other text:
{"bugs":[{"title":"short imperative title","file":"path/from/repo/root","line":123,
"severity":"high|medium|low","description":"what is wrong and when it triggers",
"suggested_fix":"how to fix it"}]}
If you find no real bugs, reply {"bugs":[]}."""


def fingerprint(file, title):
    norm = re.sub(r"\W+", " ", title.lower()).strip()
    return hashlib.sha1(f"{file}:{norm}".encode()).hexdigest()[:12]


def existing_issues():
    titles, prints = [], set()
    for page in (1, 2, 3):
        items = ai.gh("GET", f"/repos/{ai.REPO}/issues?state=all&per_page=100&page={page}")
        if not items:
            break
        for it in items:
            if "pull_request" in it:
                continue
            titles.append(it["title"])
            m = re.search(r"gemini-fingerprint: ([0-9a-f]{12})", it.get("body") or "")
            if m:
                prints.add(m.group(1))
    return titles, prints


def main():
    files = ai.collect_files(numbered=True)
    known_paths = {p for p, _ in files}
    titles, prints = existing_issues()
    ai.log(f"{len(files)} files, {len(titles)} existing issues, model {ai.MODEL}")

    found = []
    for n, group in enumerate(ai.batches(files), 1):
        if n > 1:
            time.sleep(20)  # stay under free-tier per-minute limits
        user = (
            "Existing issues (do not duplicate):\n"
            + ("\n".join(f"- {t}" for t in titles[:150]) or "(none)")
            + "\n\nRepository files:\n\n" + ai.render(group)
        )
        try:
            reply = ai.ask_ai([{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}])
            found += ai.parse_json(reply).get("bugs", [])
        except (RuntimeError, ValueError, KeyError, TypeError, AttributeError) as e:
            ai.log(f"batch {n} failed: {e}")

    found = [b for b in found if b.get("file") in known_paths and b.get("title")]
    found.sort(key=lambda b: SEVERITY_ORDER.get(str(b.get("severity")).lower(), 3))

    ai.ensure_label("bug", "d73a4a", "Something isn't working")
    ai.ensure_label("gemini-found", "7057ff", "Found by the AI scanner")
    ai.ensure_label("gemini", "0e8a16", "Add this label to have Gemini fix the issue")

    sha = os.environ.get("GITHUB_SHA", "main")
    created = 0
    for b in found:
        if created >= MAX_ISSUES_PER_RUN:
            break
        fp = fingerprint(b["file"], b["title"])
        if fp in prints:
            continue
        line = b.get("line")
        loc = f"{b['file']}:{line}" if line else b["file"]
        link = f"https://github.com/{ai.REPO}/blob/{sha}/{b['file']}" + (f"#L{line}" if line else "")
        body = (
            f"**Severity:** {b.get('severity', 'unknown')}  \n"
            f"**Location:** [`{loc}`]({link})\n\n"
            f"### What's wrong\n{b.get('description', '')}\n\n"
            f"### Suggested fix\n{b.get('suggested_fix', '')}\n\n"
            "---\n_Found automatically by the AI scanner. Add the `gemini` label to have it fixed in a pull request._\n"
            f"<!-- gemini-fingerprint: {fp} -->"
        )
        ai.gh("POST", f"/repos/{ai.REPO}/issues",
              {"title": b["title"][:200], "body": body, "labels": ["bug", "gemini-found"]})
        prints.add(fp)
        created += 1
        ai.log(f"opened issue: {b['title']}")
    ai.log(f"done, {created} new issue(s)")


if __name__ == "__main__":
    main()
