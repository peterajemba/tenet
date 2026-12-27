#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6"]
# ///
"""Render a rules graph (traits and rules, as in designer.md) as an interactive
HTML page, write it to a file and open it in the browser.

  render.py RULES.yaml [--about ABOUT.yaml] [--design DESIGN.yaml] [-o OUT.html] [--title TITLE] [--no-open]

Option descriptions are read from ABOUT.yaml, by default the file beside the rules named
<rules name>.about.yaml, when it exists.
The page is written to <temp dir>/designer/<rules name>.html, or <design name>.html with
--design, unless -o is given.
The checks from the Graph Design section run first; problems are printed and shown on the page.
With --design, one system's traits and decisions (Design File Format) are drawn on the graph, one view
for each lower-level entry, and the design file is checked against the rules.
"""

import argparse
import base64
import html
import json
import re
import sys
import tempfile
import webbrowser
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent

# Sizes, in drawing units.
NODE_W = 230      # width of a trait or a rule
TRAIT_H = 44      # height of a trait
HEAD_H = 38       # height of a rule's name row
ROW_H = 22        # height of one option row
GAP = 16          # space between two boxes in a column
LANE_H = 6        # height reserved for an arrow passing through a column
LANE_GAP = 8      # space next to a passing arrow
COL_GAP = 130     # space between columns
MARGIN = 24
BAND_HEAD = 40    # room for a level's name above its boxes
BAND_PAD = 14     # space inside a level's band, below its boxes
BAND_GAP = 18     # space between two bands


# Fonts embedded in the page, so it looks the same offline. Both are SIL Open Font License.
FONTS = [
    ("Inter", "400 600", "inter-latin.woff2"),
    ("Space Grotesk", "500 600", "space-grotesk-latin.woff2"),
]


def font_css():
    out = []
    for family, weight, file in FONTS:
        font_path = HERE / "fonts" / file
        if not font_path.exists():
            continue
        data = base64.b64encode(font_path.read_bytes()).decode()
        out.append(
            f"@font-face{{font-family:'{family}';font-style:normal;font-weight:{weight};"
            f"font-display:swap;src:url(data:font/woff2;base64,{data}) format('woff2')}}"
        )
    return "\n".join(out)


# YAML 1.1 reads yes/no as booleans. Keep them as the strings the rules mean.
class Loader(yaml.SafeLoader):
    pass


Loader.yaml_implicit_resolvers = {
    k: [r for r in v if r[0] != "tag:yaml.org,2002:bool"]
    for k, v in yaml.SafeLoader.yaml_implicit_resolvers.items()
}
Loader.add_implicit_resolver(
    "tag:yaml.org,2002:bool",
    re.compile(r"^(?:true|True|TRUE|false|False|FALSE)$"),
    list("tTfF"),
)


def as_list(v):
    return [str(x) for x in (v if isinstance(v, list) else [v])]


def as_cond(c):
    return {str(k): as_list(v) for k, v in (c or {}).items()}


def load(path):
    raw = yaml.load(Path(path).read_text(), Loader=Loader) or {}
    # Levels, broadest first: what one answer covers, such as the whole system or one subsystem.
    levels = {str(k): str(v or "") for k, v in (raw.get("levels") or {}).items()}
    level_of = lambda x: str(x["level"]) if x.get("level") is not None else None
    traits = {}
    for name, t in (raw.get("traits") or {}).items():
        t = t or {}
        traits[str(name)] = {
            "question": str(t.get("question", "")),
            "values": as_list(t.get("values", [])),
            "level": level_of(t),
        }
    rules = {}
    for name, r in (raw.get("rules") or {}).items():
        r = r or {}
        options = {}
        possible = {}
        for o, spec in (r.get("options") or {}).items():
            if isinstance(spec, dict) and "possible_when" in spec:
                pw = spec.get("possible_when")
                possible[str(o)] = as_cond(pw) if isinstance(pw, dict) else str(pw)
            w = spec.get("when") if isinstance(spec, dict) else None
            if isinstance(w, dict):
                w = as_cond(w)
            elif w is not None:
                w = str(w)
            options[str(o)] = w
        rules[str(name)] = {
            "question": str(r.get("question", "")),
            "applies_when": as_cond(r.get("applies_when")),
            "options": options,
            "possible_when": possible,
            "level": level_of(r),
        }
    return levels, traits, rules


def load_about(path):
    """rule -> option -> one-sentence description."""
    raw = yaml.load(Path(path).read_text(), Loader=Loader) or {}
    return {str(k): {str(o): str(t) for o, t in (v or {}).items()} for k, v in raw.items()}


def check_about(about, rules):
    probs = []
    for k, opts in about.items():
        if k not in rules:
            probs.append(f"about: {k} is not a rule")
            continue
        for o in opts:
            if o not in rules[k]["options"]:
                probs.append(f"about: {o} is not an option of {k}")
    return probs


def names_in(r):
    """Every trait or rule a rule names, in its applies_when or its options."""
    out = list(r["applies_when"])
    for w in list(r["options"].values()) + list(r.get("possible_when", {}).values()):
        if isinstance(w, dict):
            out += [n for n in w if n not in out]
    return out


def check(levels, traits, rules):
    """The checks of the Graph Design section. Returns a list of problems."""
    probs = []
    rank = {lv: i for i, lv in enumerate(levels)}
    for kind, items in (("trait", traits), ("rule", rules)):
        for n, x in items.items():
            if levels and x["level"] is None:
                probs.append(f"{kind} {n} has no level")
            elif x["level"] is not None and x["level"] not in rank:
                probs.append(f"{kind} {n}: {x['level']} is not a level")
    # One answer for a broad level cannot rest on something that differs inside it.
    for k, r in rules.items():
        if r["level"] not in rank:
            continue
        for n in names_in(r):
            x = traits.get(n) or rules.get(n)
            if x and x["level"] in rank and rank[x["level"]] > rank[r["level"]]:
                probs.append(f"{k} is a {r['level']} rule but reads {n}, which is per {x['level']}")
    option_names = {o for r in rules.values() for o in r["options"]}
    for n in sorted(traits.keys() & rules.keys()):
        probs.append(f"{n} is both a trait and a rule")
    for n in sorted(traits.keys() & option_names):
        probs.append(f"trait {n} has the same name as an option")

    def check_cond(where, cond):
        for n, vs in cond.items():
            if n in traits:
                allowed = traits[n]["values"]
            elif n in rules:
                allowed = list(rules[n]["options"])
            else:
                probs.append(f"{where}: {n} is not a trait or a rule")
                continue
            for v in vs:
                if v not in allowed:
                    probs.append(f"{where}: {v} is not a value of {n}")

    for k, r in rules.items():
        check_cond(f"{k} applies_when", r["applies_when"])
        opts = list(r["options"].items())
        for o, w in opts:
            where = f"{k}.{o}"
            if w is None:
                probs.append(f"{where} has no when")
            elif isinstance(w, str) and w not in ("ask", "otherwise"):
                probs.append(f"{where}: when must be a condition, ask or otherwise")
            elif isinstance(w, dict):
                if not w:
                    probs.append(f"{where} has an empty when")
                check_cond(where, w)
        for o, pw in r.get("possible_when", {}).items():
            where = f"{k}.{o} possible_when"
            if not isinstance(pw, dict) or not pw:
                probs.append(f"{where} must be a non-empty condition")
                continue
            for n in pw:
                if n in rules:
                    probs.append(f"{where} names the rule {n}; a limit names only traits")
            check_cond(where, pw)
        conds = [(o, w) for o, w in opts if isinstance(w, dict) and w]
        for i, (o1, w1) in enumerate(conds):
            for o2, w2 in conds[i + 1:]:
                if all(set(w1[n]) & set(w2[n]) for n in w1.keys() & w2.keys()):
                    probs.append(f"{k}: {o1} and {o2} can match the same values")
        defaults = [o for o, w in opts if w == "otherwise"]
        if len(defaults) > 1:
            probs.append(f"{k} has {len(defaults)} defaults: {', '.join(defaults)}")
        if defaults and opts[-1][0] != defaults[-1]:
            probs.append(f"{k}: the default {defaults[-1]} is not the last option")

    # The rules named in conditions never loop back to themselves.
    deps = {k: [n for n in names_in(r) if n in rules] for k, r in rules.items()}
    state = {}

    def visit(k, path):
        if state.get(k) == 1:
            probs.append("loop: " + " → ".join(path[path.index(k):] + [k]))
            return
        if state.get(k) == 2:
            return
        state[k] = 1
        for n in deps[k]:
            visit(n, path + [k])
        state[k] = 2

    for k in rules:
        visit(k, [])
    return probs


def load_design(path, levels):
    raw = yaml.load(Path(path).read_text(), Loader=Loader) or {}
    level_names = list(levels)
    top_level = level_names[0] if level_names else None

    def section(x):
        x = x or {}
        trait_vals = {}
        for t, a in (x.get("traits") or {}).items():
            a = a if isinstance(a, dict) else {"value": a}
            trait_vals[str(t)] = {k: str(a[k]).strip() for k in ("value", "by", "evidence") if a.get(k) is not None}
        decisions = {}
        for k, dec in (x.get("decisions") or {}).items():
            dec = dec if isinstance(dec, dict) else {"option": dec}
            decisions[str(k)] = {f: str(dec[f]).strip() for f in ("option", "deviation", "why") if dec.get(f) is not None}
        return trait_vals, decisions

    top = section(raw)  # the broadest level is at the top
    views = []
    by_level = raw.get("levels") or {}
    for lv in level_names[1:]:
        for name, x in (by_level.get(lv) or {}).items():
            t_vals, d = section(x)
            grouped = (x or {}).get("items") or [name]
            views.append({
                "name": str(name),
                "level": lv,
                "items": [str(n) for n in as_list(grouped)],
                "traits": {**top[0], **t_vals},
                "decisions": {**top[1], **d},
                "own": [list(t_vals), list(d)],
            })
    if not views:
        views.append({
            "name": top_level or "system",
            "level": top_level,
            "items": [],
            "traits": top[0],
            "decisions": top[1],
            "own": [[], []],
        })
    return {
        "rules": str(raw.get("rules", "")),
        "system": str(raw.get("system", "")),
        "top_level": top_level,
        "top": [list(top[0]), list(top[1])],
        "views": views,
    }


def walk(traits, rules, trait_vals, decisions):
    """The rules' decision for each rule, from the traits and the system's earlier decisions.
    state is skipped, waiting (a name it needs has no value or decision) or open (the rules can say)."""
    deps = {k: [n for n in names_in(r) if n in rules] for k, r in rules.items()}
    order, seen = [], set()

    def visit(k, stack=()):
        if k in seen or k in stack:
            return
        for n in deps[k]:
            visit(n, stack + (k,))
        seen.add(k)
        order.append(k)

    for k in rules:
        visit(k)
    out = {}

    def value(n):
        if n in traits:
            return (trait_vals.get(n) or {}).get("value")
        if out.get(n, {}).get("state") == "skipped":
            return None
        return (decisions.get(n) or {}).get("option")

    def test(cond):  # match, fail or unknown
        unknown = False
        for n, vs in cond.items():
            v = value(n)
            if v is None:
                unknown = True
            elif v not in vs:
                return "fail"
        return "unknown" if unknown else "match"

    for k in order:
        r = rules[k]
        if any(out.get(n, {}).get("state") == "skipped" for n in deps[k]):
            out[k] = {"state": "skipped", "why": "a rule it reads is skipped"}
            continue
        gate = test(r["applies_when"])
        if gate == "fail":
            out[k] = {"state": "skipped", "why": "applies_when does not match"}
            continue
        if gate == "unknown":
            out[k] = {"state": "waiting", "why": "applies_when needs an answer or decision"}
            continue
        ruled_out = [o for o, pw in r.get("possible_when", {}).items() if isinstance(pw, dict) and test(pw) == "fail"]
        possible = [o for o in r["options"] if o not in ruled_out]
        res = {"state": "open", "ruled_out": ruled_out, "rules": None}
        tests = {o: test(w) for o, w in r["options"].items() if isinstance(w, dict) and o in possible}
        matched = [o for o, t in tests.items() if t == "match"]
        if len(possible) == 1:
            res.update(rules=possible[0], how="the only possible option")
        elif not possible:
            res.update(how="no option is possible, so a person decides")
        elif matched:
            res.update(rules=matched[0], how="its condition matches")
        elif any(t == "unknown" for t in tests.values()):
            res.update(state="waiting", how="an option's condition needs an answer or decision")
        else:
            dflt = [o for o in possible if r["options"][o] == "otherwise"]
            if dflt:
                res.update(rules=dflt[0], how="the default, since no other condition matches")
            else:
                res.update(how="no condition matches and there is no default, so a person decides")
        out[k] = res
    return out


def check_design(des, traits, rules, levels):
    """The checks of the Design File Format section, for every view."""
    probs = []
    top_level = des.get("top_level") or "system"
    for v in des["views"]:
        st = v["status"]
        sections = [(top_level, top_level if levels else None, des["top"][0], des["top"][1])]
        if v["own"][0] or v["own"][1] or v["name"] != top_level:
            sections.append((v["name"], v.get("level"), v["own"][0], v["own"][1]))
        for sec, level, t_names, d_names in sections:
            for t in t_names:
                a = v["traits"][t]
                if t not in traits:
                    probs.append(f"design {sec}: {t} is not a trait")
                    continue
                if levels and traits[t]["level"] != level:
                    probs.append(f"design {sec}: {t} is a {traits[t]['level']} trait")
                if a.get("value") not in traits[t]["values"]:
                    probs.append(f"design {sec}: {a.get('value')} is not a value of {t}")
                if a.get("by") not in ("probe", "docs", "person", "guess"):
                    probs.append(f"design {sec}: {t} needs by: probe, docs, person or guess")
                if not a.get("evidence"):
                    probs.append(f"design {sec}: {t} has no evidence")
            for k in d_names:
                dec = v["decisions"][k]
                if k not in rules:
                    probs.append(f"design {sec}: {k} is not a rule")
                    continue
                if levels and rules[k]["level"] != level:
                    probs.append(f"design {sec}: {k} is a {rules[k]['level']} rule")
                if dec.get("option") not in rules[k]["options"]:
                    probs.append(f"design {sec}: {dec.get('option')} is not an option of {k}")
        for k, s in st.items():
            dec = v["decisions"].get(k)
            tag = f"design {v['name']}: {k}"
            if s["state"] == "skipped":
                if dec:
                    probs.append(f"{tag} is skipped but has a decision")
                continue
            if not dec:
                if s["state"] == "open":
                    probs.append(f"{tag} applies but has no decision")
                continue
            o = dec.get("option")
            if o in s.get("ruled_out", []):
                probs.append(f"{tag}: {o} is ruled out by its possible_when; fix the trait first")
            elif s["state"] == "open" and s["rules"] and o != s["rules"] and not dec.get("deviation"):
                probs.append(f"{tag}: the rules decide {s['rules']}, so {o} needs a deviation")
            elif s["state"] == "open" and not s["rules"] and not dec.get("why"):
                probs.append(f"{tag}: the rules leave this to a person, so the decision needs a why")
    return sorted(set(probs), key=probs.index)


def build_edges(traits, rules):
    """One arrow for each (name, rule) pair, with what the rule uses it for."""
    edges = {}

    def edge(src, dst):
        key = f"{src}>{dst}"
        return edges.setdefault(key, {"id": "e:" + key, "src": src, "dst": dst, "gate": None, "selects": [], "limits": []})

    known = traits.keys() | rules.keys()
    for k, r in rules.items():
        for n, vs in r["applies_when"].items():
            if n in known and n != k:
                edge(n, k)["gate"] = vs
        for o, w in r["options"].items():
            if isinstance(w, dict):
                for n, vs in w.items():
                    if n in known and n != k:
                        edge(n, k)["selects"].append({"o": o, "v": vs})
        for o, pw in r.get("possible_when", {}).items():
            if isinstance(pw, dict):
                for n, vs in pw.items():
                    if n in known and n != k:
                        edge(n, k)["limits"].append({"o": o, "v": vs})
    return list(edges.values())


def pava(xs):
    """The closest non-decreasing sequence to xs (least squares)."""
    blocks = []
    for x in xs:
        blocks.append([x, 1])
        while len(blocks) > 1 and blocks[-2][0] / blocks[-2][1] > blocks[-1][0] / blocks[-1][1]:
            s, c = blocks.pop()
            blocks[-1][0] += s
            blocks[-1][1] += c
    out = []
    for s, c in blocks:
        out += [s / c] * c
    return out


def layout(levels, traits, rules, edges):
    """Columns: traits first, then rules by how many rules they wait on.
    Arrows that skip a column get a lane through it, so they never pass under a box."""
    nid = lambda n: ("t:" if n in traits else "r:") + n
    nodes = {}
    for t in traits:
        nodes["t:" + t] = {"id": "t:" + t, "kind": "t", "name": t, "h": TRAIT_H, "col": 0, "level": traits[t]["level"]}

    deps = {k: [e["src"] for e in edges if e["dst"] == k and e["src"] in rules] for k in rules}
    depth = {}

    def get_depth(k, seen=()):
        if k in depth:
            return depth[k]
        if k in seen:  # a loop: the checks report it
            return 0
        d = 0 if not deps[k] else 1 + max(get_depth(s, seen + (k,)) for s in deps[k])
        depth[k] = d
        return d

    for k, r in rules.items():
        h = HEAD_H + len(r["options"]) * ROW_H + 8
        nodes["r:" + k] = {"id": "r:" + k, "kind": "r", "name": k, "h": h, "col": 1 + get_depth(k), "level": r["level"]}

    # Each arrow becomes a chain of points, one per column it crosses.
    chains = {}
    for e in edges:
        u, v = nid(e["src"]), "r:" + e["dst"]
        chain = [u]
        for c in range(nodes[u]["col"] + 1, nodes[v]["col"]):
            lane = f"x:{e['id']}:{c}"
            nodes[lane] = {"id": lane, "kind": "x", "h": LANE_H, "col": c, "level": nodes[v]["level"]}
            chain.append(lane)
        chains[e["id"]] = chain + [v]

    # Each level is a band across the page, broadest on top; without levels there is one band.
    rank = {lv: i for i, lv in enumerate(levels)}
    for n in nodes.values():
        n["band"] = rank.get(n["level"], len(levels)) if levels else 0
    nbands = (len(levels) + 1) if levels else 1

    ncols = max(n["col"] for n in nodes.values()) + 1 if nodes else 1
    cols = [[n for n in nodes if nodes[n]["col"] == c] for c in range(ncols)]
    preds = {n: [] for n in nodes}
    succs = {n: [] for n in nodes}
    for chain in chains.values():
        for a, b in zip(chain, chain[1:]):
            succs[a].append(b)
            preds[b].append(a)

    # Order each column to cut crossings: move each box toward the average place of its neighbours.
    def positions():
        return {n: i for col in cols for i, n in enumerate(col)}

    def crossings(pos):
        total = 0
        for col in cols[:-1]:
            segs = [(pos[a], pos[b]) for a in col for b in succs[a]]
            for i in range(len(segs)):
                for j in range(i + 1, len(segs)):
                    if (segs[i][0] - segs[j][0]) * (segs[i][1] - segs[j][1]) < 0:
                        total += 1
        return total

    pos = positions()
    best, best_x = [c[:] for c in cols], crossings(pos)
    for it in range(16):
        down = it % 2 == 0
        for c in (range(1, ncols) if down else range(ncols - 2, -1, -1)):
            near = preds if down else succs
            key = {n: (sum(pos[m] for m in near[n]) / len(near[n]) if near[n] else pos[n]) for n in cols[c]}
            cols[c].sort(key=lambda n: (nodes[n]["band"], key[n]))
            for i, n in enumerate(cols[c]):
                pos[n] = i
        x = crossings(pos)
        if x < best_x:
            best, best_x = [c[:] for c in cols], x
    cols = best

    # Heights: pull each box toward its neighbours, keep the order and the gaps.
    def sep(a, b):
        return LANE_GAP if "x" in (nodes[a]["kind"], nodes[b]["kind"]) else GAP

    # A column cut into its bands: the boxes of one level in one column.
    segs = [[[n for n in col if nodes[n]["band"] == b] for col in cols] for b in range(nbands)]

    def stack(seg):
        return sum(nodes[n]["h"] for n in seg) + sum(sep(a, b) for a, b in zip(seg, seg[1:]))

    band_h = [max((stack(seg) for seg in segs[b]), default=0) for b in range(nbands)]
    band_top, y = [], MARGIN
    for b in range(nbands):
        if levels and band_h[b]:
            y += BAND_HEAD
        band_top.append(y)
        if band_h[b]:
            y += band_h[b] + (BAND_PAD + BAND_GAP if levels else 0)

    for b in range(nbands):
        for seg in segs[b]:
            y = band_top[b]
            for i, n in enumerate(seg):
                nodes[n]["y"] = y
                y += nodes[n]["h"] + (sep(n, seg[i + 1]) if i + 1 < len(seg) else 0)

    centre = lambda n: nodes[n]["y"] + nodes[n]["h"] / 2
    for it in range(40):
        down = it % 2 == 0
        for c in (range(ncols) if down else range(ncols - 1, -1, -1)):
            for b in range(nbands):
                col = segs[b][c]
                if not col:
                    continue
                near = preds if down else succs
                want = [sum(centre(m) for m in near[n]) / len(near[n]) if near[n] else centre(n) for n in col]
                offs, acc = [], 0
                for i, n in enumerate(col):
                    offs.append(acc)
                    acc += nodes[n]["h"] + (sep(n, col[i + 1]) if i + 1 < len(col) else 0)
                fit = pava([w - nodes[n]["h"] / 2 - o for w, n, o in zip(want, col, offs)])
                if levels:  # stay inside the band
                    lo, hi = band_top[b], band_top[b] + band_h[b] - acc
                    fit = [min(max(f, lo), hi) for f in fit]
                for n, f, o in zip(col, fit, offs):
                    nodes[n]["y"] = f + o

    if not levels:
        top = min(n["y"] for n in nodes.values()) if nodes else 0
        for n in nodes.values():
            n["y"] += MARGIN - top
    for n in nodes.values():
        n["x"] = MARGIN + n["col"] * (NODE_W + COL_GAP)
        n["w"] = NODE_W
    width = 2 * MARGIN + ncols * NODE_W + (ncols - 1) * COL_GAP
    height = max((n["y"] + n["h"] for n in nodes.values()), default=0) + MARGIN

    # Where each arrow leaves and enters a box: spread along the side, in the order of the other end.
    ports = {}
    for n, nd in nodes.items():
        if nd["kind"] == "x":
            continue
        outs = sorted((e for e in edges if chains[e["id"]][0] == n), key=lambda e: centre(chains[e["id"]][1]))
        ins = sorted((e for e in edges if chains[e["id"]][-1] == n), key=lambda e: centre(chains[e["id"]][-2]))
        pad = 12 if nd["kind"] == "r" else 10
        for side, group in (("out", outs), ("in", ins)):
            for i, e in enumerate(group):
                if len(group) == 1:
                    y = nd["y"] + (HEAD_H / 2 + 4 if nd["kind"] == "r" and side == "in" else nd["h"] / 2)
                else:
                    y = nd["y"] + pad + (nd["h"] - 2 * pad) * i / (len(group) - 1)
                x = nd["x"] + nd["w"] if side == "out" else nd["x"]
                ports.setdefault(e["id"], {})[side] = (x, y)

    for e in edges:
        chain = chains[e["id"]]
        pts = [ports[e["id"]]["out"]]
        for lane in chain[1:-1]:
            ln = nodes[lane]
            pts += [(ln["x"], centre(lane)), (ln["x"] + NODE_W, centre(lane))]
        end = ports[e["id"]]["in"]
        pts.append((end[0] - 2, end[1]))
        d = f"M{pts[0][0]:.1f} {pts[0][1]:.1f}"
        for i in range(1, len(pts)):
            (ax, ay), (bx, by) = pts[i - 1], pts[i]
            if i % 2 == 0:  # straight run through a lane
                d += f"L{bx:.1f} {by:.1f}"
            else:
                dx = (bx - ax) / 2
                d += f"C{ax + dx:.1f} {ay:.1f} {bx - dx:.1f} {by:.1f} {bx:.1f} {by:.1f}"
        e["path"] = d

    boxes = [
        {k: round(v, 1) if isinstance(v, float) else v for k, v in n.items() if k not in ("col", "band")}
        for n in nodes.values()
        if n["kind"] != "x"
    ]
    names = list(levels) + ["no level"]
    bands = [
        {"name": names[b], "about": levels.get(names[b], ""), "x": MARGIN / 2, "w": width - MARGIN,
         "y": band_top[b] - BAND_HEAD + 6, "h": band_h[b] + BAND_HEAD - 6 + BAND_PAD}
        for b in range(nbands)
        if levels and band_h[b]
    ]
    height = max([height] + [bd["y"] + bd["h"] + MARGIN / 2 for bd in bands])
    return boxes, bands, width, height


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("rules", help="YAML file with traits and rules")
    ap.add_argument("--about", help="YAML file with option descriptions (default: <rules name>.about.yaml beside it)")
    ap.add_argument("--design", help="YAML file with one system's traits and decisions, drawn on the graph")
    ap.add_argument("-o", "--out", help="where to write the HTML page")
    ap.add_argument("--title", help="page title (default: the rules file's name)")
    ap.add_argument("--no-open", action="store_true", help="write the page but do not open it")
    a = ap.parse_args()

    levels, traits, rules = load(a.rules)
    problems = check(levels, traits, rules)
    rules_path = Path(a.rules)
    about_path = Path(a.about) if a.about else rules_path.with_name(rules_path.stem + ".about.yaml")
    about = {}
    if about_path.exists():
        about = load_about(about_path)
        problems += check_about(about, rules)
    elif a.about:
        sys.exit(f"no such file: {about_path}")
    design = None
    if a.design:
        design = load_design(a.design, levels)
        for v in design["views"]:
            v["status"] = walk(traits, rules, v["traits"], v["decisions"])
        problems += check_design(design, traits, rules, levels)
    for p in problems:
        print("check:", p, file=sys.stderr)
    edges = build_edges(traits, rules)
    boxes, bands, width, height = layout(levels, traits, rules, edges)

    title = a.title or Path(a.rules).stem.replace("_", " ").replace("-", " ").capitalize()
    if design and not a.title:
        title = f"{design['system'] or Path(a.design).stem} on {title.lower()}"
    data = {
        "traits": traits,
        "rules": rules,
        "about": about,
        "design": design,
        "levels": levels,
        "bands": bands,
        "nodes": boxes,
        "edges": edges,
        "width": width,
        "height": height,
        "problems": problems,
    }
    page = (HERE / "template.html").read_text()
    page = page.replace("/*DATA*/null", json.dumps(data).replace("</", "<\\/"))
    page = page.replace("{{TITLE}}", html.escape(title))
    page = page.replace("/*FONTS*/", font_css())

    stem = Path(a.design).name.split(".")[0] if a.design else Path(a.rules).stem
    out = Path(a.out) if a.out else Path(tempfile.gettempdir()) / "designer" / (stem + ".html")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page)
    uri = out.resolve().as_uri()
    print(uri)
    if not a.no_open:
        webbrowser.open(uri)


if __name__ == "__main__":
    main()
