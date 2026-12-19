import html
import json
import os
import urllib.request
from collections import Counter
from datetime import datetime

USERNAME = os.environ.get("GITHUB_USERNAME", "Cruazz")
TOKEN = os.environ["GITHUB_TOKEN"]
YEAR = int(os.environ.get("WRAPPED_YEAR", "2026"))

QUERY = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
            weekday
          }
        }
      }
    }
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      nodes {
        stargazerCount
        languages(first: 5, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node { name color }
          }
        }
      }
    }
  }
}
"""

def fetch_data():
    payload = json.dumps({
        "query": QUERY,
        "variables": {
            "login": USERNAME,
            "from": f"{YEAR}-01-01T00:00:00Z",
            "to": f"{YEAR}-12-31T23:59:59Z",
        },
    }).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"bearer {TOKEN}",
            "Content-Type": "application/json",
            "User-Agent": "cruazz-wrapped-generator",
        },
    )
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read().decode("utf-8"))["data"]["user"]

def compute_stats(user):
    cal = user["contributionsCollection"]["contributionCalendar"]
    total = cal["totalContributions"]
    days = [d for w in cal["weeks"] for d in w["contributionDays"]]
    days.sort(key=lambda d: d["date"])

    # Streaks
    longest = 0
    current = 0
    run = 0
    for d in days:
        if d["contributionCount"] > 0:
            run += 1
            longest = max(longest, run)
        else:
            run = 0
    for d in reversed(days):
        if d["contributionCount"] > 0:
            current += 1
        else:
            if current > 0:
                break

    # Monthly & weekday totals
    months = [0] * 12
    weekdays = Counter()
    weekday_names = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
    month_names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
                   "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

    for d in days:
        c = d["contributionCount"]
        m = int(d["date"][5:7]) - 1
        months[m] += c
        weekdays[weekday_names[d["weekday"]]] += c

    best_month_idx = max(range(12), key=lambda i: months[i])
    best_month = month_names[best_month_idx] if months[best_month_idx] > 0 else "—"
    best_month_val = months[best_month_idx]
    best_day, best_day_val = (weekdays.most_common(1)[0] if weekdays and total > 0 else ("—", 0))

    # Stars & languages
    repos = user["repositories"]["nodes"]
    stars = sum(r["stargazerCount"] for r in repos)
    lang_sizes = Counter()
    for r in repos:
        for edge in r["languages"]["edges"]:
            lang_sizes[edge["node"]["name"]] += edge["size"]

    total_bytes = sum(lang_sizes.values()) or 1
    top_langs = [(name, size / total_bytes) for name, size in lang_sizes.most_common(4)]

    return {
        "total": total,
        "longest": longest,
        "current": current,
        "months": months,
        "month_names": month_names,
        "best_month_idx": best_month_idx,
        "best_month": best_month,
        "best_month_val": best_month_val,
        "best_day": best_day,
        "best_day_val": best_day_val,
        "stars": stars,
        "top_langs": top_langs,
    }

def render_svg(s):
    W, H = 900, 520
    # Palette tuned to match Cruazz's twilight mountain hero
    BG = "#101119"
    INK = "#14151E"
    PAPER = "#F2EEE7"
    GOLD = "#E8B87D"
    SKY = "#86A8C8"
    CORAL = "#D98570"
    SAGE = "#89B09A"
    MUTED_LIGHT = "#9B9AA8"
    SUB_DARK = "#5A5A66"

    # Build 12-month minimal bar chart inside Card 1
    max_m = max(s["months"]) or 1
    bars_svg = []
    bar_x0, bar_y_base, max_h = 56, 326, 62
    for i, val in enumerate(s["months"]):
        bh = max(4, int((val / max_m) * max_h)) if val > 0 else 4
        x = bar_x0 + i * 40
        y = bar_y_base - bh
        color = "#C8873D" if i == s["best_month_idx"] and val > 0 else "#14151E"
        opacity = "1" if i == s["best_month_idx"] and val > 0 else ("0.22" if val > 0 else "0.08")
        bars_svg.append(
            f'<rect x="{x}" y="{y}" width="26" height="{bh}" rx="3" fill="{color}" fill-opacity="{opacity}"/>'
        )
        bars_svg.append(
            f'<text x="{x + 13}" y="{bar_y_base + 16}" text-anchor="middle" '
            f'fill="{SUB_DARK}" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="10">'
            f'{s["month_names"][i][0]}</text>'
        )

    # Stacked top languages bar
    lang_colors = [GOLD, SKY, SAGE, CORAL]
    bar_total_w = 828
    lx = 36
    lang_rects = []
    lang_legend = []
    if s["top_langs"]:
        for idx, (name, frac) in enumerate(s["top_langs"]):
            w = max(8, int(bar_total_w * frac))
            if idx == len(s["top_langs"]) - 1:
                w = max(8, (36 + bar_total_w) - lx)
            c = lang_colors[idx % len(lang_colors)]
            lang_rects.append(f'<rect x="{lx}" y="476" width="{w}" height="10" fill="{c}"/>')
            lx += w
            pct = round(frac * 100)
            leg_x = 36 + idx * 175
            lang_legend.append(
                f'<circle cx="{leg_x + 4}" cy="500" r="4" fill="{c}"/>'
                f'<text x="{leg_x + 14}" y="504" fill="#D6D3DC" '
                f'font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="11">'
                f'{html.escape(name)} {pct}%</text>'
            )
    else:
        lang_rects.append(f'<rect x="36" y="476" width="{bar_total_w}" height="10" fill="#2A2B36"/>')
        lang_legend.append(
            '<text x="36" y="504" fill="#9B9AA8" font-family="ui-monospace, monospace" font-size="11">'
            'No public language data yet</text>'
        )

    svg = f'''<svg width="{W}" height="{H}" viewBox="0 0 {W} {H}" fill="none" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <clipPath id="lang-clip">
      <rect x="36" y="476" width="{bar_total_w}" height="10" rx="5"/>
    </clipPath>
  </defs>

  <!-- Base canvas -->
  <rect width="{W}" height="{H}" rx="16" fill="{BG}"/>
  <rect x="0.5" y="0.5" width="{W-1}" height="{H-1}" rx="15.5" stroke="#F2EEE7" stroke-opacity="0.1"/>

  <!-- Subtle mountain contour signature on top right -->
  <path d="M580 140 L675 68 L740 112 L815 44 L900 118 L900 140 Z" fill="#F2EEE7" fill-opacity="0.035"/>
  <path d="M620 140 L700 84 L770 124 L845 72 L900 110" stroke="{GOLD}" stroke-opacity="0.45" stroke-width="1.2"/>

  <!-- Header -->
  <text x="36" y="48" fill="{GOLD}" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="11" letter-spacing="0.08em">CRUAZZ  ·  {YEAR} IN REVIEW</text>
  <text x="36" y="96" fill="{PAPER}" font-family="Georgia, 'Times New Roman', serif" font-size="44" font-weight="400" letter-spacing="-0.02em">Field notes, {YEAR}</text>
  <text x="36" y="122" fill="{MUTED_LIGHT}" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Inter, sans-serif" font-size="14">Hezekiah Mitchell Tumanggor  ·  Information Systems at UPH</text>

  <!-- Card 1: Total Contributions (Warm Paper) -->
  <rect x="36" y="150" width="528" height="208" rx="14" fill="{PAPER}"/>
  <text x="58" y="182" fill="{SUB_DARK}" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="11" letter-spacing="0.06em">CONTRIBUTIONS</text>
  <text x="56" y="246" fill="{INK}" font-family="Georgia, 'Times New Roman', serif" font-size="68" font-weight="400" letter-spacing="-0.03em">{s["total"]:,}</text>
  {''.join(bars_svg)}

  <!-- Card 2: Longest Streak (Sunlit Gold) -->
  <rect x="580" y="150" width="284" height="208" rx="14" fill="{GOLD}"/>
  <text x="602" y="182" fill="#533B1F" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="11" letter-spacing="0.06em">LONGEST STREAK</text>
  <text x="600" y="252" fill="{INK}" font-family="Georgia, 'Times New Roman', serif" font-size="76" font-weight="400" letter-spacing="-0.03em">{s["longest"]}</text>
  <text x="602" y="284" fill="#3C2D1B" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Inter, sans-serif" font-size="15" font-weight="500">days in a row</text>
  <line x1="602" y1="308" x2="842" y2="308" stroke="{INK}" stroke-opacity="0.14"/>
  <text x="602" y="334" fill="#533B1F" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="11">current streak: {s["current"]}d</text>

  <!-- Card 3: Best Month (Slate Sky) -->
  <rect x="36" y="374" width="266" height="82" rx="14" fill="{SKY}"/>
  <text x="56" y="398" fill="#1E3042" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="10" letter-spacing="0.06em">PEAK MONTH</text>
  <text x="56" y="438" fill="{INK}" font-family="Georgia, 'Times New Roman', serif" font-size="34" font-weight="400">{s["best_month"]}</text>
  <text x="282" y="434" text-anchor="end" fill="#1E3042" font-family="ui-monospace, monospace" font-size="11">{s["best_month_val"]} commits</text>

  <!-- Card 4: Best Day (Muted Coral) -->
  <rect x="318" y="374" width="264" height="82" rx="14" fill="{CORAL}"/>
  <text x="338" y="398" fill="#46221B" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="10" letter-spacing="0.06em">PEAK DAY</text>
  <text x="338" y="438" fill="{INK}" font-family="Georgia, 'Times New Roman', serif" font-size="34" font-weight="400">{s["best_day"]}</text>
  <text x="562" y="434" text-anchor="end" fill="#46221B" font-family="ui-monospace, monospace" font-size="11">{s["best_day_val"]} commits</text>

  <!-- Card 5: Stars (Sage) -->
  <rect x="598" y="374" width="266" height="82" rx="14" fill="{SAGE}"/>
  <text x="618" y="398" fill="#1F3A2B" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="10" letter-spacing="0.06em">STARS EARNED</text>
  <text x="618" y="438" fill="{INK}" font-family="Georgia, 'Times New Roman', serif" font-size="34" font-weight="400">{s["stars"]}</text>
  <text x="844" y="434" text-anchor="end" fill="#1F3A2B" font-family="ui-monospace, monospace" font-size="11">public repos</text>

  <!-- Top languages bar -->
  <g clip-path="url(#lang-clip)">
    {''.join(lang_rects)}
  </g>
  {''.join(lang_legend)}
</svg>
'''
    return svg

if __name__ == "__main__":
    user_data = fetch_data()
    stats = compute_stats(user_data)
    with open("wrapped-2026.svg", "w", encoding="utf-8") as f:
        f.write(render_svg(stats))
    print(f"Generated wrapped-2026.svg for {USERNAME}: {stats['total']} contributions")
