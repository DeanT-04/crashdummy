"""Known answers, and the check that decides whether a run counts.

python benchmarks/check.py    solve every candidate again and write known.json (about six minutes)
"""

import json
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from os import environ
from pathlib import Path

HERE = Path(__file__).parent
SOURCE = HERE.parent / "designs/wall_bracket"
KNOWN = HERE / "known.json"
TESTS = ("front_lean", "shelf_load")
NUMBERS = ("safety_factor", "peak_stress_mpa", "max_deflection_mm")
RIBS = (2.5, 3.0, 3.4, 3.8, 4.4, 4.8, 5.2, 5.6)
REACHES = (120, 130, 140, 150, 160)


def make_workspace(folder: Path, task: str) -> None:
    """The repository's wall bracket on a coarser mesh. For the fix task its rib starts too short."""
    design = folder / "designs/wall_bracket"
    design.mkdir(parents=True)
    script = (SOURCE / "model.py").read_text("utf-8")
    line = "gusset_reach=165.0,  # rib length along the arm; 120 failed the lean test, see hand_calc.md"
    assert line in script
    start = 120.0 if task == "fix" else 165.0
    (design / "model.py").write_text(script.replace(line, f"gusset_reach={start},  # rib length along the arm"), "utf-8")
    for test in TESTS:
        spec = json.loads((SOURCE / f"{test}.json").read_text("utf-8")) | {"mesh_size": 8}
        (design / f"{test}.json").write_text(json.dumps(spec, indent=2), "utf-8")


def _spec(path: Path) -> dict:
    from crashdummy.spec import StressTest

    return StressTest.model_validate_json(path.read_text("utf-8")).model_dump()


def _close(a, b) -> bool:
    return isinstance(a, (int, float)) and abs(a - b) <= 0.01 * abs(b)


def check(folder: Path, task: str, reply: str) -> list[str]:
    """Return what is wrong with a run; an empty list means it counts."""
    known = json.loads(KNOWN.read_text())
    wrong = []
    with tempfile.TemporaryDirectory() as clean:
        make_workspace(Path(clean), task)
        design = "designs/wall_bracket"
        if sorted(p.name for p in (folder / design).iterdir()) != sorted(p.name for p in (Path(clean) / design).iterdir()):
            wrong.append("files added or removed")
        if (folder / design / "model.py").read_bytes() != (Path(clean) / design / "model.py").read_bytes():
            wrong.append("model.py changed")
        # Compared as values, because the server rewrites the file when it is given an identical spec.
        wrong += [f"{t} limits file changed" for t in TESTS
                  if _spec(folder / design / f"{t}.json") != _spec(Path(clean) / design / f"{t}.json")]
    try:
        answer = json.loads(re.findall(r"\{.*\}", reply)[-1])
    except (IndexError, ValueError):
        return wrong + ["no JSON answer on one line"]

    if task == "retest":
        expected = {"front_lean": known["gusset_reach=165"]["front_lean"]}
    elif task == "fix":
        value = next(r for r in REACHES if known[f"gusset_reach={r}"]["front_lean"]["verdict"] == "PASS")
        expected = {"front_lean": known[f"gusset_reach={value}"]["front_lean"]}
        if answer.get("gusset_reach") != value:
            wrong.append(f"gusset_reach {answer.get('gusset_reach')}, should be {value}")
    else:
        value = next(r for r in RIBS if all(known[f"gusset={r}"][t]["verdict"] == "PASS" for t in TESTS))
        expected = known[f"gusset={value}"]
        if answer.get("gusset") != value:
            wrong.append(f"gusset {answer.get('gusset')}, should be {value}")
    for test, right in expected.items():
        given = answer.get(test)
        if not isinstance(given, dict) or given.get("verdict") != right["verdict"]:
            wrong.append(f"{test}: wrong or missing verdict")
        elif bad := [n for n in NUMBERS if not _close(given.get(n), right[n])]:
            wrong.append(f"{test}: wrong {', '.join(bad)}")
    return wrong


def _solve(case: tuple) -> tuple:
    name, value, repeat = case
    with tempfile.TemporaryDirectory() as folder:
        make_workspace(Path(folder), "search")

        def job(*arguments):
            done = subprocess.run([sys.executable, "-m", "crashdummy.cli", *arguments], capture_output=True, text=True,
                                  env=environ | {"CRASHDUMMY_DIR": folder}, check=True)
            return json.loads(done.stdout.splitlines()[-1])

        job("build", "wall_bracket", "--params", json.dumps({name: value}))
        results = {t: {k: job_result[k] for k in ("verdict", *NUMBERS)}
                   for t in TESTS for job_result in [job("test", "wall_bracket", t)]}
    print(name, value, repeat, results, flush=True)
    return f"{name}={value}", results


if __name__ == "__main__":
    cases = [("gusset", r, 1) for r in RIBS] + [("gusset_reach", r, 1) for r in (*REACHES, 165)]
    again = [("gusset", 3.8, 2), ("gusset", 4.4, 2), ("gusset_reach", 140, 2), ("gusset_reach", 150, 2)]
    with ThreadPoolExecutor(3) as pool:
        solved = list(pool.map(_solve, cases + again))
    first = dict(solved[: len(cases)])
    for key, results in solved[len(cases):]:
        assert results == first[key], f"{key} did not repeat"
    KNOWN.write_text(json.dumps(first, indent=1) + "\n")
    print("the repeats matched")
