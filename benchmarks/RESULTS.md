# Is Code Mode cheaper than plain MCP tools?

**Not by enough to switch.** Leaving the face lists out of the build reply cut the average cost by about half, and Code Mode cost about the same as that. Crashdummy keeps its MCP tools and now sends the short reply.

## What was compared

| Arm | What the model gets |
|---|---|
| A `mcp` | The four MCP tools as they were, with every part's faces in the build reply |
| B `mcp-trimmed` | The same tools, with faces only when asked for. This is now the shipped server |
| C `code` | One MCP tool that runs a TypeScript program against a typed API, in Deno without permissions |
| D `cli` | The `crashdummy` command through the shell |

B, C and D share the short build reply, so B against C shows what Code Mode itself adds. The idea is [Cloudflare's](https://blog.cloudflare.com/code-mode/); this is our own small version, not their package.

Each arm got the same three tasks on the wall bracket, three times each:

- **retest**: build the saved design, run a saved test and report the numbers.
- **fix**: raise one size in steps until a failing test passes.
- **search**: find the thinnest of eight rib sizes that passes two tests.

All 36 runs used `claude-sonnet-5-6` at medium effort in Claude Code 2.1.354 on Windows 11, on 22 December 2026, with the code at commit `e6c1ab5`.

## Rules, set before any run

- A run counts only if a script finds the answer correct and the design and tests untouched.
- One arm beats another on a task if it has no fewer successes and each of its runs costs less than every run of the other. Overlapping ranges mean no clear difference.
- Code Mode becomes the default only if it beats B on at least two of the three tasks and loses none.

## Results

Costs are API list prices as reported by Claude Code. Token counts and turns are means.

### retest

| Arm | Correct | Cost, each run (US$) | Mean cost | Input | Cache write | Cache read | Output | Turns |
|---|---|---|---|---|---|---|---|---|
| A mcp | 3/3 | 0.0784, 0.0290, 0.0309 | 0.0461 | 7 | 5,420 | 34,699 | 2,093 | 3.7 |
| B mcp-trimmed | 3/3 | 0.0546, 0.0297, 0.0250 | 0.0364 | 7 | 3,671 | 20,561 | 1,968 | 3.3 |
| C code | 3/3 | 0.0460, 0.0166, 0.0442 | 0.0356 | 5 | 3,377 | 11,637 | 2,090 | 2.3 |
| D cli | 3/3 | 0.0422, 0.0306, 0.0171 | 0.0300 | 10 | 4,078 | 26,840 | 1,097 | 5.0 |

### fix

| Arm | Correct | Cost, each run (US$) | Mean cost | Input | Cache write | Cache read | Output | Turns |
|---|---|---|---|---|---|---|---|---|
| A mcp | 3/3 | 0.1143, 0.0855, 0.1483 | 0.1160 | 11 | 21,993 | 73,644 | 2,068 | 8.0 |
| B mcp-trimmed | 3/3 | 0.0464, 0.0391, 0.0439 | 0.0431 | 11 | 5,534 | 44,963 | 1,647 | 7.0 |
| C code | 3/3 | 0.0324, 0.0217, 0.0345 | 0.0295 | 7 | 2,299 | 18,057 | 1,852 | 3.3 |
| D cli | 3/3 | 0.0655, 0.0502, 0.0550 | 0.0569 | 17 | 7,152 | 62,109 | 2,204 | 8.7 |

### search

| Arm | Correct | Cost, each run (US$) | Mean cost | Input | Cache write | Cache read | Output | Turns |
|---|---|---|---|---|---|---|---|---|
| A mcp | 1/3 | 0.1303, 0.1150, 0.0861 | 0.1105 | 13 | 15,128 | 92,173 | 4,070 | 8.3 |
| B mcp-trimmed | 3/3 | 0.0741, 0.0495, 0.0586 | 0.0607 | 10 | 6,303 | 40,406 | 3,146 | 7.0 |
| C code | 0/3 | 0.0763, 0.0642, 0.0821 | 0.0742 | 9 | 8,251 | 32,134 | 3,798 | 4.7 |
| D cli | 3/3 | 0.0981, 0.1057, 0.0681 | 0.0907 | 21 | 13,033 | 97,367 | 2,874 | 10.7 |

## Verdict

- **C against B**: C is cheaper on fix. The ranges overlap on retest and search. One clear win of the two needed, so no switch.
- **B against A**: B is cheaper on fix and search. The ranges overlap on retest.

## The five runs that did not count

All five were search runs: three of C and two of A. Each gave the right answer, but the model also saved extra tests to check the mesh. They differ from the saved test only in mesh size and notes; the limits are the same. `check.py` rejects any added file, which is stricter than the rule as first written down, that the limits must not change. It was left alone once runs had started. Counting the five as successes changes neither verdict.

## What this does not show

- One design, one model and three runs per cell are a small sample.
- Only saved designs and tests were used. Designing a new part and writing its test may need another build to list faces, so the saving there is unknown.
- The arms did not do equal work on search. C tried more sizes and added mesh checks, and took 514 to 682 s against 178 to 194 s for B. Up to three runs shared the computer, so times are rough.
- Claude Code's permission check refused some of D's commands, including its shell loops, which cost it extra turns. D might do better without that.
- In A, B and D the first retest cost the most, probably because the prompt cache was still cold.
- The shipped version differs slightly from the B that was measured: asking for the faces of a repeated part now lists those of the part it repeats, and one error message is worded differently.

## Run it again

You need `claude` logged in, in a version that knows the model, and [Deno](https://deno.com). Runs use your Claude plan or API credit. Finished cells are skipped, so use a new repeat number.

```bash
uv run python benchmarks/run.py 4
uv run python benchmarks/run.py table
```

One file per run is in [runs/](runs/), the known answers are in [known.json](known.json), and the arms are in [arms.py](arms.py).
