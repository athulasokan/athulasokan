"""Generate a minimalist dark-navy GitHub stats SVG from live GitHub API data."""

from __future__ import annotations

import json
import os
import pathlib
import urllib.request
from datetime import datetime, timezone
from html import escape

USERNAME = os.environ.get("GITHUB_USERNAME", "athulasokan")
OUT_PATH = pathlib.Path(__file__).resolve().parent.parent / "assets" / "github-stats.svg"

GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    createdAt
    followers { totalCount }
    repositories(first: 100, privacy: PUBLIC, isFork: false) {
      totalCount
      nodes {
        stargazerCount
      }
    }
    contributionsCollection {
      totalCommitContributions
      totalPullRequestContributions
      totalIssueContributions
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
          }
        }
      }
    }
  }
}
"""


def fetch_graphql(token: str) -> dict:
    payload = json.dumps({"query": GRAPHQL_QUERY, "variables": {"login": USERNAME}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": f"{USERNAME}-profile-stats",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if "errors" in data or not data.get("data", {}).get("user"):
        raise RuntimeError(f"GraphQL error: {data.get('errors')}")
    return data["data"]["user"]


def fetch_rest_fallback() -> dict:
    headers = {"User-Agent": f"{USERNAME}-profile-stats"}
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(f"https://api.github.com/users/{USERNAME}", headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        user = json.loads(resp.read().decode("utf-8"))
    return {
        "createdAt": user.get("created_at", "2025-07-22T00:00:00Z"),
        "followers": {"totalCount": user.get("followers", 0)},
        "repositories": {"totalCount": user.get("public_repos", 0), "nodes": []},
        "contributionsCollection": {
            "totalCommitContributions": 0,
            "totalPullRequestContributions": 0,
            "totalIssueContributions": 0,
            "contributionCalendar": {"totalContributions": 0, "weeks": []},
        },
    }


def load_stats() -> dict:
    json_path = os.environ.get("STATS_JSON_PATH")
    if json_path and pathlib.Path(json_path).exists():
        raw = json.loads(pathlib.Path(json_path).read_text(encoding="utf-8-sig"))
        return raw["data"]["user"] if "data" in raw else raw

    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        try:
            return fetch_graphql(token)
        except Exception as exc:
            print(f"GraphQL fetch failed ({exc}); falling back to REST")
    return fetch_rest_fallback()


def build_svg(user: dict) -> str:
    repos_total = user["repositories"]["totalCount"]
    stars_total = sum(n.get("stargazerCount", 0) for n in user["repositories"].get("nodes", []))
    cc = user["contributionsCollection"]
    commits = cc.get("totalCommitContributions", 0)
    prs = cc.get("totalPullRequestContributions", 0)
    total_contribs = cc.get("contributionCalendar", {}).get("totalContributions", 0)

    created_raw = user.get("createdAt", "2025-07-22T00:00:00Z")
    created_dt = datetime.fromisoformat(created_raw.replace("Z", "+00:00"))
    member_since = created_dt.strftime("%b %Y")
    updated_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    days = []
    for week in cc.get("contributionCalendar", {}).get("weeks", []):
        days.extend(week.get("contributionDays", []))
    recent_days = days[-28:] if days else [{"date": updated_utc, "contributionCount": 0}] * 28
    max_count = max((d["contributionCount"] for d in recent_days), default=1)
    max_scale = max(max_count, 1)

    # Render minimalist 28-day activity bars on right panel (x=470..836)
    bars_svg = []
    chart_x = 472
    chart_y = 74
    chart_w = 356
    chart_h = 84
    step = chart_w / max(len(recent_days), 1)
    bar_w = max(int(step - 4), 4)

    for idx, day in enumerate(recent_days):
        cnt = day["contributionCount"]
        x = chart_x + idx * step
        if cnt == 0:
            h = 4
            fill = "#1E293B"
        else:
            h = max(int((cnt / max_scale) * chart_h), 10)
            fill = "#38BDF8" if cnt == max_count else "#2563EB"
        y = chart_y + chart_h - h
        bars_svg.append(
            f'<rect x="{x:.1f}" y="{y}" width="{bar_w}" height="{h}" rx="2" fill="{fill}">'
            f'<title>{escape(day["date"])}: {cnt} contributions</title></rect>'
        )

    start_label = recent_days[0]["date"][5:] if recent_days else ""
    end_label = recent_days[-1]["date"][5:] if recent_days else ""

    metrics = [
        ("Public Repositories", str(repos_total)),
        ("Commits (12M)", str(commits)),
        ("Contributions (12M)", str(total_contribs)),
        ("Pull Requests", str(prs)),
        ("Stars Earned", str(stars_total)),
    ]

    rows_svg = []
    for i, (label, val) in enumerate(metrics):
        y = 78 + i * 26
        rows_svg.append(
            f'<text x="28" y="{y}" font-size="13" fill="#94A3B8">{escape(label)}</text>'
            f'<text x="396" y="{y}" text-anchor="end" font-size="14" font-weight="700" fill="#F8FAFC">{escape(val)}</text>'
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="860" height="220" viewBox="0 0 860 220" role="img" aria-label="GitHub Activity Overview for @{escape(USERNAME)}">
  <defs>
    <linearGradient id="cardBg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#0B1220" />
      <stop offset="100%" stop-color="#0F172A" />
    </linearGradient>
  </defs>

  <rect x="1" y="1" width="858" height="218" rx="12" fill="url(#cardBg)" stroke="#1E293B" stroke-width="2" />
  <line x1="430" y1="24" x2="430" y2="196" stroke="#1E293B" stroke-width="1.5" />

  <g font-family="Segoe UI, -apple-system, BlinkMacSystemFont, Helvetica, Arial, sans-serif">
    <!-- Left panel: Metrics -->
    <text x="28" y="40" font-size="14" font-weight="700" fill="#F8FAFC">GitHub Metrics</text>
    <text x="396" y="40" text-anchor="end" font-size="12" font-weight="600" fill="#38BDF8">Since {escape(member_since)}</text>
    <line x1="28" y1="52" x2="396" y2="52" stroke="#1E293B" stroke-width="1" />
    {"".join(rows_svg)}

    <!-- Right panel: 28-Day Contribution Activity -->
    <text x="462" y="40" font-size="14" font-weight="700" fill="#F8FAFC">28-Day Contribution Activity</text>
    <text x="832" y="40" text-anchor="end" font-size="12" font-weight="600" fill="#94A3B8">Peak: {max_count}/day</text>
    <line x1="462" y1="52" x2="832" y2="52" stroke="#1E293B" stroke-width="1" />

    <!-- Baseline -->
    <line x1="462" y1="158" x2="832" y2="158" stroke="#1E293B" stroke-width="1" />
    {"".join(bars_svg)}

    <text x="472" y="182" font-size="11" fill="#94A3B8">{escape(start_label)}</text>
    <text x="647" y="182" text-anchor="middle" font-size="11" fill="#94A3B8">Daily Contributions</text>
    <text x="826" y="182" text-anchor="end" font-size="11" fill="#94A3B8">{escape(end_label)}</text>
    <text x="832" y="202" text-anchor="end" font-size="10.5" fill="#64748B">Synced via GitHub Actions · {escape(updated_utc)} UTC</text>
  </g>
</svg>
"""


def main() -> None:
    user = load_stats()
    svg = build_svg(user)
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(svg, encoding="utf-8")
    print(f"Wrote {OUT_PATH}")


if __name__ == "__main__":
    main()
