"""Generate static profile cards from public GitHub data."""

import json
import os
import re
from collections import Counter
from html import escape
from pathlib import Path
from urllib.request import Request, urlopen

API = "https://api.github.com"
OWNER = os.environ.get("PROFILE_OWNER", "Eydo99")
OUTPUT = Path("assets/stats")


def github(path):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "profile-stats"}
    token = os.environ.get("GH_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    with urlopen(Request(f"{API}{path}", headers=headers), timeout=30) as response:
        return json.load(response)


def repositories():
    page = 1
    while True:
        repos = github(f"/users/{OWNER}/repos?type=owner&per_page=100&page={page}")
        yield from (repo for repo in repos if not repo["fork"] and not repo["private"])
        if len(repos) < 100:
            break
        page += 1


def card(title, rows):
    height = 70 + 24 * len(rows)
    lines = []
    for index, (label, value) in enumerate(rows):
        y = 58 + index * 24
        lines.append(f'<text x="20" y="{y}">{escape(label)}</text>')
        lines.append(f'<text x="310" y="{y}" text-anchor="end">{escape(value)}</text>')
    body = "\n    ".join(lines)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="330" height="{height}" viewBox="0 0 330 {height}" role="img" aria-label="{escape(title, quote=True)}">
  <rect width="330" height="{height}" rx="12" fill="#1a1b27"/>
  <text x="20" y="31" fill="#7aa2f7" font-family="system-ui, sans-serif" font-size="18" font-weight="bold">{escape(title)}</text>
  <g fill="#c0caf5" font-family="system-ui, sans-serif" font-size="14">
    {body}
  </g>
</svg>
"""


def main():
    if not re.fullmatch(r"[A-Za-z0-9-]+", OWNER):
        raise ValueError("Invalid GitHub username")
    profile = github(f"/users/{OWNER}")
    repos = list(repositories())
    languages = Counter()
    for repo in repos:
        languages.update(github(f"/repos/{repo['full_name']}/languages"))
    total = sum(languages.values())
    top_languages = [
        (name, f"{size / total:.1%}")
        for name, size in sorted(languages.items(), key=lambda item: (-item[1], item[0]))[:5]
    ]
    stats = [
        ("Public repositories", str(profile["public_repos"])),
        ("Stars on non-fork repositories", str(sum(repo["stargazers_count"] for repo in repos))),
        ("Followers", str(profile["followers"])),
    ]
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "github-stats.svg").write_text(card("GitHub stats", stats), encoding="utf-8")
    (OUTPUT / "top-languages.svg").write_text(
        card("Top languages · by public code bytes", top_languages or [("No language data", "—")]),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
