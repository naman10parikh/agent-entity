"""Rules that must hold whatever the input, each tried on a thousand or more generated inputs, the same ones on every run.

python3 -m unittest discover -s tests -v
"""
import copy
import io
import json
import random
import re
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import render  # noqa: E402

# "\ud83d" is half an emoji, as a text cut at the wrong place leaves it.
ODD = ["", " ", "x" * 3000, "Ωμέγα", "漢字", "🧭🧭", "\ud83d", "a\ud83d b", "a|b", "a\\|b", "a\nb", "a\r\nb", "a\rb", "\0",
       "\u2028", render.START, render.END, "one \u2014 two", "http://x.y", "https://x.y", "javascript:alert(1)",
       "2026-09-31", "2962-09-27", None, True, False, 0, -1, 5, 101, 10 ** 400, 0.5, 1e308, float("nan"), float("inf"),
       [], {}, ["x"], {"x": 1}, [None]]
LEAK = re.compile(r"\['x'\]|\[None\]|\{'x': 1\}|\]\((?!https://|#|\w+\.(?:md|json)\b)")  # Python, or a link that is not https


def cut():
    """The real record cut to one element and two products, as text: still valid, and quick to read a thousand times."""
    rec = json.loads((ROOT / "checklist.json").read_text(encoding="utf-8"))
    c, m, e = next(x for x in render.elements(rec) if x[2]["tools"] and x[2]["alts"])
    e.update(tools=e["tools"][:1], alts=e["alts"][:1])
    rec["identity"]["kinds"], rec["groups"] = rec["identity"]["kinds"][:1], [g for g in rec["groups"] if g["id"] == c["group"]]
    return json.dumps({**rec, "categories": [{**c, "components": [{**m, "elements": [e]}]}], "examples": rec["examples"][:1],
                       "tools": {s: rec["tools"][s] for s in e["tools"] + e["alts"]}, "notes": rec["notes"][:1]})


def places(x, at=()):
    for k, v in x.items() if isinstance(x, dict) else enumerate(x) if isinstance(x, list) else ():
        yield at + (k,)
        yield from places(v, at + (k,))


def changed(text, where, rnd):
    """The record with one value removed, repeated or replaced by an odd one, and that change in words."""
    rec = at = json.loads(text)
    for k in where[:-1]:
        at = at[k]
    how, value = rnd.choice(["put"] * 8 + ["remove", "repeat"]), rnd.choice(ODD)
    if how == "remove":
        del at[where[-1]]
    elif how == "repeat" and isinstance(at, list):
        at.append(copy.deepcopy(at[where[-1]]))
    else:
        how, at[where[-1]] = f"put {ascii(value)[:60]}", value
    return rec, f"input: {how} at {where}"


class Rules(unittest.TestCase):
    small = cut()

    def test_the_check_always_answers_and_what_it_accepts_renders(self):
        """Any record gets an answer, never a crash. A valid one gives whole pages that the next check finds current."""
        rnd, top, end, spots = random.Random(1), "# By hand\n\n", "\n\nBy hand too.\n", list(places(json.loads(self.small)))
        with tempfile.TemporaryDirectory() as tmp:
            record, readme, products = (Path(tmp) / n for n in ("checklist.json", "README.md", "PRODUCTS.md"))
            out = io.TextIOWrapper(io.BytesIO(), encoding="utf-8")
            with mock.patch.multiple(render, RECORD=record, README=readme, PRODUCTS=products), mock.patch("sys.stdout", out):
                for where in (spots * 5)[:1000]:
                    rec, said = changed(self.small, where, rnd)
                    record.write_text(json.dumps(rec), encoding="utf-8")
                    readme.write_text(f"{top}{render.START}\nold\n{render.END}{end}", encoding="utf-8")
                    try:
                        if render.main([]) == 1:
                            continue
                        again, page = render.main(["--check"]), readme.read_text(encoding="utf-8")
                    except (Exception, SystemExit) as stop:
                        self.fail(f"{type(stop).__name__}: {stop}; {readme.stat().st_size} bytes left in README.md; {said}")
                    self.assertEqual(again, 0, f"stale right after it was rendered; {said}")
                    self.assertTrue(page.startswith(top) and page.endswith(end), f"text written by hand was lost; {said}")
                    self.assertEqual(page.count("\n### "), len(rec["categories"]), f"each category once; {said}")
                    self.assertIsNone(LEAK.search(page + products.read_text(encoding="utf-8")), said)
                    newest = max(date.fromisoformat(t["read"]) for t in rec["tools"].values())
                    self.assertLess((newest - date.today()).days, 2, f"evidence from the future is never listed as old; {said}")

    def test_a_score_keeps_its_limits_and_better_evidence_never_lowers_it(self):
        """A product the check accepts scores a whole number from 0 to 100, or stays unscored. A better mark never lowers it."""
        rnd, rec, scored = random.Random(2), json.loads(self.small), 0
        slug, first = next(iter(rec["tools"].items()))
        tiers = {k: sorted(v, key=v.get) for k, v in render.TIERS.items()}
        ladder = {a: b for v in tiers.values() for a, b in zip(v, v[1:])}
        ladder.update(unknown="partial", no="partial", partial="yes")
        verdicts = sorted(render.VERDICTS)
        for _ in range(1500):
            t = rec["tools"][slug] = {**first, **{k: {"tier": rnd.choice(v)} for k, v in tiers.items()},
                                      "routes": {r: {"v": rnd.choice(verdicts), "src": "https://x.y"} for r in render.cols(rec)}}
            if rnd.random() < 0.5:
                checks = rnd.sample(render.QUALITY, rnd.randint(1, 3))
                t["quality"] = {k: rnd.choice([0, 100, 99.5, 40, rnd.choice(ODD)]) for k in checks}
                if render.problems(rec):
                    continue
            better, key = copy.deepcopy(t), rnd.choice([*t["routes"], *tiers])
            mark, name = (better["routes"][key], "v") if key in t["routes"] else (better[key], "tier")
            mark[name] = ladder.get(mark[name], mark[name])
            try:
                score, higher = render.score(rec, t), render.score(rec, better)
            except Exception as stop:
                self.fail(f"{type(stop).__name__}: {stop}; input: {t}")
            if score is not None:
                scored += 1
                self.assertTrue(type(score) is int and 0 <= score <= 100, f"score {score}; input: {t}")
                self.assertGreaterEqual(higher, score, f"a better {key} lowered the score; input: {t}")
        self.assertGreater(scored, 1000)
