"""Fetch a user's public GitHub numbers into data/github.json (the workflow runs this daily)."""

from __future__ import annotations

import argparse
import json
import os
import urllib.request
from pathlib import Path
from typing import Any

API = "https://api.github.com/graphql"
TIMEOUT_S = 30
QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      totalCommitContributions
      totalPullRequestContributions
      totalIssueContributions
      contributionCalendar { weeks { contributionDays { date contributionCount } } }
    }
    repositories(first: 100, ownerAffiliations: OWNER, privacy: PUBLIC, isFork: false) {
      totalCount
      nodes {
        stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) { edges { size node { name } } }
      }
    }
  }
}
"""


def parse(payload: Any) -> dict[str, object]:
    """Reduce the GraphQL response to the schema generate.load_stats validates."""
    if not isinstance(payload, dict) or payload.get("errors"):
        raise ValueError(
            f"GitHub API returned errors: {payload.get('errors') if isinstance(payload, dict) else payload}"
        )
    try:
        user = payload["data"]["user"]
        contributions = user["contributionsCollection"]
        repos = user["repositories"]
        days = [day for week in contributions["contributionCalendar"]["weeks"] for day in week["contributionDays"]]
        languages: dict[str, int] = {}
        for repo in repos["nodes"]:
            for edge in repo["languages"]["edges"]:
                languages[edge["node"]["name"]] = languages.get(edge["node"]["name"], 0) + edge["size"]
        return {
            "calendar_start": days[0]["date"],
            "counts": [day["contributionCount"] for day in days],
            "commits": contributions["totalCommitContributions"],
            "prs": contributions["totalPullRequestContributions"],
            "issues": contributions["totalIssueContributions"],
            "stars": sum(repo["stargazerCount"] for repo in repos["nodes"]),
            "repos": repos["totalCount"],
            "languages": languages,
        }
    except (KeyError, TypeError, IndexError) as exc:
        raise ValueError("GitHub API response did not have the expected shape") from exc


def fetch(login: str, token: str) -> Any:
    request = urllib.request.Request(
        API,
        data=json.dumps({"query": QUERY, "variables": {"login": login}}).encode(),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json", "User-Agent": login},
    )
    with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
        return json.load(response)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("login", help="GitHub username")
    parser.add_argument("--out", type=Path, default=Path("data/github.json"))
    args = parser.parse_args()
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        raise SystemExit("GITHUB_TOKEN is not set")
    stats = parse(fetch(args.login, token))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(stats, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
