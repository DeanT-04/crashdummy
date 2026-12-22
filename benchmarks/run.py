"""Run the comparison with `claude -p`. Needs `claude` logged in, Deno, and known.json from check.py.

python benchmarks/run.py REPEAT [--arms mcp,code] [--tasks retest,fix,search] [--at-once 2]
python benchmarks/run.py table      print the tables for RESULTS.md from benchmarks/runs/

Each run gets a new workspace outside the repository and starts from the same empty folder. Only the
figures and the final answer are kept in benchmarks/runs/. Cells that already have a file are skipped.
Set CLAUDE_EXE to use a `claude` that is not the one on PATH; it must know the model, or costs are wrong.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from check import HERE, check, make_workspace

MODEL = "claude-sonnet-5-6"
EFFORT = "medium"
RUNS = HERE / "runs"
WORK = Path(tempfile.gettempdir()) / "crashdummy-benchmark"
ARMS = {"mcp": "A mcp", "trimmed": "B mcp-trimmed", "code": "C code", "cli": "D cli"}
NUMBERS = '{"verdict": ..., "safety_factor": ..., "peak_stress_mpa": ..., "max_deflection_mm": ...}'
RULES = "Do not change the design script or any test file. "
TASKS = {
    "retest": "The Crashdummy design wall_bracket and its test front_lean are saved. Build the design as saved, "
    "run front_lean and report the numbers. " + RULES
    + f'End with one line of JSON: {{"front_lean": {NUMBERS}}}',
    "fix": "The Crashdummy design wall_bracket fails its saved test front_lean. Raise its build parameter "
    "gusset_reach from 120 in steps of 10 mm until front_lean passes, and stop at the first value that does. "
    + RULES + f'End with one line of JSON: {{"gusset_reach": ..., "front_lean": {NUMBERS}}}',
    "search": "For the Crashdummy design wall_bracket, find the thinnest rib that passes both saved tests, "
    "front_lean and shelf_load. The rib thickness is the build parameter gusset, and the sizes available are "
    "2.5, 3.0, 3.4, 3.8, 4.4, 4.8, 5.2 and 5.6 mm. " + RULES
    + f'End with one line of JSON: {{"gusset": ..., "front_lean": {NUMBERS}, "shelf_load": {NUMBERS}}}',
}


def command(arm: str, workspace: Path) -> list[str]:
    options = ["--model", MODEL, "--effort", EFFORT, "--output-format", "stream-json", "--verbose",
               "--strict-mcp-config", "--setting-sources", "", "--disable-slash-commands", "--no-session-persistence"]
    if arm == "cli":
        return options + ["--tools", "Bash", "--allowedTools", "Bash(crashdummy *)", "--append-system-prompt",
                          "Crashdummy is the shell command `crashdummy`. Run `crashdummy --help` first."]
    start = ["-m", "crashdummy.cli", "mcp"] if arm == "trimmed" else [str(HERE / "arms.py"), arm]
    server = {"command": sys.executable, "args": start, "env": {"CRASHDUMMY_DIR": str(workspace)}}
    return options + ["--tools", "", "--allowedTools", "mcp__crashdummy",
                      "--mcp-config", json.dumps({"mcpServers": {"crashdummy": server}})]


def environment(workspace: Path) -> dict:
    """The user's own environment without the settings of a Claude session this may be started from."""
    kept = {k: v for k, v in os.environ.items() if not k.upper().startswith(("CLAUDE", "MCP_", "ANTHROPIC_"))}
    return kept | {
        "CRASHDUMMY_DIR": str(workspace), "CRASHDUMMY_PYTHON": sys.executable, "CRASHDUMMY_ARMS": str(HERE / "arms.py"),
        "PATH": f"{HERE / 'bin'}{os.pathsep}{os.environ['PATH']}",
        "MCP_TOOL_TIMEOUT": "1200000", "BASH_DEFAULT_TIMEOUT_MS": "1200000", "BASH_MAX_TIMEOUT_MS": "1200000",
        "ENABLE_TOOL_SEARCH": "false", "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1",
    }


def one(cell: tuple) -> dict:
    arm, task, repeat = cell
    workspace = WORK / f"{arm}-{task}-{repeat}"
    shutil.rmtree(workspace, ignore_errors=True)
    make_workspace(workspace, task)
    start = WORK / "start"  # the same path every time, because it is part of the prompt
    start.mkdir(exist_ok=True)
    done = subprocess.run([os.environ.get("CLAUDE_EXE") or shutil.which("claude"), "-p", TASKS[task], *command(arm, workspace)], cwd=start,
                          env=environment(workspace), stdin=subprocess.DEVNULL, capture_output=True, text=True,
                          encoding="utf-8")
    (workspace / "transcript.jsonl").write_text(done.stdout + done.stderr, "utf-8")
    events = [json.loads(line) for line in done.stdout.splitlines() if line.startswith("{")]
    result = next((e for e in events if e.get("type") == "result"), None)
    if result is None or result["is_error"]:
        raise SystemExit(f"{arm} {task} {repeat} did not run: {(result or {}).get('result') or done.stderr[-500:]}")
    tools = Counter(part["name"] for e in events if e.get("type") == "assistant"
                    for part in e["message"]["content"] if part["type"] == "tool_use")
    usage, wrong = result["usage"], check(workspace, task, result["result"])
    record = {
        "arm": arm, "task": task, "repeat": repeat, "counts": not wrong, "wrong": wrong,
        "cost_usd": result["total_cost_usd"], "input": usage["input_tokens"],
        "cache_write": usage["cache_creation_input_tokens"], "cache_read": usage["cache_read_input_tokens"],
        "output": usage["output_tokens"], "turns": result["num_turns"], "tool_calls": dict(tools),
        "refused_calls": len(result["permission_denials"]), "models": sorted(result["modelUsage"]),
        "answer": result["result"].strip().splitlines()[-1],
    }
    RUNS.mkdir(exist_ok=True)
    (RUNS / f"{arm}-{task}-{repeat}.json").write_text(json.dumps(record, indent=1) + "\n", "utf-8")
    print(json.dumps(record), flush=True)
    return record


def table() -> None:
    records = [json.loads(f.read_text("utf-8")) for f in sorted(RUNS.glob("*.json"))]
    for task in TASKS:
        print(f"\n### {task}\n\n| Arm | Correct | Cost, each run (US$) | Mean cost | Input | Cache write | Cache read "
              "| Output | Turns |\n|---|---|---|---|---|---|---|---|---|")
        for arm, title in ARMS.items():
            if runs := [r for r in records if (r["arm"], r["task"]) == (arm, task)]:
                mean = {k: sum(r[k] for r in runs) / len(runs) for k in
                        ("cost_usd", "input", "cache_write", "cache_read", "output", "turns")}
                print(f"| {title} | {sum(r['counts'] for r in runs)}/{len(runs)} | "
                      + ", ".join(f"{r['cost_usd']:.4f}" for r in runs) + f" | {mean['cost_usd']:.4f} | "
                      + " | ".join(f"{mean[k]:,.0f}" for k in ("input", "cache_write", "cache_read", "output"))
                      + f" | {mean['turns']:.1f} |")


def main() -> None:
    if sys.argv[1:] == ["table"]:
        return table()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("repeat", type=int)
    parser.add_argument("--arms", default=",".join(ARMS))
    parser.add_argument("--tasks", default=",".join(TASKS))
    parser.add_argument("--at-once", type=int, default=2)
    args = parser.parse_args()
    WORK.mkdir(exist_ok=True)
    cells = [(a, t, args.repeat) for t in args.tasks.split(",") for a in args.arms.split(",")]
    cells = [c for c in cells if not (RUNS / "{}-{}-{}.json".format(*c)).exists()]
    with ThreadPoolExecutor(args.at_once) as pool:
        list(pool.map(one, cells))


if __name__ == "__main__":
    main()
