"""Redraws the live parts of the profile README from the GitHub API.

Updates assets/languages.svg, assets/river.svg and the "recently pushed"
table in README.md. Standard library only. Run by .github/workflows/profile.yml.
"""
import base64
import json
import os
import re
import urllib.request
from collections import Counter, defaultdict
from datetime import date
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
USER = os.environ.get("PROFILE_USER", "Rafayet-Hossen")

BG, MID, LEAF, CREAM, RED = "#06281f", "#14503f", "#8fd0b0", "#f5f0e1", "#e8364a"

# Repositories to leave out of the "recently pushed" table.
HIDE_RECENT = {USER, "test", "ct2"}
# Notebooks are Python too, so count them together.
MERGE = {"Jupyter Notebook": "Python"}
MAX_LANGUAGES = 7
MAX_YEARS = 4


def font(name, file):
    data = base64.b64encode((ROOT / "scripts/fonts" / file).read_bytes()).decode()
    return f"@font-face{{font-family:{name};src:url(data:font/woff2;base64,{data})}}"


def svg(width, height, body, label, css=""):
    style = (
        font("Jersey", "jersey.woff2") + font("Chivo", "chivo.woff2")
        + ".d{font-family:Jersey,monospace}.m{font-family:Chivo,monospace}" + css
        + "@media (prefers-reduced-motion:reduce){*{animation:none!important}}"
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" role="img" aria-label="{escape(label, quote=True)}">'
        f"<style>{style}</style>{body}</svg>\n"
    )


def language_card(repos):
    """One dot per language per year. Area = number of repositories."""
    grid, totals = defaultdict(Counter), Counter()
    for repo in repos:
        lang = MERGE.get(repo["language"], repo["language"])
        if repo["fork"] or not lang:
            continue
        grid[int(repo["pushed_at"][:4])][lang] += 1
        totals[lang] += 1
    langs = [name for name, _ in totals.most_common(MAX_LANGUAGES)]
    years = sorted(grid)[-MAX_YEARS:]
    biggest = max((grid[y][l] for y in years for l in langs), default=1)
    row, top = 88, 218
    height = top + row * len(langs) + 14
    step = 200
    out = [
        f'<rect width="1200" height="{height}" rx="20" fill="{BG}"/>',
        f'<text class="d" x="56" y="88" font-size="68" fill="{CREAM}">What I write, year by year</text>',
    ]
    for i, year in enumerate(years):
        out.append(f'<text class="m" x="{370 + i * step}" y="156" font-size="30" fill="{LEAF}" text-anchor="middle">{year}</text>')
    out.append(f'<text class="m" x="1144" y="156" font-size="30" fill="{LEAF}" text-anchor="end">repos</text>')
    peaks = {y: max(grid[y][l] for l in langs) for y in years}
    for r, lang in enumerate(langs):
        y = top + r * row
        out.append(f'<line x1="56" x2="1144" y1="{y - row / 2:g}" y2="{y - row / 2:g}" stroke="{MID}" stroke-width="2"/>')
        out.append(f'<text class="d" x="56" y="{y + 16}" font-size="52" fill="{CREAM}">{escape(lang)}</text>')
        for i, year in enumerate(years):
            n, x = grid[year][lang], 370 + i * step
            if not n:
                continue
            radius = 38 * (n / biggest) ** 0.5
            colour = RED if n == peaks[year] and n > 1 else LEAF
            out.append(f'<circle cx="{x}" cy="{y}" r="{radius:.1f}" fill="{colour}"/>')
            out.append(f'<text class="m" x="{x + radius + 12:.1f}" y="{y + 10}" font-size="28" fill="{CREAM}">{n}</text>')
        out.append(f'<text class="d" x="1144" y="{y + 16}" font-size="52" fill="{CREAM}" text-anchor="end">{totals[lang]}</text>')
    label = "Repositories by main language: " + ", ".join(f"{l} {totals[l]}" for l in langs)
    return svg(1200, height, "".join(out), label)


def river_card(weeks=None, total=None):
    """The last year of contributions as a river: wider means a busier week."""
    out = [f'<rect width="1200" height="430" rx="20" fill="{BG}"/>']
    if weeks:
        title, side = "My year as a river", f"{total:,} contributions"
        counts = [w["count"] for w in weeks]
    else:
        title, side = "My year as a river", "fills in on first run"
        counts = [0] * 53
    peak = max(max(counts), 1)
    xs = [56 + i * 1088 / (len(counts) - 1) for i in range(len(counts))]
    half = [5 + 88 * (c / peak) ** 0.6 for c in counts]
    mid = 236

    def curve(points):
        path = ""
        for (x0, y0), (x1, y1) in zip(points, points[1:]):
            m = (x0 + x1) / 2
            path += f"C{m:.1f},{y0:.1f} {m:.1f},{y1:.1f} {x1:.1f},{y1:.1f}"
        return path

    upper = [(x, mid - h) for x, h in zip(xs, half)]
    lower = [(x, mid + h) for x, h in zip(xs, half)][::-1]
    shape = (f"M{upper[0][0]:.1f},{upper[0][1]:.1f}" + curve(upper)
             + f"L{lower[0][0]:.1f},{lower[0][1]:.1f}" + curve(lower) + "Z")
    out.append(f'<text class="d" x="56" y="88" font-size="68" fill="{CREAM}">{title}</text>')
    out.append(f'<text class="m" x="1144" y="84" font-size="30" fill="{LEAF}" text-anchor="end">{side}</text>')
    out.append(f'<path d="{shape}" fill="{LEAF}"/>')
    out.append(f'<line class="flow" x1="56" x2="1144" y1="{mid}" y2="{mid}" stroke="{BG}" stroke-width="3" stroke-dasharray="26 34"/>')
    if weeks and max(counts):
        i = counts.index(max(counts))
        anchor, tx = ("end", xs[i] - 26) if xs[i] > 600 else ("start", xs[i] + 26)
        out.append(f'<circle cx="{xs[i]:.1f}" cy="{mid}" r="15" fill="{RED}"/>')
        last_month, last_x = None, -999
        for x, week in zip(xs, weeks):
            month = date.fromisoformat(week["start"]).strftime("%b")
            if month != last_month and x - last_x > 80 and x < 1110:
                out.append(f'<text class="m" x="{x:.1f}" y="372" font-size="26" fill="{LEAF}">{month}</text>')
                last_x = x
            last_month = month
        out.append(f'<text class="m" x="56" y="410" font-size="26" fill="{CREAM}">Red marks my busiest week: {counts[i]} contributions</text>')
    css = ".flow{animation:flow 3s linear infinite}@keyframes flow{to{stroke-dashoffset:-60}}"
    label = f"{total} contributions in the last year" if weeks else "Contribution river, waiting for its first update"
    return svg(1200, 430, "".join(out), label, css)


def recent_table(repos, count=4):
    rows = ["| Repository | Language | Last push |", "|:--|:--|:--|"]
    picked = [r for r in repos if not r["fork"] and r["name"] not in HIDE_RECENT]
    picked.sort(key=lambda r: r["pushed_at"], reverse=True)
    for r in picked[:count]:
        day = date.fromisoformat(r["pushed_at"][:10])
        rows.append(f'| [{r["name"]}](https://github.com/{USER}/{r["name"]}) | {r["language"] or "Mixed"} | {day.day} {day:%b %Y} |')
    return "\n".join(rows)


def api(path, payload=None):
    request = urllib.request.Request(
        "https://api.github.com" + path,
        data=json.dumps(payload).encode() if payload else None,
        headers={
            "Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
            "Accept": "application/vnd.github+json",
            "User-Agent": f"{USER}-profile",
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def fetch_repos():
    repos, page = [], 1
    while True:
        batch = api(f"/users/{USER}/repos?type=owner&per_page=100&page={page}")
        repos += batch
        if len(batch) < 100:
            return repos
        page += 1


def fetch_weeks():
    query = """query($login:String!){user(login:$login){contributionsCollection{
      contributionCalendar{totalContributions weeks{firstDay contributionDays{contributionCount}}}}}}"""
    reply = api("/graphql", {"query": query, "variables": {"login": USER}})
    if reply.get("errors"):
        raise RuntimeError(reply["errors"])
    calendar = reply["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    weeks = [
        {"start": w["firstDay"], "count": sum(d["contributionCount"] for d in w["contributionDays"])}
        for w in calendar["weeks"]
    ]
    return weeks, calendar["totalContributions"]


def update_readme(table):
    path = ROOT / "README.md"
    text = path.read_text(encoding="utf-8")
    block = f"<!-- recent:start -->\n{table}\n<!-- recent:end -->"
    text = re.sub(r"<!-- recent:start -->.*?<!-- recent:end -->", lambda _: block, text, flags=re.S)
    path.write_text(text, encoding="utf-8")


def main():
    repos = fetch_repos()
    weeks, total = fetch_weeks()
    (ROOT / "assets/languages.svg").write_text(language_card(repos), encoding="utf-8")
    (ROOT / "assets/river.svg").write_text(river_card(weeks, total), encoding="utf-8")
    update_readme(recent_table(repos))


if __name__ == "__main__":
    main()
