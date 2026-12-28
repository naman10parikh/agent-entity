"""The record is valid, the views are current, the checker catches each fault, and nothing internal is left in it.

python3 -m unittest discover -s tests -v
"""
import copy
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import render  # noqa: E402

REC = json.loads((ROOT / "checklist.json").read_text(encoding="utf-8"))


def strings(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for v in x.values():
            yield from strings(v)
    elif isinstance(x, list):
        for v in x:
            yield from strings(v)


class Record(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(render.problems(REC), [])

    def test_shape(self):
        cats = REC["categories"]
        self.assertEqual(len(cats), 16)
        self.assertEqual({c["group"] for c in cats}, {g["id"] for g in REC["groups"]})
        for c in cats:
            self.assertTrue(all(m["elements"] for m in c["components"]), c["id"])

    def test_views_current(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        body = readme.split(render.START, 1)[1].split(render.END, 1)[0]
        self.assertEqual(body, "\n" + render.readme_block(REC) + "\n", "README.md is stale: run python3 scripts/render.py")
        self.assertEqual((ROOT / "PRODUCTS.md").read_text(encoding="utf-8"), render.products_page(REC), "PRODUCTS.md is stale")

    def test_pages_are_utf_8_on_every_machine(self):
        strict = [sys.executable, "-X", "warn_default_encoding", "-W", "error::EncodingWarning"]
        run = subprocess.run([*strict, "scripts/render.py", "--check"], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)

    def test_no_internal_fields(self):
        for key in ("source", "states", "scopes", "stages", "changes", "unverified", "named", "added", "model"):
            self.assertNotIn(key, REC)
        for c in REC["categories"]:
            for m in c["components"]:
                self.assertNotIn("status", m, m["id"])
                for e in m["elements"]:
                    for key in ("status", "scope", "stage", "src"):
                        self.assertNotIn(key, e, e["id"])

    def test_public_links_only(self):
        for s in strings(REC):
            self.assertNotIn("audit/", s)
            for url in re.findall(r"\b\w+://\S+", s):
                if url.startswith(("http://127.0.0.1", "http://localhost")):
                    continue  # a tool's documented local default, not a link anyone follows
                self.assertTrue(url.startswith("https://"), url)


class Checker(unittest.TestCase):
    """Each fault the checker promises to catch, caught on a copy of the record."""

    def broken(self, change):
        rec = copy.deepcopy(REC)
        change(rec)
        return render.problems(rec)

    def first(self, rec):
        return rec["categories"][0]["components"][0]["elements"][0]

    def test_blank_or_null_text(self):
        for change in (lambda r: r["tools"]["mem0"].update(name=""),
                       lambda r: r["tools"]["mem0"].pop("name"),
                       lambda r: self.first(r).update(closed=None),
                       lambda r: r["categories"][0].update(what=None),
                       lambda r: r["categories"][0]["components"][0].update(what="")):
            self.assertTrue(self.broken(change))

    def test_text_a_page_cannot_hold(self):
        for text in ("an emoji cut in two: \ud83d", "two\r\nlines", "one\rtwo", render.START, render.END):
            self.assertTrue(self.broken(lambda r: self.first(r).update(why=text)), ascii(text))

    def test_wrong_kind_of_value(self):
        for change in (lambda r: r["tools"]["mem0"].update(price="free"),
                       lambda r: r["tools"]["mem0"].update(url=None),
                       lambda r: self.first(r).update(tools="mem0"),
                       lambda r: self.first(r).update(open=["Letta", "Mem0"]),
                       lambda r: r["examples"][0].pop("maker")):
            self.assertTrue(self.broken(change))

    def test_null_links_mean_none(self):
        self.assertEqual(self.broken(lambda r: self.first(r).update(links=None)), [])

    def test_line_end_after_an_id_or_a_link(self):
        for change in (lambda r: self.first(r).update(id=self.first(r)["id"] + "\n"),
                       lambda r: r["tools"]["mem0"].update(url="https://example.com\n")):
            self.assertTrue(self.broken(change))

    def test_quality_that_is_not_a_number_from_0_to_100(self):
        for value in (1000, -5, float("nan"), True, "80"):
            self.assertTrue(self.broken(lambda r: r["tools"]["mem0"].update(quality={"bench": value})), value)

    def test_repeated_layer(self):
        self.assertTrue(self.broken(lambda r: r["groups"].append(r["groups"][0])))

    def test_example_source_that_is_not_https(self):
        self.assertTrue(self.broken(lambda r: r["examples"][0].update(src="http://example.com")))

    def test_empty_pick(self):
        self.assertTrue(self.broken(lambda r: self.first(r).update(pick="")))

    def test_unknown_product(self):
        self.assertTrue(self.broken(lambda r: self.first(r).update(tools=["no-such-product"])))

    def test_dash(self):
        self.assertTrue(self.broken(lambda r: self.first(r).update(why="one \u2014 two")))

    def test_plain_http_link(self):
        self.assertTrue(self.broken(lambda r: self.first(r).update(links=["http://example.com"])))

    def test_unknown_component_priority(self):
        self.assertTrue(self.broken(lambda r: r["categories"][0]["components"][0].update(priority="P5")))

    def test_product_named_twice(self):
        text = (ROOT / "checklist.json").read_text(encoding="utf-8")
        twice = text.replace('\n  "mem0": {', '\n  "mem0": {"name": "The first entry"},\n  "mem0": {', 1)
        self.assertNotEqual(text, twice)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "checklist.json"
            path.write_text(twice, encoding="utf-8")
            with mock.patch.object(render, "RECORD", path), self.assertRaises(SystemExit) as stop:
                render.main(["--check"])
        self.assertIn("mem0", str(stop.exception))

    def test_repeated_id(self):
        self.assertTrue(self.broken(lambda r: r["categories"][1].update(id=r["categories"][0]["id"])))

    def test_route_named_twice(self):
        self.assertTrue(self.broken(lambda r: r["access"]["props"].append("cli")))

    def test_tick_without_source(self):
        def change(r):
            route = next(iter(r["tools"].values()))["routes"]["api"]
            route.update(v="yes")
            route.pop("src", None)
        self.assertTrue(self.broken(change))

    def test_read_date_that_is_not_a_day(self):
        self.assertTrue(self.broken(lambda r: r["tools"]["mem0"].update(read="2026-09-31")))

    def test_read_date_that_has_not_come(self):
        self.assertTrue(self.broken(lambda r: r["tools"]["mem0"].update(read="2962-09-27")))

    def test_unknown_tier(self):
        self.assertTrue(self.broken(lambda r: next(iter(r["tools"].values()))["price"].update(tier="cheap")))


class Pages(unittest.TestCase):
    def test_a_bracket_in_a_name_or_an_address_does_not_break_the_link(self):
        rec = copy.deepcopy(REC)
        rec["tools"]["mem0"].update(name="Mem0 [beta", url="https://example.com/a)b")
        rec["tools"]["mem0"]["routes"]["api"] = {"v": "yes", "src": "https://example.com/wiki/API_(web"}
        page = render.products_page(rec)
        self.assertIn("[Mem0 &#91;beta](https://example.com/a%29b)", page)
        self.assertIn("[✓](https://example.com/wiki/API_%28web)", page)

    def test_a_flag_it_does_not_know_changes_nothing_and_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            pages = {n: Path(tmp) / n for n in ("README", "PRODUCTS")}
            pages["README"].write_text(f"{render.START}\nold\n{render.END}", encoding="utf-8")
            pages["PRODUCTS"].write_text("old", encoding="utf-8")
            before = [p.read_bytes() for p in pages.values()]
            with mock.patch.multiple(render, **pages), mock.patch("sys.stdout"), mock.patch("sys.stderr"):
                for argv in (["--chek"], ["--stale"], ["--stale=90"], ["--stale", "ninety"], ["--check", "--fast"]):
                    self.assertEqual(render.main(argv), 2, argv)
            self.assertEqual([p.read_bytes() for p in pages.values()], before)


class Score(unittest.TestCase):
    def test_weights_rescale_over_known_parts(self):
        t = {"routes": {rid: {"v": "yes", "src": "https://example.com"} for rid in render.cols(REC)},
             "price": {"tier": "free"}, "adoption": {"tier": "leader"}, "open": {"tier": "open"}}
        self.assertEqual(render.score(REC, t), 100)  # quality unknown: left out, never guessed
        t["routes"]["remote_mcp"]["v"] = "no"
        sub = render.subscores(REC, t)
        self.assertEqual(sub["access"], round(100 * (100 - 30) / 100))
        self.assertIsNone(sub["quality"])

    def test_page_does_not_deny_a_quality_check_it_scored(self):
        rec = copy.deepcopy(REC)
        rec["tools"]["mem0"]["quality"] = {"bench": 40}
        self.assertEqual(render.subscores(rec, rec["tools"]["mem0"])["quality"], 40)
        self.assertNotIn("quality is left out of every score", render.products_page(rec))

    def test_unscored_without_enough_evidence(self):
        t = {"routes": {rid: {"v": "unknown"} for rid in render.cols(REC)},
             "price": {"tier": "unknown"}, "adoption": {"tier": "unknown"}, "open": {"tier": "closed"}}
        self.assertIsNone(render.score(REC, t))


if __name__ == "__main__":
    unittest.main()
