#!/usr/bin/env python3
"""Render the checklist's views from checklist.json, the one source: the block in README.md and all of PRODUCTS.md.

  python3 scripts/render.py             validate checklist.json, then rewrite both views
  python3 scripts/render.py --check     exit 1 if the record is invalid or a view is stale (CI runs this)
  python3 scripts/render.py --stale 90  list products whose evidence was read more than 90 days ago

Standard library only. Edit checklist.json, never the generated text.
"""
import json
import re
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RECORD, README, PRODUCTS = ROOT / "checklist.json", ROOT / "README.md", ROOT / "PRODUCTS.md"
START, END = "<!-- checklist:start -->", "<!-- checklist:end -->"
ID = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*(?:\.[a-z0-9]+(?:-[a-z0-9]+)*)*\Z")
HTTPS = re.compile(r"^https://[^\s\x00-\x1f\x7f]+\Z")
ENTITY = re.compile(r"&(?=#?\w+;)")  # a page would show &copy; as ©
VERDICTS = {"yes", "partial", "no", "unknown", "na"}
MARK = {"yes": "✓", "partial": "◐", "no": "✗", "unknown": "?", "na": "n/a"}
TIERS = {"price": {"free": 100, "low": 80, "mid": 55, "high": 30, "sales": 15},
         "adoption": {"leader": 100, "strong": 75, "growing": 50, "niche": 25},
         "open": {"open": 100, "source-available": 50, "closed": 20}}
LABEL = {"price": {"free": "Free to start", "low": "Low", "mid": "Mid", "high": "High", "sales": "Sales-led"},
         "adoption": {"leader": "Leader", "strong": "Strong", "growing": "Growing", "niche": "Niche"},
         "open": {"open": "Open source", "source-available": "Source-available", "closed": "Closed"}}
QUALITY = ("tested", "probe", "bench")
# What a page cannot hold: a carriage return, which is read back as another line end, or half a character (an emoji cut in two).
UNSAFE = re.compile("[\r\ud800-\udfff]")


def texts(*names):
    return dict.fromkeys(names, str)


# What the views read, and its kind: str is text, int a number from 0 to 100, "*" any key. A "?" marks what may be left out.
SHAPE = {
    **texts("name", "version", "read", "lead"), "levels": {"*": str}, "columns": {"*": str}, "priorities": {"*": str},
    "groups": [texts("id", "name")],
    "access": {"lead": str, "order": [str], "props": [str], "routes": {"*": texts("name", "means", "why")}},
    "score": {"weights": {"*": int}, "route_points": {"*": int}, "min_known": int, "quality_cap": int, "rules": [str]},
    "categories": [{**texts("id", "name", "group", "priority", "question", "what"), "components": [
        {**texts("id", "name", "what", "priority?"), "elements": [
            {**texts("id", "name", "what", "open", "closed", "pick", "why"), "links?": [str], "tools?": [str], "alts?": [str]}]}]}],
    "tools": {"*": {**texts("name", "url", "read"), "routes": {"*": texts("v")}, "price": texts("tier"), "adoption": texts("tier"),
                    "open": texts("tier"), "quality?": {f"{k}?": int for k in QUALITY}}},
    "identity?": {**texts("lead", "rule", "footer"), "kinds": [{**texts("name", "where", "question"), "items": [str]}]},
    "examples?": [texts("name", "maker", "reached_by", "exposes", "src")], "notes?": [str]}
KIND = {str: "text", int: "a number from 0 to 100", list: "a list", dict: "an object"}


def misfits(x, shape, where="record"):
    """Each value that is missing or of the wrong kind, as a plain sentence that says where it is."""
    kind = shape if isinstance(shape, type) else type(shape)
    if x is None:
        return [f"{where}: missing"]
    if not (type(x) in (int, float) and 0 <= x <= 100 if kind is int else isinstance(x, kind)):
        return [f"{where}: must be {KIND[kind]}, not {ascii(x)[:40]}"]
    if kind is list:
        return [m for i, v in enumerate(x) for m in misfits(v, shape[0], f"{where}[{i}]")]
    if kind is dict and "*" in shape:
        return [m for k, v in x.items() for m in misfits(v, shape["*"], f"{where}.{k}")]
    if kind is dict:
        fields = [(k.rstrip("?"), inner) for k, inner in shape.items() if k[-1] != "?" or x.get(k[:-1])]
        return [m for k, inner in fields for m in misfits(x.get(k), inner, f"{where}.{k}")]
    return []


def is_day(text):
    """True for a real calendar day written YYYY-MM-DD, the form --stale reads, that has come (or comes tomorrow: time zones)."""
    try:
        return bool(re.match(r"^\d{4}-\d{2}-\d{2}$", text) and date.fromisoformat(text) <= date.today() + timedelta(days=1))
    except ValueError:
        return False


def cols(rec):
    return list(rec["access"]["order"]) + list(rec["access"]["props"])


def elements(rec):
    return [(c, m, e) for c in rec["categories"] for m in c["components"] for e in m["elements"]]


def problems(rec):
    """Everything wrong with the record, as plain sentences. An empty list means it is valid."""
    out, seen = misfits(rec, SHAPE), set()
    if out:
        return out
    for key in ("name", "version", "read", "lead", "levels", "columns", "priorities", "groups", "access", "score",
                "categories", "tools"):
        if not rec.get(key):
            out.append(f"record: no {key}")
    if out:
        return out

    def walk(x, where):
        if isinstance(x, str):
            if "\u2014" in x or "\u2013" in x:
                out.append(f"{where}: an em or en dash")
            if UNSAFE.search(x) or START in x or END in x:
                out.append(f"{where}: a carriage return, half a character or a checklist marker")
        elif isinstance(x, dict):
            for k, v in x.items():
                walk(k, f"{where}.{k}")
                walk(v, f"{where}.{k}")
        elif isinstance(x, list):
            for i, v in enumerate(x):
                walk(v, f"{where}[{i}]")

    walk(rec, "record")
    groups, tools = {g["id"] for g in rec["groups"]}, rec["tools"]
    if len(groups) < len(rec["groups"]):
        out.append("groups: an id is repeated")

    def ident(value, parent=None):
        if not isinstance(value, str) or not ID.match(value) or value in seen:
            out.append(f"bad or repeated id {value!r}")
        elif parent and not value.startswith(parent + "."):
            out.append(f"id {value} is not under {parent}")
        seen.add(value)

    for c in rec["categories"]:
        ident(c.get("id"))
        if c.get("group") not in groups or c.get("priority") not in rec["priorities"]:
            out.append(f"{c.get('id')}: unknown group or priority")
        if not c.get("components"):
            out.append(f"{c.get('id')}: no components")
        for m in c.get("components") or []:
            ident(m.get("id"), c["id"])
            if m.get("priority") and m["priority"] not in rec["priorities"]:
                out.append(f"{m.get('id')}: unknown priority")
            if not m.get("elements"):
                out.append(f"{m.get('id')}: no elements")
            for f in ("name", "what"):
                if not str(m.get(f) or "").strip():
                    out.append(f"{m.get('id')}.{f}: empty")
            for e in m.get("elements") or []:
                ident(e.get("id"), m["id"])
                for f in ("name", "what", "open", "closed", "pick", "why"):
                    if not str(e.get(f) or "").strip():
                        out.append(f"{e.get('id')}.{f}: empty")
                out += [f"{e['id']}: link {u!r} is not https" for u in e.get("links") or [] if not HTTPS.match(u)]
                out += [f"{e['id']}: names {s!r}, not in tools" for s in (e.get("tools") or []) + (e.get("alts") or [])
                        if s not in tools]
        for f in ("name", "question", "what"):
            if not str(c.get(f) or "").strip():
                out.append(f"{c.get('id')}.{f}: empty")
    routes = rec["access"]["routes"]
    if sorted(cols(rec)) != sorted(routes) or set(rec["score"]["route_points"]) != set(routes):
        out.append("access and score.route_points must name every route once")
    if set(rec["score"]["weights"]) != {"access", "adoption", "quality", "cost", "openness"}:
        out.append("score.weights: need access, adoption, quality, cost and openness")
    for slug, t in tools.items():
        if not str(t.get("name") or "").strip():
            out.append(f"tools.{slug}.name: empty")
        if not HTTPS.match(t.get("url", "")) or not is_day(t.get("read", "")):
            out.append(f"tools.{slug}: needs an https url and a read date")
        for rid in cols(rec):
            r = t.get("routes", {}).get(rid, {})
            if r.get("v") not in VERDICTS:
                out.append(f"tools.{slug}.{rid}: verdict must be one of {sorted(VERDICTS)}")
            elif r["v"] in ("yes", "partial") and not HTTPS.match(str(r.get("src", ""))):
                out.append(f"tools.{slug}.{rid}: a tick needs an https source")
        for key, allowed in TIERS.items():
            if (t.get(key) or {}).get("tier") not in set(allowed) | {"unknown"}:
                out.append(f"tools.{slug}.{key}: unknown tier")
    out += [f"examples: source {x['src']!r} is not https" for x in rec.get("examples") or [] if not HTTPS.match(x["src"])]
    return out


def subscores(rec, t):
    """Each part of the score from 0 to 100, or None when there is no evidence (never guessed)."""
    points, got, total = rec["score"]["route_points"], 0, 0
    for rid in cols(rec):
        v = t["routes"][rid]["v"]
        if v != "na":
            total += points[rid]
            got += points[rid] * {"yes": 1.0, "partial": 0.5}.get(v, 0.0)
    q = [v for k, v in (t.get("quality") or {}).items() if k in QUALITY and isinstance(v, (int, float))]
    quality = None
    if q:
        quality = sum(q) / len(q)
        if all(v in (0, 100) for v in q):
            quality = min(quality, rec["score"]["quality_cap"])
    tier = lambda key: TIERS[key].get((t.get(key) or {}).get("tier"))  # noqa: E731
    return {"access": round(100 * got / total) if total else None, "adoption": tier("adoption"),
            "quality": round(quality) if quality is not None else None, "cost": tier("price"), "openness": tier("open")}


def score(rec, t):
    subs, w = subscores(rec, t), rec["score"]["weights"]
    known = {k: v for k, v in subs.items() if v is not None}
    if subs["access"] is None or len(known) < rec["score"]["min_known"]:
        return None
    return round(sum(w[k] * v for k, v in known.items()) / sum(w[k] for k in known))


def cell(s):
    return str(s).replace("|", "\\|").replace("\n", " ")


def table(head, rows):
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] +
                     ["| " + " | ".join(cell(x) for x in r) + " |" for r in rows])


def link(text, url):
    """A Markdown link whose text and address come out as they stand in the record, whatever signs they hold."""
    text = re.sub(r"[\[\]`<\\]", lambda m: f"&#{ord(m[0])};", ENTITY.sub("&amp;", text))
    url = re.sub(r"[()<>`\\]", lambda m: f"%{ord(m[0]):02X}", ENTITY.sub("&amp;", url))
    return f"[{text}]({url})"


def anchor(text):
    return re.sub(r"[^\w -]", "", text.lower()).strip().replace(" ", "-")  # GitHub keeps letters of every script, and _


def ordered(rec):
    return [c for g in rec["groups"] for c in rec["categories"] if c["group"] == g["id"]]


def plink(rec, slug):
    t = rec["tools"][slug]
    return link(t["name"], t["url"])


def pick_cell(rec, e):
    out = f"**{e['pick']}**. {e['why']}"
    if e.get("tools"):
        out += " Product: " + ", ".join(plink(rec, s) for s in e["tools"]) + "."
    if e.get("alts"):
        out += " Runner-up: " + ", ".join(plink(rec, s) for s in e["alts"]) + "."
    if e.get("links"):
        out += " Sources: " + " ".join(link(str(i), u) for i, u in enumerate(e["links"], 1))
    return out


def readme_block(rec):
    cats, n_comp = ordered(rec), sum(len(c["components"]) for c in rec["categories"])
    groups = {g["id"]: g for g in rec["groups"]}
    acc, sc = rec["access"], rec["score"]
    p = [f"_Generated from [checklist.json](checklist.json) (version {rec['version']}, evidence read {rec['read']}) by "
         f"`python3 scripts/render.py`: {len(cats)} categories, {n_comp} components, {len(elements(rec))} elements, "
         f"{len(rec['tools'])} products. Edit the JSON, never this block._", "", "## The map", "",
         f"The {len(cats)} categories in {len(groups)} layers. Each category is a question every entity must answer; "
         "its components are the things you choose; each row of the checklist is one decision inside them.", ""]
    p.append(table(["#", "Category", "Layer", "The question it answers", "Its components", "Priority"],
                   [[str(n), f"[{c['name']}](#{n}-{anchor(c['name'] + ' ' + c['question'])})",
                     groups[c["group"]]["name"], c["question"], ", ".join(m["name"] for m in c["components"]),
                     c["priority"]] for n, c in enumerate(cats, 1)]))
    p += ["", "## How to read a row", ""] + [f"- **{k.capitalize()}**: {v}" for k, v in rec["levels"].items()]
    p += ["", table(["Column", "Means"], [[k.capitalize() if k == "pick" else f"{k.capitalize()} source", v]
                                         for k, v in rec["columns"].items()])]
    p += ["", table(["Priority", "Means"], [[k, v] for k, v in rec["priorities"].items()]), "", "## The checklist"]
    for n, c in enumerate(cats, 1):
        p += ["", f"### {n}. {c['name']}: {c['question']}", "", f"{c['what']} Priority {c['priority']}.", ""]
        rows = []
        for m in c["components"]:
            for i, e in enumerate(m["elements"]):
                comp = f"**{m['name']}**{' (' + m['priority'] + ')' if m.get('priority') else ''}: {m['what']}" if i == 0 else ""
                rows.append([comp, f"**{e['name']}**: {e['what']}", e["open"], e["closed"], pick_cell(rec, e)])
        p.append(table(["Component", "Element", "Open source", "Closed source", "Pick, and why"], rows))
    ident = rec.get("identity")
    if ident:
        p += ["", "## Identity, in four parts", "", ident["lead"], "",
              table(["Part", "Its home in the checklist", "The question", "What it holds"],
                    [[k["name"], k["where"], k["question"], "; ".join(k["items"])] for k in ident["kinds"]]),
              "", ident["rule"], "", ident["footer"]]
    p += ["", "## How an agent uses a pick", "", acc["lead"], ""]
    p += [f"{i}. **{acc['routes'][r]['name']}**: {acc['routes'][r]['means']} {acc['routes'][r]['why']}"
          for i, r in enumerate(acc["order"], 1)]
    p += ["", "Two properties sit beside the routes:", ""]
    p += [f"- **{acc['routes'][r]['name']}**: {acc['routes'][r]['means']} {acc['routes'][r]['why']}" for r in acc["props"]]
    p += ["", "Every product a pick names, with each route's verdict and its proof, is in [PRODUCTS.md](PRODUCTS.md).",
          "", "## How a product is scored", "",
          table(["Part", "Weight"], [[k.capitalize(), f"{v}%"] for k, v in sc["weights"].items()]), "",
          table(["Route or property", "Points"], [[acc["routes"][r]["name"], str(v)] for r, v in sc["route_points"].items()]),
          ""] + [f"- {x}" for x in sc["rules"]]
    if rec.get("examples"):
        p += ["", "## Entities in the wild", "", "Agent entities on the market, the doors people reach them by, and what "
              "other agents can call.", "",
              table(["Entity", "Maker", "Reached by", "What other agents can call", "Source"],
                    [[x["name"], x["maker"], x["reached_by"], x["exposes"], link("link", x["src"])] for x in rec["examples"]])]
    if rec.get("notes"):
        p += ["", "## Notes", ""] + [f"- {x}" for x in rec["notes"]]
    return "\n".join(p)


def outranked(rec):
    out = []
    for _, _, e in elements(rec):
        slugs = (e.get("tools") or [])[:1] + (e.get("alts") or [])
        if len(slugs) >= 2:
            a = {s: subscores(rec, rec["tools"][s])["access"] or 0 for s in slugs}
            best = max(slugs[1:], key=lambda s: a[s])
            if a[best] > a[slugs[0]]:
                out.append([e["name"], f"{plink(rec, slugs[0])} ({a[slugs[0]]})", f"{plink(rec, best)} ({a[best]})", e["why"]])
    return out


def mark(r):
    m = MARK[r["v"]]
    return link(m, r["src"]) if r["v"] in ("yes", "partial") else m


def products_page(rec):
    acc = rec["access"]
    tier = lambda t, key: LABEL[key].get((t.get(key) or {}).get("tier"), "Not known")  # noqa: E731
    rows = []
    for slug, t in sorted(rec["tools"].items(), key=lambda kv: kv[1]["name"].lower()):
        s = score(rec, t)
        rows.append([plink(rec, slug)] + [mark(t["routes"][r]) for r in cols(rec)] +
                    [tier(t, "price"), tier(t, "adoption"), tier(t, "open"), "unscored" if s is None else str(s), t["read"]])
    quality = ("No product here has a quality check with a public source yet, so quality is left out of every score and "
               "the weights are rescaled over the rest.")
    if any(subscores(rec, t)["quality"] is not None for t in rec["tools"].values()):
        quality = ("Where a product has no quality check with a public source, quality is left out of its score and the "
                   "weights are rescaled over the rest.")
    head = ["Product"] + [acc["routes"][r]["name"] for r in cols(rec)] + ["Price", "Adoption", "Openness", "Score", "Read"]
    p = ["# Every product, with its proof", "",
         f"_Generated from [checklist.json](checklist.json) by `python3 scripts/render.py`: {len(rec['tools'])} products. "
         "Edit the JSON, never this file._", "", acc["lead"], "",
         "Marks: ✓ yes and ◐ partial link to the proof · ✗ no · ? not verified (scored as no) · n/a does not apply. "
         "The score and its weights are explained in the [checklist](README.md#how-a-product-is-scored). " + quality,
         "", table(head, rows)]
    fewer = outranked(rec)
    if fewer:
        p += ["", "## Where the pick has fewer ticks", "",
              "The score compares products; it does not choose. Where a runner-up reaches more routes than the pick, "
              "the pick's reason is shown beside it.", "",
              table(["Element", "Pick (access)", "Runner-up (access)", "Why the pick stands"], fewer)]
    return "\n".join(p + ["", "Back to the [checklist](README.md)."]) + "\n"


def once(pairs):
    """A JSON object whose keys all differ: json keeps only the last of a repeated key and drops the rest without a word."""
    keys = [k for k, _ in pairs]
    twice = sorted({k for k in keys if keys.count(k) > 1})
    if twice:
        raise SystemExit(f"checklist.json names {', '.join(twice)} more than once in the same object")
    return dict(pairs)


def splice(doc, body):
    if doc.count(START) != 1 or doc.count(END) != 1:
        raise SystemExit("README.md needs exactly one checklist:start and one checklist:end marker")
    head, rest = doc.split(START)
    return f"{head}{START}\n{body}\n{END}{rest.split(END, 1)[1]}"


def main(argv):
    if {"-h", "--help"} & set(argv):
        print(__doc__)
        return 0
    if argv not in ([], ["--check"]) and not (len(argv) == 2 and argv[0] == "--stale" and re.fullmatch("[0-9]{1,6}", argv[1])):
        print("nothing done: use no flag, --check or --stale with a number of days (--help says what each does)", file=sys.stderr)
        return 2
    rec = json.loads(RECORD.read_text(encoding="utf-8"), object_pairs_hook=once)
    bad = problems(rec)
    if bad:
        lines = [f"checklist.json has {len(bad)} problem(s):", *[f"  - {x}" for x in bad[:60]]]
        print("\n".join(lines).encode("utf-8", "backslashreplace").decode("utf-8"))
        return 1
    if "--stale" in argv:
        days = int(argv[1])
        old = [(s, t["read"]) for s, t in rec["tools"].items() if (date.today() - date.fromisoformat(t["read"])).days > days]
        print(f"{len(old)} of {len(rec['tools'])} products were read more than {days} days ago", *[f"  {s} {r}" for s, r in old], sep="\n")
        return 0
    views = {README: splice(README.read_text(encoding="utf-8"), readme_block(rec)), PRODUCTS: products_page(rec)}
    stale = [p.name for p, body in views.items() if not p.exists() or p.read_text(encoding="utf-8") != body]
    print(f"checklist.json valid: {len(rec['categories'])} categories, {len(elements(rec))} elements, {len(rec['tools'])} products")
    if "--check" in argv:
        print("stale: " + ", ".join(stale) + " (run python3 scripts/render.py)" if stale else "README.md and PRODUCTS.md are current")
        return 1 if stale else 0
    for p, body in views.items():
        p.write_text(body, encoding="utf-8")
    print("rewrote " + ", ".join(stale) if stale else "already current")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
