#!/usr/bin/env python3
"""CardBall - a Strat-O-Matic-style baseball sim. Real MLB teams; fictional players, or real players from Retrosheet data (see build_season.py).
Run:  python3 cardball.py     (needs only Python 3 with tkinter)

How a plate appearance works (Strat-O-Matic Basic game):
  1. Roll three d6. The WHITE die picks the card and column: 1-3 = batter's card columns 1-3,
     4-6 = pitcher's card columns 4-6.
  2. The two RED dice are added (2-12) to pick the row. Rare totals (2, 12) come up rarely, 7 often.
  3. Some cells are "splits" (e.g. HR 1-6 / 2B 7-20): roll the d20 to pick the result.
  4. Runners advance by the card's asterisks, running ratings (d20) and the fly ball / ground ball A-B-C rules.
"""
import glob
import json
import math
import os
import random
import sys
import zlib
import tkinter as tk
from tkinter import ttk
import tkinter.font as tkfont

TEAMS = [  # (city, nickname, primary color, secondary color)
    ("Baltimore", "Orioles", "#DF4601", "#000000"), ("Boston", "Red Sox", "#BD3039", "#0C2340"),
    ("New York", "Yankees", "#0C2340", "#FFFFFF"), ("Tampa Bay", "Rays", "#092C5C", "#8FBCE6"),
    ("Toronto", "Blue Jays", "#134A8E", "#E8291C"), ("Chicago", "White Sox", "#27251F", "#C4CED4"),
    ("Cleveland", "Guardians", "#00385D", "#E50022"), ("Detroit", "Tigers", "#0C2340", "#FA4616"),
    ("Kansas City", "Royals", "#004687", "#BD9B60"), ("Minnesota", "Twins", "#002B5C", "#D31145"),
    ("Houston", "Astros", "#002D62", "#EB6E1F"), ("Los Angeles", "Angels", "#BA0021", "#003263"),
    ("Sacramento", "Athletics", "#003831", "#EFB21E"), ("Seattle", "Mariners", "#0C2C56", "#005C5C"),
    ("Texas", "Rangers", "#003278", "#C0111F"), ("Atlanta", "Braves", "#CE1141", "#13274F"),
    ("Miami", "Marlins", "#00A3E0", "#EF3340"), ("New York", "Mets", "#002D72", "#FF5910"),
    ("Philadelphia", "Phillies", "#E81828", "#002D72"), ("Washington", "Nationals", "#AB0003", "#14225A"),
    ("Chicago", "Cubs", "#0E3386", "#CC3433"), ("Cincinnati", "Reds", "#C6011F", "#000000"),
    ("Milwaukee", "Brewers", "#12284B", "#FFC52F"), ("Pittsburgh", "Pirates", "#27251F", "#FDB827"),
    ("St. Louis", "Cardinals", "#C41E3A", "#0C2340"), ("Arizona", "Diamondbacks", "#A71930", "#E3D4AD"),
    ("Colorado", "Rockies", "#33006F", "#C4CED4"), ("Los Angeles", "Dodgers", "#005A9C", "#FFFFFF"),
    ("San Diego", "Padres", "#2F241D", "#FFC425"), ("San Francisco", "Giants", "#FD5A1E", "#27251F"),
]
FIRST = ["Jack", "Miguel", "Tommy", "Duke", "Hank", "Rafael", "Chuck", "Dmitri", "Walt", "Cal",
         "Bobby", "Ozzie", "Lefty", "Marco", "Sal", "Terrence", "Eddie", "Nolan", "Pete", "Gus"]
LAST = ["Boudreaux", "Kowalski", "Fitzgerald", "Okafor", "Delgado", "Pemberton", "Nakamura",
        "Brannigan", "Oyelaran", "Castellano", "Hargrove", "Vasquez", "Lindqvist", "Mahoney",
        "Tran", "Rutherford", "Abernathy", "Santoro", "Jablonski", "McBride", "Quigley", "Sorensen"]
WAYS = [1, 2, 3, 4, 5, 6, 5, 4, 3, 2, 1]          # chances (of 36) for dice totals 2..12
GB_POS, GB_W = ["ss", "2b", "3b", "1b", "p", "c"], [31, 25, 20, 17, 5, 2]
POSNAME = {"ss": "shortstop", "2b": "second base", "3b": "third base", "1b": "first base", "p": "the pitcher",
           "c": "the catcher", "lf": "left field", "cf": "center field", "rf": "right field"}
# ground ball result codes by occupied bases, for gb A / B / C with the infield back (see rulebook chart)
GB_TABLE = {(): (1, 1, 1), (1,): (2, 4, 3), (2,): (6, 6, 3), (3,): (5, 5, 3),
            (1, 2): (2, 4, 3), (1, 3): (2, 4, 3), (2, 3): (5, 5, 3), (1, 2, 3): (2, 4, 3)}
OUT_COLORS = {"K": "#b0b0b0", "BB": "#6bb7e8", "HR": "#e55b5b", "3B": "#f0a04b", "2B": "#e8c84a",
              "1B": "#7fd06b", "GB": "#d9c3a0", "FB": "#d9c3a0", "LO": "#d9c3a0", "PO": "#d9c3a0"}


def label(o):
    """Short text for a card result: HR, 1B*, gb(ss)A, fb(cf)B ..."""
    if o[0] in ("1B", "2B"):
        return o[0] + "*" * o[1]
    if o[0] in ("GB", "FB"):
        return f"{o[0].lower()}({o[1]}){o[2]}"
    return o[0]


def _targets(rates, rng):
    """Chances (out of 108 per card) wanted for each distinct card result."""
    t = {k: rates[k] * 108 for k in ("K", "BB", "HR", "3B", "2B", "1B")}
    rest = max(108 - sum(t.values()), 0)                 # balls in play that are outs
    gb, fb = rest * .46, rest * .36
    ents = [(("K",), t["K"]), (("BB",), t["BB"]), (("HR",), t["HR"]), (("3B",), t["3B"]),
            (("2B", 2), t["2B"] * .3), (("2B", 0), t["2B"] * .7),
            (("1B", 2), t["1B"] * .15), (("1B", 1), t["1B"] * .35), (("1B", 0), t["1B"] * .5),
            (("LO",), rest * .10), (("PO",), rest * .08)]
    for letter, share in zip("ABC", (.5, .3, .2)):
        p1 = rng.choices(GB_POS, GB_W)[0]
        rest_pos = [(p, w) for p, w in zip(GB_POS, GB_W) if p != p1]
        p2 = rng.choices([p for p, _ in rest_pos], [w for _, w in rest_pos])[0]
        ents += [(("GB", p1, letter), gb * share * .6), (("GB", p2, letter), gb * share * .4)]
    for letter, share in zip("ABC", (.25, .40, .35)):
        p1, p2 = rng.sample(["lf", "cf", "rf"], 2)
        ents += [(("FB", p1, letter), fb * share * .5), (("FB", p2, letter), fb * share * .5)]
    return [e for e in ents if e[1] > 0.02]


def make_card(rates, rng=None):
    """Build a card: 3 columns x 11 rows (dice totals 2-12). card[col][row] is a list of
    (result, lo, hi) d20 ranges -- one entry normally, two for a split. A cell's weight is its number
    of 2d6 chances (1 for a 2 or 12 ... 6 for a 7), divided into 20ths by the d20, so result frequencies
    match `rates`. Rare results land on rare totals, common outs on 6-8, as on real cards."""
    rng = rng or random
    cells = [(c, r) for c in range(3) for r in range(11)]
    rng.shuffle(cells)
    cells.sort(key=lambda cr: WAYS[cr[1]])
    ents = sorted(_targets(rates, rng), key=lambda e: e[1])
    parts = {cr: [] for cr in cells}
    ci = used = 0
    for out, need in ents:
        while need > 1e-9 and ci < len(cells):
            sw = WAYS[cells[ci][1]] / 20
            n = min(20 - used, round(need / sw))
            if n <= 0:
                break
            parts[cells[ci]].append([out, n])
            need -= n * sw
            used += n
            if used == 20:
                ci, used = ci + 1, 0
    while ci < len(cells):                                # rounding leftovers go to the most common result
        parts[cells[ci]].append([ents[-1][0], 20 - used])
        ci, used = ci + 1, 0
    card = [[None] * 11 for _ in range(3)]
    for (c, r), p in parts.items():
        merged = []
        for out, n in p:
            if merged and merged[-1][0] == out:
                merged[-1][1] += n
            else:
                merged.append([out, n])
        while len(merged) > 2:                            # real cards split at most two ways
            merged.sort(key=lambda x: x[1])
            merged[-1][1] += merged.pop(0)[1]
        cum, cell = 0, []
        for out, n in merged:
            cell.append((out, cum + 1, cum + n))
            cum += n
        card[c][r] = cell
    return card


class Player:
    def __init__(self, name, card, pitcher=False, info="", run=None):
        self.name, self.card, self.pitcher, self.info = name, card, pitcher, info
        self.run = run if run is not None else random.randint(8, 17)   # running rating, 8 (slow) - 17 (fast)
        self.reset()

    def reset(self):
        self.ab = self.h = self.hr = self.rbi = self.bb = self.k = 0

    def line(self):
        return f"{self.name:<18}{self.ab:>3}{self.h:>3}{self.hr:>3}{self.rbi:>3}{self.bb:>3}"


def new_name(used):
    while True:
        n = f"{random.choice(FIRST)} {random.choice(LAST)}"
        if n not in used:
            used.add(n)
            return n


def make_team(city, nick, c1, c2):
    used = set()
    lineup = []
    for _ in range(9):
        r = random.uniform
        rates = {"K": r(.12, .28), "BB": r(.05, .13), "HR": r(.01, .07), "3B": r(.002, .012),
                 "2B": r(.035, .07), "1B": r(.12, .2)}
        lineup.append(Player(new_name(used), make_card(rates)))

    def pitcher(strong):
        r = random.uniform
        rates = {"K": r(.18, .30) if strong else r(.14, .24), "BB": r(.04, .09),
                 "HR": r(.01, .035), "3B": .002, "2B": r(.03, .05), "1B": r(.11, .16)}
        return Player(new_name(used), make_card(rates), True)
    return {"city": city, "nick": nick, "c1": c1, "c2": c2, "lineup": lineup, "rotation": [pitcher(True)], "pen": [pitcher(False)]}


class Game:
    def __init__(self, away, home):
        self.t = [away, home]
        for t in self.t:
            for p in t["lineup"] + t["rotation"] + t["pen"]:
                p.reset()
        self.line = [[0], []]
        self.inning, self.top, self.outs = 1, True, 0
        self.bases = [None] * 3
        self.spot = [0, 0]
        self.starter = [random.choice(t["rotation"]) for t in self.t]
        self.pit = list(self.starter)
        self.pen_i = [0, 0]
        self.bf = [0, 0]          # batters faced by current pitcher
        self.pruns = [0, 0]       # runs allowed by current pitcher
        self.hits = [0, 0]
        self.over = False
        self.last_roll = ""
        self.last = None

    @property
    def bat(self):
        return 0 if self.top else 1

    def runs(self, i):
        return sum(self.line[i])

    def step(self):
        """Play one plate appearance. Returns list of log lines."""
        b, f = self.bat, 1 - self.bat
        log = []
        team_f = self.t[f]
        cur = self.pit[f]
        tired = (self.bf[f] >= 27 or self.pruns[f] >= 6) if cur is self.starter[f] else self.bf[f] >= 12
        if tired and self.pen_i[f] < len(team_f["pen"]):
            self.pit[f] = cur = team_f["pen"][self.pen_i[f]]
            self.pen_i[f] += 1
            self.bf[f] = self.pruns[f] = 0
            log.append(f"-- {team_f['nick']} bring in {cur.name} from the bullpen.")
        batter = self.t[b]["lineup"][self.spot[b]]
        self.spot[b] = (self.spot[b] + 1) % 9
        self.bf[f] += 1

        w, r1, r2 = (random.randint(1, 6) for _ in range(3))      # white die, two red dice
        use_bat, col, row = w <= 3, (w - 1) % 3, r1 + r2 - 2
        cell = (batter if use_bat else cur).card[col][row]
        d20 = random.randint(1, 20) if len(cell) > 1 else None   # the d20 only resolves splits
        out = next(o for o, lo, hi in cell if d20 is None or lo <= d20 <= hi)
        runs, text = self.resolve(out, batter)
        code = out[0]
        if code != "BB":
            batter.ab += 1
        if code in ("1B", "2B", "3B", "HR"):
            batter.h += 1
            self.hits[b] += 1
        batter.hr += code == "HR"
        batter.bb += code == "BB"
        batter.k += code == "K"
        if "double play" not in text:
            batter.rbi += runs
        self.line[b][-1] += runs
        self.pruns[f] += runs
        line = f"{batter.name} {text}." + (f"  {runs} run{'s' if runs > 1 else ''} score." if runs else "")
        self.last = {"w": w, "r1": r1, "r2": r2, "d20": d20, "use_bat": use_bat, "col": col, "row": row,
                     "out": out, "batter": batter, "pitcher": cur, "bt": b, "text": line}
        self.last_roll = (f"{w}-{r1 + r2}: white {w}, red {r1}+{r2}" + (f", d20 {d20}" if d20 else "")
                          + f"  ->  {label(out)}")
        log.append(line)

        if (not self.top and self.inning >= 9 and self.runs(1) > self.runs(0)):
            self.over = True
            log.append(f"*** FINAL: {self.t[1]['nick']} win on a walk-off! ***")
            return log
        if self.outs >= 3:
            self.end_half(log)
        return log

    def end_half(self, log):
        self.outs, self.bases = 0, [None] * 3
        if self.top:
            if self.inning >= 9 and self.runs(1) > self.runs(0):
                self.over = True
            else:
                self.top = False
                self.line[1].append(0)
        else:
            if self.inning >= 9 and self.runs(0) != self.runs(1):
                self.over = True
            else:
                self.inning += 1
                self.top = True
                self.line[0].append(0)
        if self.over:
            a, h = self.runs(0), self.runs(1)
            w = self.t[0 if a > h else 1]
            log.append(f"*** FINAL: {self.t[0]['nick']} {a}, {self.t[1]['nick']} {h}. "
                       f"{w['city']} {w['nick']} win! ***")
        else:
            log.append(f"=== {'Top' if self.top else 'Bottom'} of inning {self.inning} ===")

    def resolve(self, out, batter):
        """Apply one card result to the bases and outs. Returns (runs, description)."""
        code, bs = out[0], self.bases
        new, runs, txt = [None] * 3, 0, ""
        if code == "HR":
            runs, txt = 1 + sum(x is not None for x in bs), "homers"
        elif code in ("1B", "2B", "3B"):
            stars = out[1] if code != "3B" else 0
            adv = {"1B": 2 if stars == 2 else 1, "2B": 2, "3B": 3}[code]   # ** = two bases on a single
            txt = {"1B": "singles", "2B": "doubles", "3B": "triples"}[code]
            runners = list(bs)
            lead = max((i + 1 for i in range(3) if bs[i]), default=0)
            if code != "3B" and stars == 0 and lead and lead + adv <= 3:   # no asterisk: may send the lead runner
                runner = bs[lead - 1]
                rating = min(20, runner.run + (2 if self.outs == 2 else 0))
                if rating >= (12 if lead + adv == 3 else 15):               # manager only goes with decent odds
                    d = random.randint(1, 20)
                    if d <= rating:
                        adv += 1
                        txt += f" ({runner.name} takes the extra base, d20 {d} <= {rating})"
                    else:
                        runners[lead - 1] = None
                        self.outs += 1
                        txt += f" ({runner.name} thrown out trying for the extra base, d20 {d} > {rating})"
            for i in (2, 1, 0):
                if runners[i]:
                    dest = i + 1 + adv
                    if dest >= 4:
                        runs += 1
                    else:
                        new[dest - 1] = runners[i]
            new[{"1B": 0, "2B": 1, "3B": 2}[code]] = batter
            if self.outs >= 3:
                runs = 0
        elif code == "BB":
            txt, new = "draws a walk", list(bs)
            if bs[0]:
                if bs[1]:
                    runs += bs[2] is not None
                    new[2] = bs[1]
                new[1] = bs[0]
            new[0] = batter
        elif code in ("K", "LO", "PO"):
            self.outs += 1
            new = list(bs)
            txt = {"K": "strikes out", "LO": "lines out", "PO": "pops out"}[code]
        elif code == "FB":                      # A: all runners advance, B: runner on 3rd scores, C: nobody moves
            self.outs += 1
            new, txt = list(bs), f"flies out to {POSNAME[out[1]]}"
            if self.outs < 3:
                if out[2] == "A":
                    runs, new = bs[2] is not None, [None, bs[0], bs[1]]
                elif out[2] == "B" and bs[2]:
                    runs, new = 1, [bs[0], bs[1], None]
                    txt += " (sacrifice fly)"
        elif code == "GB":
            pos = out[1]
            new, txt = list(bs), f"grounds out to {POSNAME[pos]}"
            if self.outs == 2:
                self.outs = 3
            else:
                rc = GB_TABLE[tuple(i + 1 for i in range(3) if bs[i])]["ABC".index(out[2])]
                self.outs += 2 if rc == 2 else 1
                if rc == 2:
                    txt = f"grounds into a double play ({pos})"
                    if self.outs < 3:
                        runs, new = bs[2] is not None, [None, None, bs[1]]
                elif rc == 4:
                    txt = f"reaches on a fielder's choice ({pos})"
                    if self.outs < 3:
                        runs, new = bs[2] is not None, [batter, None, bs[1]]
                elif rc == 3 or (rc == 5 and pos in ("2b", "ss")):
                    if self.outs < 3:
                        runs, new = bs[2] is not None, [None, bs[0], bs[1]]
                elif rc == 6 and pos in ("1b", "2b") and self.outs < 3:
                    new = [None, None, bs[1]]
        self.bases = new
        return int(runs), txt


# ----------------------------------------------------------------------------- real seasons
CREDIT = ("The information used here was obtained free of charge from and is copyrighted by Retrosheet. "
          "Interested parties may contact Retrosheet at 20 Sunset Rd., Newark, DE 19711.")
ERA_TEAMS = {  # Retrosheet id -> (city, nickname, primary, secondary), 1986-era names
    "BAL": ("Baltimore", "Orioles", "#DF4601", "#000000"), "BOS": ("Boston", "Red Sox", "#BD3039", "#0C2340"),
    "CAL": ("California", "Angels", "#BA0021", "#003263"), "CHA": ("Chicago", "White Sox", "#0C2340", "#C8102E"),
    "CLE": ("Cleveland", "Indians", "#E31937", "#0C2340"), "DET": ("Detroit", "Tigers", "#0C2340", "#FA4616"),
    "KCA": ("Kansas City", "Royals", "#004687", "#BD9B60"), "MIL": ("Milwaukee", "Brewers", "#12284B", "#FFC52F"),
    "MIN": ("Minnesota", "Twins", "#002B5C", "#D31145"), "NYA": ("New York", "Yankees", "#0C2340", "#FFFFFF"),
    "OAK": ("Oakland", "Athletics", "#003831", "#EFB21E"), "SEA": ("Seattle", "Mariners", "#0C2C56", "#FFC425"),
    "TEX": ("Texas", "Rangers", "#003278", "#C0111F"), "TOR": ("Toronto", "Blue Jays", "#134A8E", "#E8291C"),
    "ATL": ("Atlanta", "Braves", "#CE1141", "#13274F"), "CHN": ("Chicago", "Cubs", "#0E3386", "#CC3433"),
    "CIN": ("Cincinnati", "Reds", "#C6011F", "#000000"), "HOU": ("Houston", "Astros", "#F4871E", "#002D62"),
    "LAN": ("Los Angeles", "Dodgers", "#005A9C", "#FFFFFF"), "MON": ("Montreal", "Expos", "#003DA5", "#E31937"),
    "NYN": ("New York", "Mets", "#002D72", "#FF5910"), "PHI": ("Philadelphia", "Phillies", "#E81828", "#002D72"),
    "PIT": ("Pittsburgh", "Pirates", "#27251F", "#FDB827"), "SDN": ("San Diego", "Padres", "#4B2E1E", "#FEC325"),
    "SFN": ("San Francisco", "Giants", "#FD5A1E", "#27251F"), "SLN": ("St. Louis", "Cardinals", "#C41E3A", "#0C2340"),
}


def _rates(d, n):
    n = max(n, 1)
    return {"K": d["k"] / n, "BB": (d["w"] + d["hbp"]) / n, "HR": d["hr"] / n, "3B": d["t"] / n,
            "2B": d["d"] / n, "1B": (d["h"] - d["d"] - d["t"] - d["hr"]) / n}


def _real_player(p, league, pitcher):
    n = p["bfp"] if pitcher else p["pa"]
    pr, m = _rates(p, n), (150 if pitcher else 60)       # regress small samples toward league average
    rates = {k: (pr[k] * n + m * league[k]) / (n + m) for k in pr}
    card = make_card(rates, random.Random(zlib.crc32(p["id"].encode())))
    if pitcher:
        info = f"{p['er'] * 27 / max(p['ipouts'], 1):.2f} ERA"
    else:
        info = f"{p['h'] / max(p['ab'], 1):.3f}".lstrip("0") + f", {p['hr']} HR"
    run = 8 if pitcher else 8 + min(9, (p.get("sb", 0) + 4 * p["t"]) // 6)   # speed from steals + triples
    return Player(p["name"], card, pitcher, info, run)


def load_season(path):
    data = json.load(open(path, encoding="utf-8"))
    lb, lp = data["league"]["bat"], data["league"]["pit"]
    lbr, lpr = _rates(lb, lb["pa"]), _rates(lp, lp["bfp"])
    teams = []
    for tid, t in data["teams"].items():
        city, nick, c1, c2 = ERA_TEAMS.get(tid, (tid, tid, "#555555", "#FFFFFF"))
        teams.append({"city": city, "nick": nick, "c1": c1, "c2": c2,
                      "lineup": [_real_player(p, lbr, False) for p in t["lineup"]],
                      "rotation": [_real_player(p, lpr, True) for p in t["rotation"]],
                      "pen": [_real_player(p, lpr, True) for p in t["pen"]]})
    teams.sort(key=lambda t: (t["city"], t["nick"]))
    return teams, data["season"]


def load_teams():
    """Use season_*.json next to this script (or given on the command line); else fictional players."""
    here = os.path.dirname(os.path.abspath(__file__))
    paths = sys.argv[1:2] or sorted(glob.glob(os.path.join(here, "season_*.json")))
    if paths:
        return load_season(paths[0])
    return [make_team(*t) for t in TEAMS], None


# ----------------------------------------------------------------------------- GUI
def _lum(h):
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))
    f = lambda v: v / 12.92 if v <= .03928 else ((v + .055) / 1.055) ** 2.4
    return .2126 * f(r) + .7152 * f(g) + .0722 * f(b)


def _ratio(a, b):
    hi, lo = sorted((_lum(a), _lum(b)), reverse=True)
    return (hi + .05) / (lo + .05)


def ctext(c1, c2):
    """Readable text color on c1: the team's secondary if contrast is good, else black/white."""
    if _ratio(c1, c2) >= 3.5:
        return c2
    return "#ffffff" if _ratio(c1, "#ffffff") >= _ratio(c1, "#000000") else "#000000"


BASE_W, BASE_H = 1130, 700      # design size at 100% scale


class App:
    PIPS = {1: [(1, 1)], 2: [(0, 0), (2, 2)], 3: [(0, 0), (1, 1), (2, 2)],
            4: [(0, 0), (2, 0), (0, 2), (2, 2)], 5: [(0, 0), (2, 0), (1, 1), (0, 2), (2, 2)],
            6: [(0, 0), (2, 0), (0, 1), (2, 1), (0, 2), (2, 2)]}
    COLORS = {"HR": "#e55b5b", "3B": "#f0a04b", "2B": "#e8c84a", "1B": "#7fd06b",
              "BB": "#6bb7e8", "K": "#b0b0b0", "GO": "#d9c3a0", "FO": "#d9c3a0"}

    def __init__(self, root):
        self.root = root
        self.game, self.auto = None, False
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        self.s = max(1.0, min(3.5, round(min(sw * .94 / BASE_W, sh * .85 / BASE_H), 1)))
        self.teams, self.year = load_teams()
        root.title(f"CardBall {self.year}" if self.year else "CardBall")
        self.names = [f"{t['city']} {t['nick']}".strip() for t in self.teams]
        self.f_ui = tkfont.Font(family="Helvetica", size=11)
        self.f_mono = tkfont.Font(family="Courier", size=12, weight="bold")
        self.f_log = tkfont.Font(family="Helvetica", size=11)
        self.f_box = tkfont.Font(family="Courier", size=10)
        self.f_small = tkfont.Font(family="Helvetica", size=8)
        self.style = ttk.Style()

        top = ttk.Frame(root, padding=6)
        top.pack(fill="x")
        d = [n if n in self.names else self.names[i] for i, n in enumerate(("New York Mets", "Boston Red Sox"))]
        self.away_var, self.home_var = tk.StringVar(value=d[0]), tk.StringVar(value=d[1])
        self.sw = []
        for lbl, var in (("Away:", self.away_var), ("Home:", self.home_var)):
            ttk.Label(top, text=lbl).pack(side="left")
            cb = ttk.Combobox(top, textvariable=var, values=self.names, width=24, state="readonly", font=self.f_ui)
            cb.pack(side="left", padx=(4, 2))
            cb.bind("<<ComboboxSelected>>", lambda e: self.update_swatches())
            pair = [tk.Label(top, width=2) for _ in range(2)]   # primary / secondary color swatches
            for p in pair:
                p.pack(side="left")
            ttk.Label(top, text=" ").pack(side="left")
            self.sw.append(pair)
        ttk.Button(top, text="New Game", command=self.new_game).pack(side="left", padx=6)
        ttk.Button(top, text="Random Matchup" if self.year else "Re-roll Teams", command=self.reroll).pack(side="left")

        sb = tk.Frame(root)
        sb.pack(fill="x", padx=6)
        self.score = [tk.Label(sb, font=self.f_mono, justify="left", anchor="w", bg="#101820", fg="#f2c94c")
                      for _ in range(4)]
        for l in self.score:
            l.pack(fill="x")

        mid = ttk.Frame(root, padding=6)
        mid.pack(fill="both", expand=True)
        left = ttk.Frame(mid)
        left.pack(side="left", anchor="n")
        self.canvas = tk.Canvas(left, bg="#2e6b34", highlightthickness=0)
        self.canvas.pack()
        self.matchup = tk.Label(left, font=self.f_ui, justify="left")
        self.matchup.pack(anchor="w", pady=4)
        self.roll = tk.Label(left, font=self.f_box, fg="#555", justify="left")
        self.roll.pack(anchor="w")

        right = ttk.Frame(mid)
        right.pack(side="left", fill="both", expand=True, padx=8)
        self.log = tk.Text(right, width=44, height=12, wrap="word", font=self.f_log)
        self.log.pack(fill="both", expand=True)
        self.box = tk.Text(right, width=44, height=10, font=self.f_box, bg="#f4f4f4")
        self.box.pack(fill="x", pady=(6, 0))
        self.cards = tk.Canvas(mid, bg="#1d2b22", highlightthickness=0)
        self.cards.pack(side="left", anchor="n")

        bot = ttk.Frame(root, padding=6)
        bot.pack(fill="x")
        for text, cmd in [("Next Batter", self.next_pa), ("Finish Half-Inning", self.half),
                          ("Auto-Play \u25b6/\u23f8", self.toggle_auto), ("Sim To End", self.sim_end)]:
            ttk.Button(bot, text=text, command=cmd).pack(side="left", padx=3)
        ttk.Label(bot, text="Auto speed:").pack(side="left", padx=(12, 2))
        self.speed = tk.Scale(bot, from_=50, to=1000, orient="horizontal", showvalue=False, length=120)
        self.speed.set(350)
        self.speed.pack(side="left")
        ttk.Button(bot, text="Size +", command=lambda: self.change_scale(.2)).pack(side="right", padx=3)
        self.size_lbl = ttk.Label(bot, text="")
        self.size_lbl.pack(side="right")
        ttk.Button(bot, text="Size \u2212", command=lambda: self.change_scale(-.2)).pack(side="right", padx=3)
        if self.year:
            self.credit = tk.Label(root, font=self.f_small, fg="#555", anchor="w", justify="left", text=CREDIT)
            self.credit.pack(fill="x", padx=8, pady=(0, 4))
        for mod in ("Command", "Control"):
            for key, d in (("plus", .2), ("equal", .2), ("minus", -.2)):
                try:
                    root.bind(f"<{mod}-{key}>", lambda e, d=d: self.change_scale(d))
                except tk.TclError:
                    pass
        self.apply_scale()
        self.new_game()

    # ---- scaling
    def F(self, size, bold=False):
        return ("Helvetica", max(6, int(size * self.s)), "bold" if bold else "normal")

    def change_scale(self, d):
        self.s = max(0.7, min(3.5, round(self.s + d, 1)))
        self.apply_scale()
        self.root.geometry("")          # let the window re-fit its contents

    def apply_scale(self):
        s = self.s
        self.f_ui.configure(size=int(11 * s))
        self.f_mono.configure(size=int(12 * s))
        self.f_log.configure(size=int(11 * s))
        self.f_box.configure(size=int(10 * s))
        self.f_small.configure(size=int(8 * s))
        if hasattr(self, "credit"):
            self.credit.config(wraplength=int(1080 * s))
        for st in ("TButton", "TLabel"):
            self.style.configure(st, font=self.f_ui)
        self.style.configure("TButton", padding=int(3 * s))
        self.root.option_add("*TCombobox*Listbox.font", self.f_ui)
        self.canvas.config(width=int(250 * s), height=int(250 * s))
        self.cards.config(width=int(436 * s), height=int(445 * s))
        self.matchup.config(wraplength=int(250 * s))
        self.roll.config(wraplength=int(250 * s))
        self.speed.config(length=int(120 * s), width=int(14 * s), sliderlength=int(24 * s))
        self.size_lbl.config(text=f" {int(s * 100)}% ")
        if self.game:
            self.refresh()

    # ---- game control
    def reroll(self):
        if self.year:
            a, h = random.sample(self.names, 2)
            self.away_var.set(a)
            self.home_var.set(h)
        else:
            self.teams = [make_team(*t) for t in TEAMS]
        self.new_game()

    def team(self, var):
        return self.teams[self.names.index(var.get())]

    def update_swatches(self):
        for var, pair in zip((self.away_var, self.home_var), self.sw):
            t = self.team(var)
            pair[0].config(bg=t["c1"])
            pair[1].config(bg=t["c2"])

    def new_game(self):
        self.auto = False
        a, h = self.team(self.away_var), self.team(self.home_var)
        if a is h:
            self.home_var.set(self.names[(self.names.index(self.away_var.get()) + 1) % len(self.names)])
            h = self.team(self.home_var)
        self.update_swatches()
        self.game = Game(a, h)
        self.log.delete("1.0", "end")
        self.say([f"Play ball! {a['city']} {a['nick']} at {h['city']} {h['nick']}.",
                  f"SP: {self.game.pit[0].name} vs {self.game.pit[1].name}", "=== Top of inning 1 ==="])
        self.refresh()

    def say(self, lines, b=None):
        g = self.game
        for i in (0, 1):
            self.log.tag_configure(f"t{i}", foreground=g.t[i]["c1"])
        self.log.tag_configure("sys", foreground="#777777")
        for l in lines:
            tag = "sys" if l[:2] in ("==", "**", "--") else (f"t{b}" if b is not None else "")
            self.log.insert("end", l + "\n", tag)
        self.log.see("end")

    def next_pa(self):
        g = self.game
        if g.over:
            self.auto = False
            return
        b = g.bat
        self.say(g.step(), b)
        self.refresh()

    def half(self):
        g = self.game
        key = (g.inning, g.top)
        while not g.over and (g.inning, g.top) == key:
            b = g.bat
            self.say(g.step(), b)
        self.refresh()

    def sim_end(self):
        while not self.game.over:
            b = self.game.bat
            self.say(self.game.step(), b)
        self.refresh()

    def toggle_auto(self):
        self.auto = not self.auto
        if self.auto:
            self.tick()

    def tick(self):
        if self.auto and not self.game.over:
            self.next_pa()
            self.root.after(self.speed.get(), self.tick)

    # ---- drawing
    def refresh(self):
        g = self.game
        n = max(9, len(g.line[0]), len(g.line[1]) if g.line[1] else 0)
        hdr = f"{'':<22}" + "".join(f"{i + 1:>3}" for i in range(n)) + "   R  H"
        rows = []
        for i in (0, 1):
            cells = "".join(f"{(g.line[i][k] if k < len(g.line[i]) else ''):>3}" for k in range(n))
            rows.append(f"{g.t[i]['nick'][:20]:<22}{cells}  {g.runs(i):>2} {g.hits[i]:>2}")
        state = "FINAL" if g.over else f"{'Top' if g.top else 'Bot'} {g.inning}  Outs: {g.outs}"
        for lab, txt in zip(self.score, [hdr] + rows + [state]):
            lab.config(text=txt)
        for i in (0, 1):
            self.score[1 + i].config(bg=g.t[i]["c1"], fg=ctext(g.t[i]["c1"], g.t[i]["c2"]))
        self.draw_field()
        self.draw_card()
        b, f = g.bat, 1 - g.bat
        if not g.over:
            nb = g.t[b]["lineup"][g.spot[b]]
            self.matchup.config(text=f"At bat: {nb.name}  {nb.info}\nPitching: {g.pit[f].name}  {g.pit[f].info}  (BF {g.bf[f]}, R {g.pruns[f]})")
        else:
            self.matchup.config(text="Game over.")
        self.roll.config(text=g.last_roll)
        self.box.delete("1.0", "end")
        for i in (0, 1):
            t = g.t[i]
            self.box.tag_configure(f"t{i}", background=t["c1"], foreground=ctext(t["c1"], t["c2"]))
            self.box.insert("end", f"{t['city'] + ' ' + t['nick']:<44}\n", f"t{i}")
            self.box.insert("end", f"{'':<18}{'AB':>3}{'H':>3}{'HR':>3}{'RBI':>3}{'BB':>3}\n")
            for p in g.t[i]["lineup"]:
                self.box.insert("end", p.line() + "\n")
        self.box.see("1.0")

    def draw_field(self):
        c, s = self.canvas, self.s
        c.delete("all")
        base = {"home": (125, 215), "1": (205, 135), "2": (125, 55), "3": (45, 135)}
        pts = {k: (x * s, y * s) for k, (x, y) in base.items()}
        c.create_polygon(*pts["home"], *pts["1"], *pts["2"], *pts["3"], fill="#b5793e",
                         outline="white", width=max(1, int(2 * s)))
        for i, k in enumerate(("1", "2", "3")):
            x, y = pts[k]
            occ = self.game.bases[i]
            r = 10 * s
            bt = self.game.t[self.game.bat]
            c.create_rectangle(x - r, y - r, x + r, y + r, fill=bt["c1"] if occ else "white",
                               outline=bt["c2"] if occ else "black", width=max(1, int(3 * s)) if occ else 1)
            if occ:
                c.create_text(x, y - 22 * s, text=occ.name.split()[-1], fill="white", font=self.F(9, True))
        c.create_polygon(125 * s, 205 * s, 135 * s, 215 * s, 125 * s, 225 * s, 115 * s, 215 * s, fill="white")
        for i in range(3):
            c.create_oval((10 + i * 22) * s, 10 * s, (28 + i * 22) * s, 28 * s,
                          fill="red" if i < self.game.outs else "#222", outline="white")
        c.create_text(60 * s, 40 * s, text="OUTS", fill="white", font=self.F(8))

    def die(self, c, x, y, v, fill="white", pip="black", size=46):
        s = self.s
        x, y, size = x * s, y * s, size * s
        c.create_rectangle(x, y, x + size, y + size, fill=fill, outline="black", width=max(1, int(2 * s)))
        for px, py in self.PIPS[v]:
            cx, cy = x + size * (0.25 + 0.25 * px), y + size * (0.25 + 0.25 * py)
            r = 4 * s
            c.create_oval(cx - r, cy - r, cx + r, cy + r, fill=pip, outline=pip)

    def card_grid(self, c, x0, y0, player, title, cols, used, team, hit):
        """Draw a 3-column x 11-row card. hit = (col, row) of the rolled cell on the card that was used."""
        s = self.s
        X, Y, cw, ch = x0 * s, y0 * s, 58 * s, 24 * s
        fg = ctext(team["c1"], team["c2"])
        c.create_rectangle(X - 18 * s, Y, X + 3 * cw, Y + 28 * s, fill=team["c1"] if used else "#33403a",
                           outline=team["c2"] if used else "#33403a", width=max(1, int(2 * s)))
        c.create_text(X - 12 * s, Y + 8 * s, anchor="w", text=f"{title} \u00b7 {team['nick']}",
                      fill=fg if used else "#8a8a8a", font=self.F(8, True))
        c.create_text(X - 12 * s, Y + 20 * s, anchor="w", text=player.name,
                      fill=fg if used else "#8a8a8a", font=self.F(8))
        top = Y + 44 * s
        for j, n in enumerate(cols):
            c.create_text(X + j * cw + cw / 2, Y + 36 * s, text=str(n), font=self.F(9, True),
                          fill="#f2c94c" if hit and hit[0] == j else "#aaa")
        for r in range(11):
            c.create_text(X - 9 * s, top + r * ch + ch / 2, text=str(r + 2), fill="#aaa", font=self.F(8))
            for j in range(3):
                cell = player.card[j][r]
                x, yy, h = X + j * cw, top + r * ch, ch / len(cell)
                for k, (o, lo, hi) in enumerate(cell):
                    c.create_rectangle(x, yy + k * h, x + cw, yy + (k + 1) * h, outline="#1d2b22",
                                       fill=OUT_COLORS[o[0]] if used else "#3a4a40")
                    c.create_text(x + cw / 2, yy + k * h + h / 2, fill="black" if used else "#7d8c82",
                                  text=label(o) + (f" {lo}-{hi}" if len(cell) > 1 else ""),
                                  font=self.F(7 if len(cell) > 1 else 8, True))
        if used and hit:
            x, yy = X + hit[0] * cw, top + hit[1] * ch
            c.create_rectangle(x, yy, x + cw, yy + ch, outline="#ff1744", width=max(2, int(3 * s)))

    def draw_card(self):
        c, g, s = self.cards, self.game, self.s
        c.delete("all")
        last = g.last
        if last:
            batter, pitcher, bt = last["batter"], last["pitcher"], last["bt"]
        else:
            bt = g.bat
            batter, pitcher = g.t[bt]["lineup"][g.spot[bt]], g.pit[1 - bt]
        self.die(c, 10, 8, last["w"] if last else 1)
        self.die(c, 66, 8, last["r1"] if last else 1, "#c62828", "white")
        self.die(c, 122, 8, last["r2"] if last else 1, "#c62828", "white")
        cx, cy = 205 * s, 31 * s
        pts = [(cx + 26 * s * math.cos(math.radians(60 * k + 30)), cy + 26 * s * math.sin(math.radians(60 * k + 30)))
               for k in range(6)]
        c.create_polygon(pts, fill="#7e57c2", outline="white", width=max(1, int(2 * s)))
        c.create_text(cx, cy, fill="white", font=self.F(14, True), text=str(last["d20"]) if last and last["d20"] else "d20")
        if last:
            lines = [f"white {last['w']} \u2192 {'batter' if last['use_bat'] else 'pitcher'} col {last['w']}",
                     f"red {last['r1']}+{last['r2']} = {last['r1'] + last['r2']} \u2192 row {last['r1'] + last['r2']}",
                     f"d20 = {last['d20']}" if last["d20"] else "no split, no d20"]
        else:
            lines = ["white die: 1-3 batter, 4-6 pitcher", "red dice total = row", "d20 only for splits"]
        for i, t in enumerate(lines):
            c.create_text(240 * s, (16 + 17 * i) * s, anchor="w", text=t, fill="white" if i < 2 else "#f2c94c", font=self.F(9, i == 0))
        hit = (last["col"], last["row"]) if last else None
        ub = last["use_bat"] if last else True
        up = (not last["use_bat"]) if last else True
        self.card_grid(c, 26, 76, batter, "BATTER", (1, 2, 3), ub, g.t[bt], hit if ub and last else None)
        self.card_grid(c, 244, 76, pitcher, "PITCHER", (4, 5, 6), up, g.t[1 - bt], hit if up and last else None)
        c.create_text(218 * s, 424 * s, width=int(420 * s), fill="white", font=self.F(10, True),
                      text=last["text"] if last else "Roll the dice: click Next Batter")


if __name__ == "__main__":
    root = tk.Tk()
    App(root)
    root.mainloop()
