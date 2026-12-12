"""Build a bento-style GitHub stats SVG from the GitHub GraphQL API.

Usage (in Actions):  GITHUB_TOKEN=... python .github/scripts/stats.py <login> <out.svg>
Usage (preview):     python .github/scripts/stats.py --demo <out.svg>
Standard library only.
"""
import html, json, os, random, sys, urllib.request
from datetime import date, timedelta

BG, CARD, BORDER, TXT, MUT, DIM, LIME = "#0A0A0A", "#111111", "#222222", "#EDEDED", "#8A8A8A", "#4A4A4A", "#D2F65A"
LEVELS = ["#1A1A1A", "#33401A", "#5C7220", "#93B532", "#D2F65A"]
SANS = "'Inter','SF Pro Display',-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"
MONO = "'JetBrains Mono','SF Mono',Menlo,Consolas,'Liberation Mono',monospace"
LANG_COLORS = ["#D2F65A", "#EDEDED", "#8A8A8A", "#93B532", "#5C7220", "#4A4A4A"]

QUERY = """
query($login: String!) {
  user(login: $login) {
    createdAt
    followers { totalCount }
    repositories(ownerAffiliations: OWNER, isFork: false, first: 100, orderBy: {field: PUSHED_AT, direction: DESC}) {
      totalCount
      nodes { stargazerCount languages(first: 10, orderBy: {field: SIZE, direction: DESC}) { edges { size node { name } } } }
    }
    contributionsCollection {
      totalCommitContributions
      restrictedContributionsCount
      totalPullRequestContributions
      contributionCalendar { totalContributions weeks { contributionDays { date contributionCount } } }
    }
  }
}"""


def fetch(login, token):
    req = urllib.request.Request("https://api.github.com/graphql",
                                 data=json.dumps({"query": QUERY, "variables": {"login": login}}).encode(),
                                 headers={"Authorization": f"bearer {token}", "Content-Type": "application/json",
                                          "User-Agent": "profile-stats"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    if "errors" in data:
        raise SystemExit(f"GraphQL error: {data['errors']}")
    u = data["data"]["user"]
    cc = u["contributionsCollection"]
    langs = {}
    for repo in u["repositories"]["nodes"]:
        for edge in repo["languages"]["edges"]:
            langs[edge["node"]["name"]] = langs.get(edge["node"]["name"], 0) + edge["size"]
    return {
        "total": cc["contributionCalendar"]["totalContributions"],
        "commits": cc["totalCommitContributions"] + cc["restrictedContributionsCount"],
        "prs": cc["totalPullRequestContributions"],
        "repos": u["repositories"]["totalCount"],
        "stars": sum(r["stargazerCount"] for r in u["repositories"]["nodes"]),
        "weeks": [[d["contributionCount"] for d in w["contributionDays"]] for w in cc["contributionCalendar"]["weeks"]],
        "start": cc["contributionCalendar"]["weeks"][0]["contributionDays"][0]["date"],
        "langs": langs,
    }


def demo():
    r = random.Random(4)
    weeks = [[max(0, int(r.gauss(3, 3))) if r.random() > .35 else 0 for _ in range(7)] for _ in range(53)]
    return {"total": sum(map(sum, weeks)), "commits": 512, "prs": 48, "repos": 18, "stars": 12, "weeks": weeks,
            "start": (date.today() - timedelta(weeks=52)).isoformat(),
            "langs": {"TypeScript": 68, "Python": 29, "PLpgSQL": 1.4, "CSS": 1.0, "JavaScript": .1}}


def T(x, y, s, size, fill=TXT, weight=400, anchor="start", family=SANS, ls=0):
    return (f'<text x="{x}" y="{y}" font-family="{family}" font-size="{size}" font-weight="{weight}" '
            f'fill="{fill}" text-anchor="{anchor}" letter-spacing="{ls}">{html.escape(str(s), quote=False)}</text>')


def card(x, y, w, h):
    return f'<rect x="{x+.5}" y="{y+.5}" width="{w-1}" height="{h-1}" rx="20" fill="{CARD}" stroke="url(#edge)"/>'


def label(x, y, s):
    return T(x, y, s.upper(), 11, MUT, 600, family=MONO, ls=1.2)


def level(n, mx):
    if n == 0:
        return 0
    q = n / max(mx, 1)
    return 1 if q < .25 else 2 if q < .5 else 3 if q < .75 else 4


def render(s):
    W, P, G = 1200, 12, 12
    inner = W - 2*P
    b = []
    # row 1: four number tiles
    q = (inner - 3*G) / 4; h1 = 140
    tiles = [("Contributions", f'{s["total"]:,}', "in the last year"), ("Commits", f'{s["commits"]:,}', "last year, incl. private"),
             ("Pull requests", f'{s["prs"]:,}', "last year"), ("Repositories", f'{s["repos"]:,}', "public, non-fork")]
    for i, (lab, num, sub) in enumerate(tiles):
        x = P + i*(q + G)
        b.append(card(x, P, q, h1))
        b.append(label(x + 22, P + 34, lab))
        b.append(T(x + 20, P + 94, num, 46, LIME if i == 0 else TXT, 700, ls=-1.5))
        b.append(T(x + 22, P + 120, sub, 13, MUT))
    # row 2: heatmap
    y = P + h1 + G
    weeks = s["weeks"][-53:]
    cell, gap = 15, 4
    gw = len(weeks)*(cell + gap) - gap
    h2 = 74 + 7*(cell + gap) + 40
    b.append(card(P, y, inner, h2))
    b.append(label(P + 22, y + 34, "Contribution activity"))
    mx = max([max(w) for w in weeks if w] + [1])
    ox = P + (inner - gw) / 2; oy = y + 70
    start = date.fromisoformat(s["start"])
    last_month = None
    for wi, w in enumerate(weeks):
        d0 = start + timedelta(weeks=wi + max(0, len(s["weeks"]) - 53))
        if d0.month != last_month and d0.day <= 7:
            b.append(T(ox + wi*(cell + gap), oy - 8, d0.strftime("%b"), 11, DIM, 500, family=MONO))
            last_month = d0.month
        for di, n in enumerate(w):
            b.append(f'<rect x="{ox + wi*(cell+gap):.1f}" y="{oy + di*(cell+gap)}" width="{cell}" height="{cell}" rx="4" fill="{LEVELS[level(n, mx)]}"/>')
    ly = oy + 7*(cell + gap) + 18
    b.append(T(ox + gw - 5*(cell + 4) - 44, ly + 10, "Less", 11, DIM, 500, "end", MONO))
    for i, c in enumerate(LEVELS):
        b.append(f'<rect x="{ox + gw - 5*(cell+4) - 36 + i*(cell+4)}" y="{ly}" width="{cell}" height="{cell}" rx="4" fill="{c}"/>')
    b.append(T(ox + gw, ly + 10, "More", 11, DIM, 500, "end", MONO))
    # row 3: languages
    y += h2 + G
    langs = sorted(s["langs"].items(), key=lambda kv: -kv[1])
    total = sum(v for _, v in langs) or 1
    top = langs[:5]
    other = total - sum(v for _, v in top)
    if other > 0:
        top.append(("Other", other))
    h3 = 150
    b.append(card(P, y, inner, h3))
    b.append(label(P + 22, y + 34, "Languages across my repos"))
    bx, bw = P + 22, inner - 44
    b.append(f'<clipPath id="bar"><rect x="{bx}" y="{y+54}" width="{bw}" height="12" rx="6"/></clipPath><g clip-path="url(#bar)">')
    cx = bx
    for i, (name, v) in enumerate(top):
        w = bw * v / total
        b.append(f'<rect x="{cx:.1f}" y="{y+54}" width="{w+1:.1f}" height="12" fill="{LANG_COLORS[i % len(LANG_COLORS)]}"/>')
        cx += w
    b.append('</g>')
    colw = bw / 3
    for i, (name, v) in enumerate(top):
        lx = bx + (i % 3)*colw; ly = y + 96 + (i // 3)*28
        b.append(f'<circle cx="{lx+5}" cy="{ly-4}" r="5" fill="{LANG_COLORS[i % len(LANG_COLORS)]}"/>')
        b.append(T(lx + 18, ly, name, 14, TXT, 500))
        b.append(T(lx + colw - 30, ly, f"{100*v/total:.1f}%", 13, MUT, 500, "end", MONO))
    H = y + h3 + P
    defs = ('<linearGradient id="edge" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#2E2E2E"/>'
            '<stop offset="1" stop-color="#181818"/></linearGradient>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" '
            f'aria-label="GitHub stats: {s["total"]} contributions in the last year, {s["repos"]} repositories">'
            f'<defs>{defs}</defs><rect width="{W}" height="{H}" rx="24" fill="{BG}"/>' + "\n".join(b) + "</svg>")


if __name__ == "__main__":
    if sys.argv[1] == "--demo":
        stats, out = demo(), sys.argv[2]
    else:
        stats, out = fetch(sys.argv[1], os.environ["GITHUB_TOKEN"]), sys.argv[2]
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    open(out, "w").write(render(stats))
    print(f"wrote {out}: {stats['total']} contributions, {len(stats['langs'])} languages")
