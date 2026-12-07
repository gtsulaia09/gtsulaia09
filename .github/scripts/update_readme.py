"""Refresh the live sections of the profile README from the GitHub API.

Rewrites the text between these marker pairs in README.md:
  <!-- RECENT:START --> ... <!-- RECENT:END -->   the most recently pushed repositories
  <!-- NUMBERS:START --> ... <!-- NUMBERS:END --> repository, star and language totals

Runs in .github/workflows/profile.yml with the workflow's own GITHUB_TOKEN.
Standard library only, so the workflow needs no install step.
"""

import json
import os
import re
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

USER = os.environ.get("PROFILE_USER", "gtsulaia09")
README = Path(__file__).resolve().parents[2] / "README.md"
RECENT_COUNT = 5


def api(path):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": f"{USER}-profile-readme"}
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    with urllib.request.urlopen(urllib.request.Request(f"https://api.github.com{path}", headers=headers)) as r:
        return json.load(r)


def ago(iso):
    seconds = (datetime.now(timezone.utc) - datetime.fromisoformat(iso.replace("Z", "+00:00"))).total_seconds()
    for size, unit in ((86400 * 365, "year"), (86400 * 30, "month"), (86400 * 7, "week"), (86400, "day"), (3600, "hour")):
        if seconds >= size:
            n = int(seconds // size)
            return f"{n} {unit}{'' if n == 1 else 's'} ago"
    return "just now"


def badge(label, value, color):
    def esc(s):
        return quote(str(s).replace("-", "--").replace("_", "__"))
    return f'<img src="https://img.shields.io/badge/{esc(label)}-{esc(value)}-{color}?style=for-the-badge" alt="{label}: {value}" />'


def replace(text, name, body):
    pattern = re.compile(rf"(<!-- {name}:START -->)(.*?)(<!-- {name}:END -->)", re.S)
    if not pattern.search(text):
        raise SystemExit(f"README.md has no {name} markers")
    return pattern.sub(lambda m: f"{m.group(1)}\n{body}\n{m.group(3)}", text)


SIGN_OFFS = [
    "Sir, shall I deploy to production?",
    "Sir, the backlog is groomed. Shall we suit up?",
    "Sir, I've taken the liberty of writing the tests.",
    "Sir, may I remind you it is Friday. Deploy anyway?",
    "Sir, the requirements have changed. Again.",
    "Sir, the client would like it 'more premium'.",
    "Sir, all builds are green. Suspiciously green.",
]


def intercepted_commit(repos, day):
    """One real commit message from a recently pushed project, a different one each day."""
    messages = []
    for r in repos[:4]:
        try:
            commits = api(f"/repos/{r['full_name']}/commits?per_page=40&author={USER}")
        except Exception:
            continue
        for c in commits:
            first = c["commit"]["message"].splitlines()[0].strip()
            if first and not first.lower().startswith(("merge ", "revert \"")) and len(c["parents"]) < 2:
                messages.append((r["name"], first))
    if not messages:
        return None
    name, msg = messages[(day * 7919) % len(messages)]
    msg = msg if len(msg) <= 46 else msg[:45].rstrip() + "…"
    return f'"{msg}" ({name})'.replace("<", "&lt;").replace(">", "&gt;")


def jarvis(repos, languages, stars):
    """A J.A.R.V.I.S.-style status report built from live numbers. The sign-off rotates daily."""
    now = datetime.now(timezone.utc)
    latest = repos[0] if repos else None
    live = sum(1 for r in repos if r.get("homepage"))
    comms = intercepted_commit(repos, now.timetuple().tm_yday)

    def line(label, value):
        return f"  ▸ {label} {'.' * max(2, 22 - len(label))} {value}"

    lines = [
        "&gt; J.A.R.V.I.S., status report.",
        "",
        line("Suits in the lab", f"{len(repos)} public projects"),
        line("Flight-ready", f"{live} with live demos"),
        line("Latest upgrade", f"{latest['name']} ({ago(latest['pushed_at'])})" if latest else "none yet"),
        line("Primary alloy", languages.most_common(1)[0][0] if languages else "unknown"),
        line("Stars collected", stars),
        line("Coffee reserves", "critical ☕"),
        line("Vibe level", "100%"),
        *(["", "  ▸ Intercepted transmission:", f"    {comms}"] if comms else []),
        "",
        f"&gt; {SIGN_OFFS[now.timetuple().tm_yday % len(SIGN_OFFS)]}",
        "",
        f"  <sub>log updated {now:%Y-%m-%d %H:%M} UTC</sub>",
    ]
    return "<pre>\n" + "\n".join(lines) + "\n</pre>"


def main():
    repos = [r for r in api(f"/users/{USER}/repos?per_page=100&type=owner&sort=pushed")
             if not r["fork"] and not r["archived"] and r["name"].lower() != USER.lower()]

    rows = ["| Project | What it is | Language | Updated |", "|:--|:--|:-:|:-:|"]
    for r in repos[:RECENT_COUNT]:
        desc = (r["description"] or "").replace("|", "\\|")
        if len(desc) > 110:
            desc = desc[:107].rstrip() + "…"
        rows.append(f"| [**{r['name']}**]({r['html_url']}) | {desc} | {r['language'] or '—'} | {ago(r['pushed_at'])} |")

    languages = Counter(r["language"] for r in repos if r["language"])
    stars = sum(r["stargazers_count"] for r in repos)
    numbers = "\n".join([
        '<p align="center">',
        "  " + badge("Public projects", len(repos), "2c9fe5"),
        "  " + badge("Stars", stars, "f59e0b"),
        "  " + badge("Languages", len(languages), "8b5cf6"),
        "  " + badge("Top language", languages.most_common(1)[0][0] if languages else "—", "14b8a6"),
        "</p>",
    ])

    text = README.read_text(encoding="utf-8")
    text = replace(text, "RECENT", "\n".join(rows))
    text = replace(text, "NUMBERS", numbers)
    text = replace(text, "JARVIS", jarvis(repos, languages, stars))
    README.write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
