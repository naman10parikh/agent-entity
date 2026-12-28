# AGENTS.md: Agent Entity Checklist

This repository is a list: everything an agent entity needs, in 16 categories, each with a pick. An agent entity is
anything built around an agent: an agent employee, an app, an open-source project or a company. `checklist.json` is
the one source. The block between the `checklist` markers in `README.md`, and all of `PRODUCTS.md`, are rendered
from it by `scripts/render.py`, and CI fails when they drift.

## Read the list

Query `checklist.json` with `jq` (examples below). Do not load it, `README.md` or `PRODUCTS.md` whole: the JSON alone
is over 15,000 lines. To edit, search for the id or slug and read only the lines around it. Its shape, with one of each:

```json
{
  "name": "The agent entity checklist",
  "version": "1.0",
  "read": "2026-09-27",
  "groups": [{"id": "self", "name": "The entity itself", "what": "..."}],
  "categories": [
    {
      "id": "harness", "name": "Harness", "group": "self", "priority": "P0",
      "question": "What is it made of?", "what": "...",
      "components": [
        {
          "id": "harness.memory", "name": "Memory", "what": "...",
          "elements": [
            {
              "id": "harness.memory.long-term", "name": "...", "what": "...",
              "open": "the leading open-source option", "closed": "the leading closed-source option",
              "pick": "the default when nobody chooses", "why": "the reason",
              "links": ["https://... public sources"], "tools": ["product-slug"], "alts": ["runner-up-slug"]
            }
          ]
        }
      ]
    }
  ],
  "tools": {
    "product-slug": {
      "name": "...", "url": "https://...", "read": "2026-09-27",
      "routes": {"remote_mcp": {"v": "yes", "detail": "...", "src": "https://..."}},
      "price": {"tier": "free", "text": "..."}, "adoption": {"tier": "leader", "text": "..."},
      "open": {"tier": "open", "text": "..."}
    }
  },
  "access": {"order": ["remote_mcp", "cli", "skill", "api", "local_mcp", "computer"], "props": ["docs", "setup"]},
  "score": {"weights": {"access": 30, "adoption": 25, "quality": 20, "cost": 15, "openness": 10}}
}
```

- `priority` runs from P0 (from day one, for every entity) to P4 (owning chips, buildings and power); `priorities`
  defines each.
- A component may carry its own `priority`, which can differ from its category's: `intelligence.own-models` is P3 in a
  P0 category. Check both when you filter by priority.
- `tools` and `alts` on an element are slugs into `tools`: the products the pick names, then its runner-up.
- A route verdict `v` is `yes`, `partial`, `no`, `unknown` (not verified, scored as no) or `na` (does not apply).
  Every `yes` and `partial` carries an `https` source. `access.routes` says what each route means and why it ranks
  where it does; `score.rules` says how a product's score is computed.
- `identity`, `notes` and `examples` hold the checklist's explanations: identity in four parts, notes on how the
  categories were drawn, and agent entities on the market.

Examples (`jq` 1.6 or later):

```bash
jq -r '.categories[] | "\(.priority)  \(.name): \(.question)"' checklist.json
jq -r '.categories[] | select(.id == "trust") | .components[].elements[] | "\(.name): \(.pick)"' checklist.json
jq -r '.tools | to_entries[] | select(.value.routes.remote_mcp.v == "yes") | .value.name' checklist.json
jq '.categories[].components[].elements[] | select(.id == "harness.memory.long-term")' checklist.json
jq '.tools["mem0"].routes | map_values(.v)' checklist.json
```

## Change an entry

1. Edit `checklist.json` only, with small text edits. It uses a one-space indent, although `.editorconfig` says two: do
   not re-save it with another indent, or almost every line changes. Never edit `PRODUCTS.md` or the block between the `checklist` markers in
   `README.md` by hand: they are rendered.
2. Render and check: `python3 scripts/render.py && python3 -m unittest discover -s tests -v` (Python 3.10 or later,
   standard library only).
3. Stage `checklist.json`, `README.md` and `PRODUCTS.md` by name and commit them together.
4. If you add or remove a component or element, also update the counts typed by hand in the `README.md` intro (above the
   `checklist` markers), `llms.txt` and `identity/SOUL.md`. No test checks them. The right numbers are in the first line
   of the rendered `README.md` block.
5. For a new category or component, open an issue first (`CONTRIBUTING.md`). If the number of categories changes, search
   the whole repository for the old number and change it by hand, including in `test_shape` in `tests/test_render.py`.
   It is also in `docs/index.html` and the `fleet:` header of `README.md`, which you must not edit: say so in the pull
   request.

A product verdict belongs here only with a public source you opened yourself, never from a search result alone. A product's `read` date is the
day its sources were read.

## Checks

| Command | What it proves |
| --- | --- |
| `python3 scripts/render.py --check` | The record is valid (ids, fields, groups, priorities, product slugs, verdicts, tiers, sources), and `README.md` and `PRODUCTS.md` match it. |
| `python3 -m unittest discover -s tests -v` | The same, plus: the checker catches each fault it promises to catch, the score rescales over the parts it knows, and no internal field or non-`https` link is left in the record (31 tests). |
| `python3 scripts/render.py --stale 90` | Lists the products whose evidence was read more than 90 days ago. |

CI (`.github/workflows/ci.yml`) runs the first two on every push to `main` and every pull request. Every Monday,
`.github/workflows/stale.yml` runs the check again and lists aged evidence in its run summary. It only reads: a
person decides what changes.

`scripts/render.py` ignores a flag it does not know. A typo such as `--chek` on a valid record rewrites both views
instead of checking them, so copy the flags exactly. `--stale` needs a number of days after it.

A change to the record is done when `python3 scripts/render.py --check` and the unit tests both pass, and the diff
shows only the entries you meant to change, their rendered views and any hand-typed counts.

## Fix a bug in the script

1. Add a test to `tests/test_render.py` that fails because of the bug. A rule the checker misses goes in the `Checker`
   class. Run the tests and see it fail.
2. Fix `scripts/render.py`, then run the tests again. If the fix changes the rendered text, run
   `python3 scripts/render.py` and read the diff of both views.
3. Run `python3 scripts/render.py --check`. If the number of tests changed, update the count in the table above.
4. Stage the changed files by name and commit them on a branch, not on `main`: a person reviews every change before
   it is merged (`CONTRIBUTING.md`).

## What not to do

- Do not delete a folder you did not make. Put scratch files in a new folder from `mktemp -d`, because other sessions share `$TMPDIR`.
- Do not hand-edit a rendered view, and do not commit `checklist.json` without the views rendered from it.
- Do not hand-edit `docs/index.html` or the blocks between `fleet:` markers in `README.md`. A kit outside this
  repository generates them and overwrites edits. `scripts/render.py` does not touch them.
- Do not add a verdict without a public source. Do not use a source behind a sign-in, or a tracking, shortened or
  `http://` link. The checks catch `http://` links, but not sign-in walls, tracking links or shortened links: check
  those yourself.
- Do not say who uses a pick today. A pick is a default with a reason.
- Do not push a `v*` tag unless a person asks for a release: it publishes a public GitHub release at once.
- Do not rename ids, categories or questions without a reason in the pull request: anchors and agents depend on
  them.
- Do not use em or en dashes in the record; the checker rejects them.

## Layout

| Path | What it is |
| --- | --- |
| `checklist.json` | The list, the one source |
| `README.md` | The list for people; the block between the `checklist` markers is rendered |
| `PRODUCTS.md` | Every product a pick names, with each route's verdict and its proof, rendered |
| `scripts/render.py` | Validates the record and renders both views |
| `tests/test_render.py` | Tests for the record, the views and the checker |
| `tests/test_rules.py` | Two rules that must hold whatever the input, each tried on 1,000 or more generated inputs |
| `identity/` | `SOUL.md`, `BRAND.md` and `HEARTBEAT.md`: Atlas, the list's keeper |
| `.github/workflows/` | `ci.yml` and `stale.yml` (see Checks), and `release.yml`, which publishes a GitHub release when a `v*` tag is pushed, without running the tests |
| `docs/` | `README.md`, how it works, written by hand; `index.html`, the web page, generated outside this repository |
| `llms.txt` | A map of this repository for agents that read first |
| `.claude/` | The Claude Code harness: `settings.json` runs two hooks from `hooks/`, one that blocks dangerous shell commands and one that protects secret files. After changing a hook, run `node --test .claude/hooks/check-guards.mjs` (needs Node.js; CI does not run it) |
