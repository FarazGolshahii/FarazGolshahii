#!/usr/bin/env python3
"""
Automated Telemetry & SVG Generator for FarazGolshahii GitHub Profile README.

Zero external dependencies (Python 3.11+ stdlib only).
Generates dark/light adaptive bespoke SVGs and refreshes the Open-Source
contributions table inside README.md using live GitHub GraphQL data.
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import os
import re
import sys
import textwrap
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

USERNAME = "FarazGolshahii"
ROOT_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT_DIR / "assets"
README_PATH = ROOT_DIR / "README.md"

GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    followers {
      totalCount
    }
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            contributionCount
            date
          }
        }
      }
      totalCommitContributions
      totalPullRequestContributions
      totalIssueContributions
    }
    pullRequests(states: MERGED, first: 40, orderBy: {field: UPDATED_AT, direction: DESC}) {
      totalCount
      nodes {
        title
        number
        url
        mergedAt
        repository {
          nameWithOwner
          isPrivate
          stargazerCount
          owner {
            login
          }
        }
      }
    }
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      nodes {
        name
        description
        stargazerCount
        forkCount
        url
        primaryLanguage {
          name
          color
        }
        languages(first: 8, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node {
              name
              color
            }
          }
        }
      }
    }
  }
}
""".strip()

EXCLUDED_LANGS = {
    "CSS",
    "HTML",
    "SCSS",
    "Less",
    "CMake",
    "PowerShell",
    "Handlebars",
    "Makefile",
    "Batchfile",
    "Rich Text Format",
}

DEFAULT_LANG_COLORS = {
    "TypeScript": "#3178C6",
    "Rust": "#DEA584",
    "JavaScript": "#F1E05A",
    "Python": "#3572A5",
    "Go": "#00ADD8",
    "C++": "#F34B7D",
    "C#": "#7355DD",
    "Java": "#B07219",
    "Shell": "#89E051",
    "Dart": "#00B4AB",
}

FEATURED_PROJECTS = [
    {
        "slug": "ai-office",
        "repo": "AI-Office",
        "description": "Local-first multi-agent virtual office with a Rust daemon, WASI sandbox, Tauri v2 & PixiJS v8.",
        "tags": ["WASI", "Tauri v2", "SolidJS"],
        "fallback_lang": ("Rust", "#DEA584"),
    },
    {
        "slug": "ng-request-merge",
        "repo": "ng-request-merge",
        "description": "Angular HTTP request deduplication and in-flight response merging for high-traffic apps.",
        "tags": ["Angular", "RxJS", "HTTP"],
        "fallback_lang": ("TypeScript", "#3178C6"),
    },
    {
        "slug": "asa-date-picker",
        "repo": "asa-date-picker",
        "description": "Dual Gregorian & Persian (Jalali/Shamsi) Angular date picker library published on npm.",
        "tags": ["Angular", "Jalali", "npm"],
        "fallback_lang": ("TypeScript", "#3178C6"),
    },
    {
        "slug": "quera-solution",
        "repo": "Quera-Solution",
        "description": "Algorithmic problem-solving & competitive programming solutions in C++, Python & Go.",
        "tags": ["Algorithms", "Python", "Go"],
        "fallback_lang": ("C++", "#F34B7D"),
    },
]

THEMES: dict[str, dict[str, str]] = {
    "dark": {
        "bg0": "#0B0F17",
        "bg1": "#0F172A",
        "tile": "#111827",
        "tile_alt": "#0D1422",
        "border": "#1E293B",
        "border_hi": "#334155",
        "text": "#F8FAFC",
        "sub": "#94A3B8",
        "muted": "#64748B",
        "accent": "#38BDF8",
        "accent2": "#818CF8",
        "green": "#10B981",
        "pill_bg": "#152033",
        "pill_border": "#24344D",
        "grid": "#1E293B",
        "dot": "#334155",
        "bar_zero": "#1E293B",
        "star_bg": "#152033",
        "star_text": "#E2E8F0",
        "pulse_stroke": "#E0F2FE",
        "glow_opacity": "0.14",
    },
    "light": {
        "bg0": "#FFFFFF",
        "bg1": "#F8FAFC",
        "tile": "#F8FAFC",
        "tile_alt": "#F1F5F9",
        "border": "#CBD5E1",
        "border_hi": "#94A3B8",
        "text": "#0F172A",
        "sub": "#475569",
        "muted": "#64748B",
        "accent": "#0284C7",
        "accent2": "#4F46E5",
        "green": "#059669",
        "pill_bg": "#EFF6FF",
        "pill_border": "#BFDBFE",
        "grid": "#E2E8F0",
        "dot": "#CBD5E1",
        "bar_zero": "#E2E8F0",
        "star_bg": "#F1F5F9",
        "star_text": "#1E293B",
        "pulse_stroke": "#0284C7",
        "glow_opacity": "0.09",
    },
}

FONT_SANS = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"
FONT_MONO = "ui-monospace, SFMono-Regular, 'SF Mono', Menlo, Consolas, monospace"


def esc(value: Any) -> str:
    return html.escape(str(value), quote=True)


def fmt_count(num: int) -> str:
    if num >= 1000:
        return f"{num / 1000:.1f}k"
    return f"{num:,}"


def fetch_graphql_data(token: str) -> dict[str, Any]:
    payload = json.dumps(
        {"query": GRAPHQL_QUERY, "variables": {"login": USERNAME}}
    ).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": f"{USERNAME}-profile-telemetry",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        body = err.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"GitHub GraphQL HTTP {err.code}: {body[:400]}") from err
    if "errors" in data:
        raise RuntimeError(f"GitHub GraphQL errors: {data['errors']}")
    return data


def compute_metrics(raw: dict[str, Any]) -> dict[str, Any]:
    user = raw.get("data", {}).get("user") or {}
    followers = (user.get("followers") or {}).get("totalCount", 0)

    cc = user.get("contributionsCollection") or {}
    cal = cc.get("contributionCalendar") or {}
    total_contributions = cal.get("totalContributions", 0)
    commits = cc.get("totalCommitContributions", 0)
    prs = cc.get("totalPullRequestContributions", 0)
    issues = cc.get("totalIssueContributions", 0)

    weeks = cal.get("weeks") or []
    all_days: list[dict[str, Any]] = []
    weekly_totals: list[int] = []
    for w in weeks:
        days = w.get("contributionDays") or []
        all_days.extend(days)
        weekly_totals.append(sum(int(d.get("contributionCount", 0)) for d in days))

    recent_30d = sum(int(d.get("contributionCount", 0)) for d in all_days[-30:])
    weekly_16 = weekly_totals[-16:] if weekly_totals else [0] * 16
    if len(weekly_16) < 16:
        weekly_16 = [0] * (16 - len(weekly_16)) + weekly_16
    peak_week = max(weekly_16) if weekly_16 else 0

    pr_conn = user.get("pullRequests") or {}
    merged_pr_total = pr_conn.get("totalCount", 0)
    seen_urls: set[str] = set()
    external_merged_prs: list[dict[str, Any]] = []
    for node in pr_conn.get("nodes") or []:
        if not node:
            continue
        repo = node.get("repository") or {}
        if repo.get("isPrivate"):
            continue
        owner_login = ((repo.get("owner") or {}).get("login") or "").lower()
        if owner_login == USERNAME.lower():
            continue
        url = node.get("url") or ""
        if not url or url in seen_urls:
            continue
        seen_urls.add(url)
        external_merged_prs.append(
            {
                "repo": repo.get("nameWithOwner", ""),
                "stars": int(repo.get("stargazerCount") or 0),
                "number": int(node.get("number") or 0),
                "title": (node.get("title") or "").strip(),
                "url": url,
                "mergedAt": (node.get("mergedAt") or "")[:10],
            }
        )
    external_merged_prs.sort(key=lambda item: item["mergedAt"], reverse=True)
    unique_external_repos = len({p["repo"] for p in external_merged_prs})

    repos_nodes = (user.get("repositories") or {}).get("nodes") or []
    repo_map: dict[str, dict[str, Any]] = {}
    total_stars = 0
    lang_sizes: dict[str, int] = {}
    lang_colors: dict[str, str] = {}

    for r in repos_nodes:
        if not r:
            continue
        name = r.get("name") or ""
        repo_map[name.lower()] = r
        total_stars += int(r.get("stargazerCount") or 0)
        edges = (r.get("languages") or {}).get("edges") or []
        for edge in edges:
            size = int(edge.get("size") or 0)
            lnode = edge.get("node") or {}
            lname = lnode.get("name") or ""
            lcolor = lnode.get("color") or DEFAULT_LANG_COLORS.get(lname, "#94A3B8")
            if not lname or size <= 0 or lname in EXCLUDED_LANGS:
                continue
            lang_sizes[lname] = lang_sizes.get(lname, 0) + size
            lang_colors[lname] = lcolor

    sorted_langs = sorted(lang_sizes.items(), key=lambda kv: kv[1], reverse=True)[:5]
    top_total = sum(sz for _, sz in sorted_langs) or 1
    languages: list[dict[str, Any]] = []
    running_pct = 0.0
    for idx, (lname, sz) in enumerate(sorted_langs):
        if idx == len(sorted_langs) - 1:
            pct = round(max(0.0, 100.0 - running_pct), 1)
        else:
            pct = round((sz / top_total) * 100.0, 1)
            running_pct += pct
        languages.append(
            {
                "name": lname,
                "pct": pct,
                "color": lang_colors.get(lname, "#94A3B8"),
            }
        )

    synced_date = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")

    return {
        "followers": followers,
        "total_contributions": total_contributions,
        "commits": commits,
        "prs": prs,
        "issues": issues,
        "merged_pr_total": merged_pr_total,
        "unique_external_repos": unique_external_repos,
        "external_merged_prs": external_merged_prs,
        "total_stars": total_stars,
        "recent_30d": recent_30d,
        "weekly_16": weekly_16,
        "peak_week": peak_week,
        "languages": languages,
        "repo_map": repo_map,
        "synced_date": synced_date,
    }


def render_hero_svg(mode: str) -> str:
    t = THEMES[mode]
    uid = f"hero_{mode}"
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="850" height="220" viewBox="0 0 850 220" role="img" aria-label="Faraz Golshahi — Senior Software Engineer &amp; Distributed Systems Architect">
  <defs>
    <linearGradient id="{uid}_bg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{t['bg0']}"/>
      <stop offset="100%" stop-color="{t['bg1']}"/>
    </linearGradient>
    <radialGradient id="{uid}_glow" cx="82%" cy="18%" r="55%">
      <stop offset="0%" stop-color="{t['accent']}" stop-opacity="{t['glow_opacity']}"/>
      <stop offset="60%" stop-color="{t['accent2']}" stop-opacity="0.04"/>
      <stop offset="100%" stop-color="{t['bg0']}" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="{uid}_wave_area" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="{t['accent']}" stop-opacity="0.26"/>
      <stop offset="100%" stop-color="{t['accent']}" stop-opacity="0.0"/>
    </linearGradient>
    <linearGradient id="{uid}_wave_stroke" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{t['accent2']}"/>
      <stop offset="50%" stop-color="{t['accent']}"/>
      <stop offset="100%" stop-color="{t['green']}"/>
    </linearGradient>
    <linearGradient id="{uid}_top_edge" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{t['border']}" stop-opacity="0"/>
      <stop offset="30%" stop-color="{t['accent']}" stop-opacity="0.55"/>
      <stop offset="70%" stop-color="{t['accent2']}" stop-opacity="0.55"/>
      <stop offset="100%" stop-color="{t['border']}" stop-opacity="0"/>
    </linearGradient>
    <pattern id="{uid}_dots" width="22" height="22" patternUnits="userSpaceOnUse">
      <circle cx="2" cy="2" r="0.9" fill="{t['dot']}" opacity="0.32"/>
    </pattern>
    <clipPath id="{uid}_frame_clip">
      <rect x="1" y="1" width="848" height="218" rx="16"/>
    </clipPath>
    <style><![CDATA[
      .sans {{ font-family: {FONT_SANS}; }}
      .mono {{ font-family: {FONT_MONO}; }}
      .ping {{
        transform-box: fill-box;
        transform-origin: center;
        animation: {uid}_ping 2.4s cubic-bezier(0, 0, 0.2, 1) infinite;
      }}
      .signal-pulse {{
        stroke-dasharray: 46 390;
        stroke-dashoffset: 436;
        animation: {uid}_flow 3.4s linear infinite;
      }}
      .node-a {{ animation: {uid}_pulse 2.6s ease-in-out infinite; }}
      .node-b {{ animation: {uid}_pulse 2.6s ease-in-out 0.85s infinite; }}
      .node-c {{ animation: {uid}_pulse 2.6s ease-in-out 1.7s infinite; }}
      @keyframes {uid}_ping {{
        0% {{ transform: scale(1); opacity: 0.75; }}
        75%, 100% {{ transform: scale(2.8); opacity: 0; }}
      }}
      @keyframes {uid}_flow {{
        0% {{ stroke-dashoffset: 436; }}
        100% {{ stroke-dashoffset: 0; }}
      }}
      @keyframes {uid}_pulse {{
        0%, 100% {{ opacity: 0.45; }}
        50% {{ opacity: 1; }}
      }}
    ]]></style>
  </defs>

  <g clip-path="url(#{uid}_frame_clip)">
    <rect x="1" y="1" width="848" height="218" rx="16" fill="url(#{uid}_bg)"/>
    <rect x="1" y="1" width="848" height="218" fill="url(#{uid}_dots)"/>
    <rect x="1" y="1" width="848" height="218" fill="url(#{uid}_glow)"/>
    <line x1="24" y1="1.5" x2="826" y2="1.5" stroke="url(#{uid}_top_edge)" stroke-width="1.5"/>
  </g>
  <rect x="1" y="1" width="848" height="218" rx="16" fill="none" stroke="{t['border']}" stroke-width="1.2"/>

  <!-- Left Identity Column -->
  <g>
    <rect x="36" y="32" width="224" height="24" rx="12" fill="{t['pill_bg']}" stroke="{t['pill_border']}" stroke-width="1"/>
    <circle cx="51" cy="44" r="3.5" fill="{t['green']}" class="ping"/>
    <circle cx="51" cy="44" r="3.5" fill="{t['green']}"/>
    <text x="64" y="47.5" class="mono" font-size="10" font-weight="600" letter-spacing="1.0" fill="{t['text']}">SYSTEMS ONLINE · ASA CO.</text>

    <text x="36" y="102" class="sans" font-size="36" font-weight="700" letter-spacing="-0.8" fill="{t['text']}">Faraz Golshahi</text>
    <text x="36" y="131" class="sans" font-size="14" font-weight="500" fill="{t['sub']}">Senior Software Engineer · Distributed Systems Architect</text>

    <!-- Focus Micro-Pills -->
    <g transform="translate(36, 158)">
      <rect x="0" y="0" width="108" height="26" rx="7" fill="{t['tile']}" stroke="{t['border']}" stroke-width="1"/>
      <text x="54" y="16.5" text-anchor="middle" class="mono" font-size="10.5" font-weight="500" fill="{t['text']}">HFT Backends</text>

      <rect x="116" y="0" width="132" height="26" rx="7" fill="{t['tile']}" stroke="{t['border']}" stroke-width="1"/>
      <text x="182" y="16.5" text-anchor="middle" class="mono" font-size="10.5" font-weight="500" fill="{t['text']}">Cloud-Native K8s</text>

      <rect x="256" y="0" width="104" height="26" rx="7" fill="{t['tile']}" stroke="{t['border']}" stroke-width="1"/>
      <text x="308" y="16.5" text-anchor="middle" class="mono" font-size="10.5" font-weight="500" fill="{t['text']}">Open-Source</text>
    </g>
  </g>

  <!-- Right Distributed Telemetry Monitor -->
  <g>
    <rect x="506" y="24" width="312" height="172" rx="12" fill="{t['tile']}" stroke="{t['border']}" stroke-width="1"/>

    <!-- Monitor Header -->
    <text x="520" y="43" class="mono" font-size="9" font-weight="600" letter-spacing="0.9" fill="{t['muted']}">DISTRIBUTED TELEMETRY</text>
    <text x="804" y="43" text-anchor="end" class="mono" font-size="9" font-weight="600" fill="{t['accent']}">FIFO · P99 &lt; 2ms</text>
    <line x1="507" y1="53" x2="817" y2="53" stroke="{t['border']}" stroke-width="1"/>

    <!-- Oscilloscope Precision Grid -->
    <g stroke="{t['grid']}" stroke-width="0.8" opacity="0.65">
      <line x1="520" y1="80" x2="804" y2="80"/>
      <line x1="520" y1="108" x2="804" y2="108"/>
      <line x1="520" y1="136" x2="804" y2="136"/>
      <line x1="567" y1="60" x2="567" y2="156"/>
      <line x1="615" y1="60" x2="615" y2="156"/>
      <line x1="662" y1="60" x2="662" y2="156"/>
      <line x1="710" y1="60" x2="710" y2="156"/>
      <line x1="757" y1="60" x2="757" y2="156"/>
    </g>

    <!-- Area Fill Under Primary Signal -->
    <path d="M 520 132 C 542 132, 552 114, 570 108 C 588 102, 594 82, 615 84 C 636 86, 646 122, 668 118 C 690 114, 698 72, 720 74 C 742 76, 750 106, 770 96 C 785 89, 793 80, 804 78 L 804 156 L 520 156 Z"
          fill="url(#{uid}_wave_area)"/>

    <!-- Ghost Echo Curve -->
    <path d="M 520 138 C 548 134, 560 120, 582 118 C 606 116, 616 96, 640 100 C 664 104, 676 128, 700 120 C 724 112, 738 86, 762 94 C 780 100, 792 92, 804 88"
          fill="none" stroke="{t['accent2']}" stroke-width="1.4" opacity="0.38" stroke-linecap="round"/>

    <!-- Primary Signal Curve -->
    <path d="M 520 132 C 542 132, 552 114, 570 108 C 588 102, 594 82, 615 84 C 636 86, 646 122, 668 118 C 690 114, 698 72, 720 74 C 742 76, 750 106, 770 96 C 785 89, 793 80, 804 78"
          fill="none" stroke="url(#{uid}_wave_stroke)" stroke-width="2.1" stroke-linecap="round"/>

    <!-- Animated Signal Packet -->
    <path d="M 520 132 C 542 132, 552 114, 570 108 C 588 102, 594 82, 615 84 C 636 86, 646 122, 668 118 C 690 114, 698 72, 720 74 C 742 76, 750 106, 770 96 C 785 89, 793 80, 804 78"
          fill="none" stroke="{t['pulse_stroke']}" stroke-width="2.6" stroke-linecap="round" class="signal-pulse"/>

    <!-- Distributed Cluster Nodes -->
    <g>
      <circle cx="615" cy="84" r="6" fill="{t['accent']}" opacity="0.2" class="node-a"/>
      <circle cx="615" cy="84" r="3" fill="{t['accent']}" stroke="{t['tile']}" stroke-width="1.2"/>

      <circle cx="720" cy="74" r="6.5" fill="{t['accent']}" opacity="0.22" class="node-b"/>
      <circle cx="720" cy="74" r="3.2" fill="{t['accent']}" stroke="{t['tile']}" stroke-width="1.2"/>

      <circle cx="770" cy="96" r="6" fill="{t['green']}" opacity="0.22" class="node-c"/>
      <circle cx="770" cy="96" r="3" fill="{t['green']}" stroke="{t['tile']}" stroke-width="1.2"/>
    </g>

    <!-- Monitor Footer Strip -->
    <line x1="507" y1="164" x2="817" y2="164" stroke="{t['border']}" stroke-width="1"/>
    <g class="mono" font-size="8.5" font-weight="600" fill="{t['sub']}">
      <circle cx="524" cy="180" r="2.5" fill="{t['accent']}"/>
      <text x="532" y="183">EVENT-LOOP</text>

      <circle cx="618" cy="180" r="2.5" fill="{t['accent2']}"/>
      <text x="626" y="183">K8S-GITOPS</text>

      <circle cx="718" cy="180" r="2.5" fill="{t['green']}"/>
      <text x="726" y="183">ZERO-LOSS</text>
    </g>
  </g>
</svg>
'''


def render_telemetry_svg(metrics: dict[str, Any], mode: str) -> str:
    t = THEMES[mode]
    uid = f"tel_{mode}"

    kpis = [
        (
            "CONTRIBUTIONS (1Y)",
            fmt_count(metrics["total_contributions"]),
            f"{metrics['commits']} commits · {metrics['prs']} PRs",
        ),
        (
            "MERGED PULL REQUESTS",
            fmt_count(metrics["merged_pr_total"]),
            f"{metrics['unique_external_repos']} external OSS repos",
        ),
        (
            "COMMUNITY REACH",
            fmt_count(metrics["followers"]),
            f"followers · {metrics['total_stars']} ★ earned",
        ),
        (
            "30-DAY VELOCITY",
            fmt_count(metrics["recent_30d"]),
            f"peak {metrics['peak_week']} / week",
        ),
    ]

    kpi_svg_parts: list[str] = []
    tile_w = 191
    tile_gap = 10
    start_x = 28
    for idx, (label, val, sub) in enumerate(kpis):
        tx = start_x + idx * (tile_w + tile_gap)
        kpi_svg_parts.append(
            f'''    <g transform="translate({tx}, 48)">
      <rect x="0" y="0" width="{tile_w}" height="72" rx="10" fill="{t['tile']}" stroke="{t['border']}" stroke-width="1"/>
      <text x="14" y="20" class="mono" font-size="9" font-weight="600" letter-spacing="0.8" fill="{t['muted']}">{esc(label)}</text>
      <text x="14" y="47" class="sans" font-size="23" font-weight="700" letter-spacing="-0.5" fill="{t['text']}">{esc(val)}</text>
      <text x="14" y="63" class="sans" font-size="10.5" font-weight="500" fill="{t['sub']}">{esc(sub)}</text>
    </g>'''
        )

    # Language stacked bar + legend
    bar_x = 44.0
    bar_w = 400.0
    langs = metrics["languages"] or [{"name": "TypeScript", "pct": 100.0, "color": "#3178C6"}]
    seg_parts: list[str] = []
    cursor = bar_x
    for idx, lang in enumerate(langs):
        seg_w = (bar_w * (lang["pct"] / 100.0)) if idx < len(langs) - 1 else max(0.0, (bar_x + bar_w) - cursor)
        draw_w = max(0.0, seg_w - (1.5 if idx < len(langs) - 1 else 0.0))
        seg_parts.append(
            f'      <rect x="{cursor:.2f}" y="165" width="{draw_w:.2f}" height="10" fill="{esc(lang["color"])}"/>'
        )
        cursor += seg_w

    legend_parts: list[str] = []
    col_xs = [44, 180, 316]
    row_ys = [199, 224]
    for idx, lang in enumerate(langs[:6]):
        cx = col_xs[idx % 3]
        ry = row_ys[idx // 3]
        legend_parts.append(
            f'''      <circle cx="{cx + 4}" cy="{ry - 3.5}" r="4" fill="{esc(lang['color'])}"/>
      <text x="{cx + 14}" y="{ry}" class="sans" font-size="11.5" font-weight="600" fill="{t['text']}">{esc(lang['name'])} <tspan class="mono" font-size="10.5" font-weight="500" fill="{t['muted']}">{lang['pct']:.1f}%</tspan></text>'''
        )

    # 16-week activity pulse bars
    weekly = metrics["weekly_16"]
    peak = max(weekly) if weekly else 0
    bar_base_y = 222
    max_bar_h = 54
    pulse_parts: list[str] = []
    for idx, count in enumerate(weekly):
        bx = 490 + idx * 20
        if count <= 0 or peak <= 0:
            bh = 4
            by = bar_base_y - bh
            fill = t["bar_zero"]
            opacity = "0.75"
        else:
            bh = max(7, int(round((count / peak) * max_bar_h)))
            by = bar_base_y - bh
            fill = f"url(#{uid}_bar_peak)" if count == peak else f"url(#{uid}_bar_grad)"
            opacity = "1"
        pulse_parts.append(
            f'      <rect x="{bx}" y="{by}" width="14" height="{bh}" rx="3.5" fill="{fill}" opacity="{opacity}"/>'
        )

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="850" height="268" viewBox="0 0 850 268" role="img" aria-label="Live GitHub Telemetry Dashboard for Faraz Golshahi">
  <defs>
    <linearGradient id="{uid}_bg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{t['bg0']}"/>
      <stop offset="100%" stop-color="{t['bg1']}"/>
    </linearGradient>
    <linearGradient id="{uid}_bar_grad" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="{t['accent']}"/>
      <stop offset="100%" stop-color="{t['accent2']}"/>
    </linearGradient>
    <linearGradient id="{uid}_bar_peak" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="{t['green']}"/>
      <stop offset="100%" stop-color="{t['accent']}"/>
    </linearGradient>
    <clipPath id="{uid}_lang_clip">
      <rect x="44" y="165" width="400" height="10" rx="5"/>
    </clipPath>
    <style><![CDATA[
      .sans {{ font-family: {FONT_SANS}; }}
      .mono {{ font-family: {FONT_MONO}; }}
      .ping {{
        transform-box: fill-box;
        transform-origin: center;
        animation: {uid}_ping 2.6s cubic-bezier(0, 0, 0.2, 1) infinite;
      }}
      @keyframes {uid}_ping {{
        0% {{ transform: scale(1); opacity: 0.7; }}
        75%, 100% {{ transform: scale(2.6); opacity: 0; }}
      }}
    ]]></style>
  </defs>

  <rect x="1" y="1" width="848" height="266" rx="16" fill="url(#{uid}_bg)" stroke="{t['border']}" stroke-width="1.2"/>

  <!-- Header Strip -->
  <circle cx="34" cy="27" r="3.5" fill="{t['green']}" class="ping"/>
  <circle cx="34" cy="27" r="3.5" fill="{t['green']}"/>
  <text x="46" y="30.5" class="mono" font-size="11" font-weight="700" letter-spacing="1.2" fill="{t['text']}">LIVE GITHUB TELEMETRY</text>
  <text x="822" y="30.5" text-anchor="end" class="mono" font-size="9.5" font-weight="500" fill="{t['muted']}">SYNCED {esc(metrics['synced_date'])} UTC · AUTO-UPDATED</text>

  <!-- Row 1: KPI Tiles -->
  <g>
{chr(10).join(kpi_svg_parts)}
  </g>

  <!-- Row 2 Left: Language Footprint -->
  <g>
    <rect x="28" y="132" width="432" height="114" rx="12" fill="{t['tile']}" stroke="{t['border']}" stroke-width="1"/>
    <text x="44" y="153" class="mono" font-size="9.5" font-weight="600" letter-spacing="0.9" fill="{t['muted']}">LANGUAGE FOOTPRINT</text>
    <text x="444" y="153" text-anchor="end" class="mono" font-size="9" font-weight="500" fill="{t['muted']}">OWNED PUBLIC REPOS</text>
    <rect x="44" y="165" width="400" height="10" rx="5" fill="{t['bar_zero']}"/>
    <g clip-path="url(#{uid}_lang_clip)">
{chr(10).join(seg_parts)}
    </g>
    <g>
{chr(10).join(legend_parts)}
    </g>
  </g>

  <!-- Row 2 Right: 16-Week Activity Pulse -->
  <g>
    <rect x="472" y="132" width="350" height="114" rx="12" fill="{t['tile']}" stroke="{t['border']}" stroke-width="1"/>
    <text x="488" y="153" class="mono" font-size="9.5" font-weight="600" letter-spacing="0.9" fill="{t['muted']}">16-WEEK ACTIVITY PULSE</text>
    <text x="806" y="153" text-anchor="end" class="mono" font-size="9" font-weight="600" fill="{t['accent']}">PEAK {peak}/WK</text>

    <line x1="488" y1="194" x2="806" y2="194" stroke="{t['grid']}" stroke-width="0.8" stroke-dasharray="2 3"/>
    <line x1="488" y1="222.5" x2="806" y2="222.5" stroke="{t['border']}" stroke-width="1"/>

    <g>
{chr(10).join(pulse_parts)}
    </g>

    <text x="490" y="237" class="mono" font-size="8.5" font-weight="500" fill="{t['muted']}">16W AGO</text>
    <text x="804" y="237" text-anchor="end" class="mono" font-size="8.5" font-weight="500" fill="{t['muted']}">THIS WEEK</text>
  </g>
</svg>
'''


def render_project_card_svg(
    project: dict[str, Any],
    repo_data: dict[str, Any] | None,
    mode: str,
) -> str:
    t = THEMES[mode]
    slug = project["slug"].replace("-", "_")
    uid = f"proj_{slug}_{mode}"

    repo_name = project["repo"]
    stars = int((repo_data or {}).get("stargazerCount") or 0)
    pl = (repo_data or {}).get("primaryLanguage") or {}
    lang_name = pl.get("name") or project["fallback_lang"][0]
    lang_color = pl.get("color") or project["fallback_lang"][1]

    desc_lines = textwrap.wrap(project["description"], width=50)[:2]
    if len(desc_lines) < 2:
        desc_lines.append("")

    # Build compact tag pills dynamically to the right of language name
    tag_x = 36 + int(len(lang_name) * 6.8) + 18
    tag_parts: list[str] = []
    for tag in project["tags"][:3]:
        tw = max(42, int(len(tag) * 6.4) + 16)
        if tag_x + tw > 368:
            break
        tag_parts.append(
            f'''    <rect x="{tag_x}" y="106" width="{tw}" height="18" rx="5" fill="{t['pill_bg']}" stroke="{t['pill_border']}" stroke-width="0.8"/>
    <text x="{tag_x + tw / 2:.1f}" y="118.2" text-anchor="middle" class="mono" font-size="9" font-weight="500" fill="{t['sub']}">{esc(tag)}</text>'''
        )
        tag_x += tw + 6

    star_label = f"★ {fmt_count(stars)}"
    star_w = max(54, int(len(star_label) * 7.2) + 18)
    star_x = 395 - star_w

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="415" height="138" viewBox="0 0 415 138" role="img" aria-label="{esc(repo_name)} project card">
  <defs>
    <linearGradient id="{uid}_bg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{t['bg0']}"/>
      <stop offset="100%" stop-color="{t['bg1']}"/>
    </linearGradient>
    <linearGradient id="{uid}_top" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{esc(lang_color)}"/>
      <stop offset="100%" stop-color="{t['accent']}"/>
    </linearGradient>
    <clipPath id="{uid}_clip">
      <rect x="1" y="1" width="413" height="136" rx="14"/>
    </clipPath>
    <style><![CDATA[
      .sans {{ font-family: {FONT_SANS}; }}
      .mono {{ font-family: {FONT_MONO}; }}
    ]]></style>
  </defs>

  <g clip-path="url(#{uid}_clip)">
    <rect x="1" y="1" width="413" height="136" rx="14" fill="url(#{uid}_bg)"/>
    <rect x="1" y="1" width="413" height="3.2" fill="url(#{uid}_top)"/>
  </g>
  <rect x="1" y="1" width="413" height="136" rx="14" fill="none" stroke="{t['border']}" stroke-width="1.2"/>

  <!-- Repo Glyph + Title -->
  <g transform="translate(20, 21)" fill="none" stroke="{t['muted']}" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round">
    <path d="M2.5 2.5h9a1.5 1.5 0 0 1 1.5 1.5v8.5a1 1 0 0 1-1 1H3.5a2 2 0 0 1-2-2V4a1.5 1.5 0 0 1 1-1.5z"/>
    <path d="M5 2.5v11"/>
  </g>
  <text x="41" y="33" class="sans" font-size="15.5" font-weight="700" letter-spacing="-0.3" fill="{t['text']}">{esc(repo_name)}</text>

  <!-- Live Star Pill -->
  <rect x="{star_x}" y="18" width="{star_w}" height="22" rx="11" fill="{t['star_bg']}" stroke="{t['border']}" stroke-width="1"/>
  <text x="{star_x + star_w / 2:.1f}" y="32.5" text-anchor="middle" class="mono" font-size="10.5" font-weight="600" fill="{t['star_text']}">{esc(star_label)}</text>

  <!-- Description (2 lines max) -->
  <text x="20" y="61" class="sans" font-size="12" font-weight="400" fill="{t['sub']}">{esc(desc_lines[0])}</text>
  <text x="20" y="79" class="sans" font-size="12" font-weight="400" fill="{t['sub']}">{esc(desc_lines[1])}</text>

  <!-- Footer Metadata Strip -->
  <line x1="20" y1="96" x2="395" y2="96" stroke="{t['border']}" stroke-width="0.9"/>
  <circle cx="25" cy="115" r="4" fill="{esc(lang_color)}"/>
  <text x="35" y="118.5" class="sans" font-size="11" font-weight="600" fill="{t['text']}">{esc(lang_name)}</text>

  <g>
{chr(10).join(tag_parts)}
  </g>

  <text x="395" y="119" text-anchor="end" class="sans" font-size="13" font-weight="600" fill="{t['muted']}">↗</text>
</svg>
'''


def render_footer_svg(mode: str) -> str:
    t = THEMES[mode]
    uid = f"ftr_{mode}"
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="850" height="36" viewBox="0 0 850 36" role="img" aria-label="Automated Telemetry Footer">
  <defs>
    <linearGradient id="{uid}_line" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{t['border']}" stop-opacity="0"/>
      <stop offset="20%" stop-color="{t['border']}" stop-opacity="0.9"/>
      <stop offset="50%" stop-color="{t['accent']}" stop-opacity="0.55"/>
      <stop offset="80%" stop-color="{t['border']}" stop-opacity="0.9"/>
      <stop offset="100%" stop-color="{t['border']}" stop-opacity="0"/>
    </linearGradient>
    <style><![CDATA[
      .mono {{ font-family: {FONT_MONO}; }}
    ]]></style>
  </defs>
  <line x1="20" y1="7" x2="830" y2="7" stroke="url(#{uid}_line)" stroke-width="1"/>
  <text x="425" y="26" text-anchor="middle" class="mono" font-size="9.5" font-weight="500" letter-spacing="1.4" fill="{t['muted']}">AUTOMATED TELEMETRY ENGINE · DARK &amp; LIGHT ADAPTIVE · FARAZ GOLSHAHI</text>
</svg>
'''


def build_oss_table(external_prs: list[dict[str, Any]]) -> str:
    rows = [
        "| Repository | Pull Request | Stars | Merged |",
        "|:---|:---|---:|:---:|",
    ]
    top_prs = external_prs[:6]
    if not top_prs:
        rows.append("| — | *Syncing recent open-source contributions...* | — | — |")
    else:
        for pr in top_prs:
            repo = pr["repo"]
            title = pr["title"].replace("|", "\\|")
            if len(title) > 66:
                title = title[:65].rstrip() + "…"
            stars = fmt_count(pr["stars"])
            merged = pr["mergedAt"] or "—"
            rows.append(
                f"| [`{repo}`](https://github.com/{repo}) | [#{pr['number']} {title}]({pr['url']}) | {stars} ★ | `{merged}` |"
            )
    return "\n".join(rows)


def update_readme_oss(external_prs: list[dict[str, Any]]) -> None:
    if not README_PATH.exists():
        return
    content = README_PATH.read_text(encoding="utf-8")
    table = build_oss_table(external_prs)
    replacement = f"<!-- OSS_START -->\n\n{table}\n\n<!-- OSS_END -->"
    pattern = re.compile(r"<!-- OSS_START -->.*?<!-- OSS_END -->", re.DOTALL)
    if not pattern.search(content):
        raise RuntimeError("README.md is missing <!-- OSS_START --> / <!-- OSS_END --> markers.")
    updated = pattern.sub(lambda _: replacement, content, count=1)
    README_PATH.write_text(updated, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate live GitHub profile telemetry SVGs.")
    parser.add_argument("--print-query", action="store_true", help="Print GraphQL query and exit.")
    parser.add_argument("--input", type=Path, help="Read GraphQL JSON response from a local file.")
    args = parser.parse_args()

    if args.print_query:
        print(GRAPHQL_QUERY)
        return 0

    if args.input:
        raw = json.loads(args.input.read_text(encoding="utf-8"))
    else:
        token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
        if not token:
            print("Error: GITHUB_TOKEN environment variable is required when --input is not provided.", file=sys.stderr)
            return 1
        raw = fetch_graphql_data(token)

    metrics = compute_metrics(raw)
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)

    for mode in ("dark", "light"):
        (ASSETS_DIR / f"hero-{mode}.svg").write_text(render_hero_svg(mode), encoding="utf-8")
        (ASSETS_DIR / f"telemetry-{mode}.svg").write_text(
            render_telemetry_svg(metrics, mode), encoding="utf-8"
        )
        (ASSETS_DIR / f"footer-{mode}.svg").write_text(render_footer_svg(mode), encoding="utf-8")
        for proj in FEATURED_PROJECTS:
            repo_data = metrics["repo_map"].get(proj["repo"].lower())
            svg = render_project_card_svg(proj, repo_data, mode)
            (ASSETS_DIR / f"project-{proj['slug']}-{mode}.svg").write_text(svg, encoding="utf-8")

    update_readme_oss(metrics["external_merged_prs"])
    print(f"Generated {len(list(ASSETS_DIR.glob('*.svg')))} SVG assets and synced README OSS feed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
