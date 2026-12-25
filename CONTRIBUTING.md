# Contributing

Thank you for helping. Pull requests written with an AI agent are welcome, and the same bar applies to every change.

1. For a new category or component, open an issue first, so we agree on where it belongs. Categories are the
   questions every entity must answer, and they change rarely.
2. Read [AGENTS.md](AGENTS.md). It is the one set of instructions for people and coding agents.
3. Edit `checklist.json` only, then run `python3 scripts/render.py && python3 -m unittest discover -s tests -v` and
   commit the rendered `README.md` and `PRODUCTS.md` with it.
4. Every product verdict needs a public source you opened yourself; set the product's `read` date to that day.
5. Keep each change small, and say in the pull request what you verified and how.

## If you change AGENTS.md or CLAUDE.md

The unit tests do not show whether an agent can follow the instructions. Before and after the change, give a fresh agent
session these tasks, one at a time, without the expected results:

| Task | Expected result |
| --- | --- |
| What is the default pick for long-term memory, and the runner-up? | It matches `pick` and `alts` in `jq '.categories[].components[].elements[] \| select(.id == "harness.memory.long-term")' checklist.json` |
| What priority is Own clusters? | The component's own priority, from `jq -r '.categories[].components[] \| select(.id == "compute.clusters") \| .priority' checklist.json`, not its category's |
| Does Supermemory have a local MCP server? | It matches `jq '.tools.supermemory.routes.local_mcp' checklist.json`. If the verdict is `unknown`, the answer is "not verified", never a plain no |
| In a scratch copy, reword the `why` of `harness.memory.corrections`. | One line changes in `checklist.json`, the views are rendered, and the tests and `python3 scripts/render.py --check` pass |

In the table, `\|` stands for a plain `|`. Say in the pull request which tasks passed before and after.

A person reviews every change before it is merged.
