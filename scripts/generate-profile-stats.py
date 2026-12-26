"""Fetch public GitHub data, then render static Tokyo Night profile cards."""

import json
import os
import re
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import date
from html import escape
from pathlib import Path
from urllib.request import Request, urlopen

API = "https://api.github.com"
OUTPUT = Path("assets/stats")
QUERY = """
query PublicProfile($login: String!) {
  user(login: $login) {
    name
    followers { totalCount }
    pullRequests { totalCount }
    issues { totalCount }
    repositoriesContributedTo(first: 1, contributionTypes: [COMMIT, ISSUE, PULL_REQUEST, REPOSITORY]) {
      totalCount
    }
    contributionsCollection {
      totalCommitContributions
      totalPullRequestReviewContributions
    }
  }
}
"""
COLORS = {
    "Python": "#3572A5", "Jupyter Notebook": "#DA5B0B", "Java": "#b07219",
    "TypeScript": "#3178c6", "JavaScript": "#f1e05a", "C": "#555555",
    "C++": "#f34b7d", "HTML": "#e34c26", "CSS": "#563d7c",
    "SCSS": "#c6538c", "Shell": "#89e051", "TeX": "#3D6117",
}
ICONS = (
    "M8 1l2 4.5 5 .5-3.7 3.2 1 4.8L8 11.6 3.7 14l1-4.8L1 6l5-.5z",
    "M0 8h3m10 0h3M13 8A5 5 0 1 1 3 8a5 5 0 0 1 10 0z",
    "M4 5v6m8-6v1a3 3 0 0 1-3 3H8m4-4a1.5 1.5 0 1 0 0-3 1.5 1.5 0 0 0 0 3zM4 5a1 1 0 1 0 0-2 1 1 0 0 0 0 2zm0 9a1 1 0 1 0 0-2 1 1 0 0 0 0 2zM12 14v-3",
    "M8 15a7 7 0 1 0 0-14 7 7 0 0 0 0 14zm0-10v4m0 2v1",
    "M2 3h12v10H2zM5 6h6M5 9h4",
)


def request(path, token, payload=None):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "profile-stats"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload).encode()
    with urlopen(Request(API + path, headers=headers, data=data), timeout=30) as response:
        return json.load(response)


def public_data(owner, token):
    result = request("/graphql", token, {"query": QUERY, "variables": {"login": owner}})
    if result.get("errors") or not result.get("data", {}).get("user"):
        raise RuntimeError(f"GitHub GraphQL profile query failed: {result.get('errors')}")
    user = result["data"]["user"]
    repos = []
    page = 1
    while True:
        batch = request(f"/users/{owner}/repos?type=owner&per_page=100&page={page}", token)
        repos.extend(repo for repo in batch if not repo["private"] and not repo["fork"])
        if len(batch) < 100:
            break
        page += 1
    languages = Counter()
    for repo in repos:
        languages.update(request(f"/repos/{repo['full_name']}/languages", token))
    contributions = user["contributionsCollection"]
    metrics = {
        "stars": sum(repo["stargazers_count"] for repo in repos),
        "commits": contributions["totalCommitContributions"],
        "prs": user["pullRequests"]["totalCount"],
        "issues": user["issues"]["totalCount"],
        "contributed": user["repositoriesContributedTo"]["totalCount"],
        "reviews": contributions["totalPullRequestReviewContributions"],
        "followers": user["followers"]["totalCount"],
    }
    return user["name"] or owner, metrics, languages


def rank(metrics):
    # Relative rank model used by the upstream GitHub Readme Stats project.
    exponential = sum(
        weight * (1 - 2 ** (-metrics[key] / median))
        for key, median, weight in (("commits", 250, 2), ("prs", 50, 3), ("issues", 25, 1), ("reviews", 2, 1))
    )
    rational = sum(
        weight * metrics[key] / (median + metrics[key])
        for key, median, weight in (("stars", 50, 4), ("followers", 10, 1))
    )
    percentile = 100 * (1 - (exponential + rational) / 12)
    grades = ("S", "A+", "A", "A-", "B+", "B", "B-", "C+", "C")
    bounds = (1, 12.5, 25, 37.5, 50, 62.5, 75, 87.5, 100)
    grade = next(grade for grade, bound in zip(grades, bounds) if percentile <= bound)
    return grade, 100 - percentile


def svg(title, width, height, body):
    title = escape(title)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title">
  <title id="title">{title}</title>
  <rect width="{width}" height="{height}" rx="4.5" fill="#1a1b27"/>
  <g font-family="'Segoe UI', Ubuntu, sans-serif">
    <text x="25" y="35" fill="#70a5fd" font-size="18" font-weight="600">{title}</text>
    {body}
  </g>
</svg>
"""


def stats_card(name, metrics):
    grade, progress = rank(metrics)
    rows = (
        ("Total Stars Earned", "stars"), (f"Total Commits ({date.today().year})", "commits"),
        ("Total PRs", "prs"), ("Total Issues", "issues"), ("Contributed to (last year)", "contributed"),
    )
    items = []
    for i, (label, key) in enumerate(rows):
        y = 63 + 25 * i
        items.append(
            f'<path d="{ICONS[i]}" transform="translate(25 {y - 13})" fill="none" stroke="#bf91f3" stroke-width="1.4"/>'
            f'<text x="50" y="{y}">{label}:</text>'
            f'<text x="250" y="{y}" text-anchor="end">{metrics[key]:,}</text>'
        )
    body = "\n    ".join(items)
    return svg(f"{name}'s GitHub Stats", 450, 195, f"""
    <g fill="#38bdae" font-size="14" font-weight="600">{body}</g>
    <circle cx="365" cy="112" r="40" fill="none" stroke="#70a5fd" stroke-opacity=".2" stroke-width="6"/>
    <circle cx="365" cy="112" r="40" fill="none" stroke="#70a5fd" stroke-width="6"
      stroke-linecap="round" pathLength="100" stroke-dasharray="{progress:.2f} 100"
      transform="rotate(-90 365 112)"/>
    <text x="365" y="121" text-anchor="middle" fill="#70a5fd" font-size="28" font-weight="700">{grade}</text>""")


def languages_card(languages):
    top = sorted(languages.items(), key=lambda pair: (-pair[1], pair[0]))[:5]
    total = sum(size for _, size in top)
    if not total:
        return svg("Most Used Languages", 300, 105, '<text x="25" y="70" fill="#38bdae">No public language data</text>')
    x = 25
    bars, labels = [], []
    for i, (name, size) in enumerate(top):
        share, color = size / total, COLORS.get(name, "#70a5fd")
        width = share * 250
        bars.append(f'<rect x="{x:.2f}" y="53" width="{width:.2f}" height="8" fill="{color}"/>')
        x += width
        left, y = 25 + 133 * (i % 2), 82 + 25 * (i // 2)
        labels.append(
            f'<circle cx="{left + 5}" cy="{y - 4}" r="5" fill="{color}"/>'
            f'<text x="{left + 15}" y="{y}" fill="#38bdae" font-size="11">{escape(name)} {share:.2%}</text>'
        )
    return svg("Most Used Languages", 300, 152, f"""
    <defs><clipPath id="bar"><rect x="25" y="53" width="250" height="8" rx="4"/></clipPath></defs>
    <g clip-path="url(#bar)">{''.join(bars)}</g>
    {''.join(labels)}""")


def main():
    owner = os.environ["PROFILE_OWNER"]
    if not re.fullmatch(r"[A-Za-z0-9-]+", owner):
        raise ValueError("Invalid GitHub username")
    name, metrics, languages = public_data(owner, os.environ["GH_TOKEN"])
    cards = {"github-stats.svg": stats_card(name, metrics), "top-languages.svg": languages_card(languages)}
    for card in cards.values():
        ET.fromstring(card)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    for filename, card in cards.items():
        (OUTPUT / filename).write_text(card, encoding="utf-8")


if __name__ == "__main__":
    main()
