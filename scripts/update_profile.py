"""Redraws the live ASCII parts of the profile README from the GitHub API.

Each block sits between <!-- name:start --> and <!-- name:end --> markers in
README.md: neofetch, heatmap, langs, commits, recent. Standard library only.
Run by .github/workflows/profile.yml, or locally with:

    GITHUB_TOKEN=$(gh auth token) python3 scripts/update_profile.py
"""
import json
import os
import re
import urllib.request
from collections import Counter
from datetime import date, datetime, timezone
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
USER = os.environ.get("PROFILE_USER", "Rafayet-Hossen")
GH = f"https://github.com/{USER}"

# Repositories to leave out of the tables.
HIDE = {USER, "test", "ct2", "skills-introduction-to-github"}
# Notebooks are Python too, so count them together. Build files are not languages.
MERGE = {"Jupyter Notebook": "Python"}
SKIP_LANGS = {"Makefile", "Dockerfile", "Shell", "Batchfile", "Procfile"}


# ---------------------------------------------------------------- GitHub API

def api(query, **variables):
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={
            "Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
            "User-Agent": "profile-readme",
        },
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        reply = json.load(response)
    if reply.get("errors"):
        raise RuntimeError(reply["errors"])
    return reply["data"]


def fetch_user():
    return api("""query($login:String!){user(login:$login){
      id createdAt followers{totalCount}
      contributionsCollection{
        totalCommitContributions totalPullRequestContributions
        contributionCalendar{totalContributions
          weeks{contributionDays{date contributionCount}}}}}}""", login=USER)["user"]


def fetch_repos(author_id):
    query = """query($login:String!,$id:ID!,$after:String){user(login:$login){
      repositories(ownerAffiliations:OWNER,isFork:false,privacy:PUBLIC,first:50,after:$after,
                   orderBy:{field:PUSHED_AT,direction:DESC}){
        pageInfo{hasNextPage endCursor}
        nodes{name stargazerCount pushedAt primaryLanguage{name}
          languages(first:10,orderBy:{field:SIZE,direction:DESC}){edges{size node{name}}}
          defaultBranchRef{target{...on Commit{history(author:{id:$id}){totalCount}}}}}}}}"""
    repos, after = [], None
    while True:
        page = api(query, login=USER, id=author_id, after=after)["user"]["repositories"]
        repos += page["nodes"]
        if not page["pageInfo"]["hasNextPage"]:
            return repos
        after = page["pageInfo"]["endCursor"]


def language(repo):
    name = (repo["primaryLanguage"] or {}).get("name", "Mixed")
    return MERGE.get(name, name)


def commits(repo):
    ref = repo["defaultBranchRef"]
    return ref["target"]["history"]["totalCount"] if ref else 0


# ---------------------------------------------------------------- drawing

def pre(lines):
    return "<pre>\n" + "\n".join(line.rstrip() for line in lines) + "\n</pre>"


def bar(value, peak, width, full="█", empty="░"):
    filled = round(width * value / peak) if peak else 0
    return full * filled + empty * (width - filled)


def link(name, url, width=None):
    """A link inside <pre>, padded by its visible text."""
    pad = " " * (width - len(name)) if width else ""
    return f'<a href="{url}">{escape(name)}</a>{pad}'


def flag(width=30, height=11):
    """The flag of Bangladesh: a red disc, a little left of centre, on green."""
    cx, cy, r = width * 0.45, (height - 1) / 2, height * 0.33
    rows = ["▄" * (width + 2)]
    for y in range(height):
        row = ""
        for x in range(width):
            inside = ((x + 0.5 - cx) / 2) ** 2 + (y - cy) ** 2 <= r * r
            row += "█" if inside else "▒"
        rows.append("▐" + row + "▌")
    rows.append("▀" * (width + 2))
    return rows


def streaks(days):
    """Current and longest run of days with at least one contribution."""
    longest = run = 0
    for day in days:
        run = run + 1 if day["contributionCount"] else 0
        longest = max(longest, run)
    current = 0
    for i, day in enumerate(reversed(days)):
        if day["contributionCount"]:
            current += 1
        elif i:  # today may still be empty
            break
    return current, longest


def language_totals(repos):
    totals = Counter()
    for repo in repos:
        if repo["name"] in HIDE:
            continue
        for edge in repo["languages"]["edges"]:
            name = MERGE.get(edge["node"]["name"], edge["node"]["name"])
            if name not in SKIP_LANGS:
                totals[name] += edge["size"]
    return totals


def neofetch(user, repos, langs):
    calendar = user["contributionsCollection"]["contributionCalendar"]
    days = [d for w in calendar["weeks"] for d in w["contributionDays"]]
    current, longest = streaks(days)
    joined = datetime.fromisoformat(user["createdAt"].replace("Z", "+00:00"))
    years = (datetime.now(timezone.utc) - joined).days / 365.25
    stars = sum(r["stargazerCount"] for r in repos)
    top = ", ".join(name for name, _ in langs.most_common(3))
    collection = user["contributionsCollection"]
    info = [
        f"<b>rafayet</b>@<b>dhaka</b>",
        "─" * 34,
        f"<b>os</b>        Bangladesh (Asia/Dhaka, UTC+6)",
        f"<b>role</b>      Full-stack web + machine learning",
        f"<b>uptime</b>    {years:.1f} years on GitHub",
        f"<b>shell</b>     python · django · fastapi",
        f"<b>top</b>       {top}",
        f"<b>repos</b>     {len(repos)} public · {stars} stars",
        f"<b>year</b>      {calendar['totalContributions']:,} contributions",
        f"<b>commits</b>   {collection['totalCommitContributions']:,} · {collection['totalPullRequestContributions']} PRs",
        f"<b>streak</b>    {current} day{'s' * (current != 1)} now · best {longest}",
        "",
        "███▓▓▓▒▒▒░░░",
    ]
    art = flag()
    width = len(art[0]) + 4
    lines = []
    for i in range(max(len(art), len(info))):
        left = art[i] if i < len(art) else ""
        right = info[i] if i < len(info) else ""
        lines.append(left.ljust(width) + right)
    lines.append("")
    lines.append(" " * width + "আমার সোনার বাংলা, আমি তোমায় ভালোবাসি")
    return pre(lines)


def heatmap(user):
    """The contribution calendar, one character per day."""
    weeks = user["contributionsCollection"]["contributionCalendar"]["weeks"]
    counts = sorted(d["contributionCount"] for w in weeks for d in w["contributionDays"] if d["contributionCount"])
    shades = " ·░▒▓█"

    def shade(n):
        if not n:
            return shades[1]
        for level, cut in enumerate((0.25, 0.5, 0.75), start=2):
            if n <= counts[int(cut * (len(counts) - 1))]:
                return shades[level]
        return shades[5]

    months, last = [" "] * len(weeks), None
    for i, week in enumerate(weeks):
        month = date.fromisoformat(week["contributionDays"][0]["date"]).strftime("%b")
        if month != last and i + 3 <= len(weeks) and "".join(months[max(0, i - 3):i]).strip() == "":
            months[i:i + 3] = list(month)
        last = month
    # The first week can start mid-week: pad it so rows stay Sunday to Saturday.
    first = weeks[0]["contributionDays"]
    offset = (date.fromisoformat(first[0]["date"]).weekday() + 1) % 7
    weeks = [{"contributionDays": [{"contributionCount": None}] * offset + first}] + weeks[1:]
    lines = ["     " + "".join(months[:len(weeks)])]
    labels = ["", "Mon", "", "Wed", "", "Fri", ""]
    for day in range(7):
        row = "".join(" " if day >= len(w["contributionDays"]) or w["contributionDays"][day]["contributionCount"] is None
                      else shade(w["contributionDays"][day]["contributionCount"]) for w in weeks)
        lines.append(f"{labels[day]:<4} {row}")
    lines.append("")
    lines.append(f"     less {shades[1:]} more")
    return pre(lines)


def lang_block(langs, count=8):
    total = sum(langs.values())
    top = langs.most_common(count)
    peak = top[0][1] if top else 1
    lines = [f"{name:<14}{bar(size, peak, 40)}  {100 * size / total:5.1f}%" for name, size in top]
    return pre(lines)


def commit_block(repos, count=6):
    picked = sorted((r for r in repos if r["name"] not in HIDE), key=commits, reverse=True)[:count]
    peak = commits(picked[0]) if picked else 1
    lines = []
    for rank, repo in enumerate(picked, 1):
        lang = language(repo)
        lines.append(f"{rank:>2}. {link(repo['name'], f'{GH}/{repo['name']}', 22)} {lang[:12]:<12} "
                     f"{bar(commits(repo), peak, 24, '■', '·')} {commits(repo):>4}")
    return pre(lines)


def recent_block(repos, count=5):
    picked = [r for r in repos if r["name"] not in HIDE][:count]  # already sorted by push
    lines = []
    for repo in picked:
        day = date.fromisoformat(repo["pushedAt"][:10])
        lang = language(repo)
        lines.append(f"$ git push  {link(repo['name'], f'{GH}/{repo['name']}', 22)} {lang[:12]:<12} {day:%d %b %Y}")
    return pre(lines)


# ---------------------------------------------------------------- README

def replace(text, name, body):
    block = f"<!-- {name}:start -->\n{body}\n<!-- {name}:end -->"
    return re.sub(rf"<!-- {name}:start -->.*?<!-- {name}:end -->", lambda _: block, text, flags=re.S)


def main():
    user = fetch_user()
    repos = fetch_repos(user["id"])
    langs = language_totals(repos)
    path = ROOT / "README.md"
    text = path.read_text(encoding="utf-8")
    text = replace(text, "neofetch", neofetch(user, repos, langs))
    text = replace(text, "heatmap", heatmap(user))
    text = replace(text, "langs", lang_block(langs))
    text = replace(text, "commits", commit_block(repos))
    text = replace(text, "recent", recent_block(repos))
    path.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
