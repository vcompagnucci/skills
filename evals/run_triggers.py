#!/usr/bin/env python3
"""Runs the trigger cases of evals/triggers.json against Claude Code and reports which skill each prompt loaded.

    python3 evals/run_triggers.py [--runs K] [--case ID ...] [--model sonnet] [--jobs N] [--json FILE]

Each run is a fresh `nice -n 19 claude -p --model sonnet` started from an empty temporary folder, so no project, CLAUDE.md
or git state tells it what to do: only the skills installed for the user (~/.claude/skills or a plugin) can. The run
streams events (`--output-format stream-json`) and the runner looks for a `Skill` tool call. It stops a run as soon as one
of this repo's skills is called, and gives up on one that makes MAX_ACTIONS tool calls without calling any, or runs past
--timeout seconds.

A case passes a run when
- `expect` is a skill: the first of this repo's skills the run called is `expect` or one of `accept`;
- `expect` is null: none of this repo's skills was called. Other installed skills (a CSS one on a CSS prompt) are listed
  but do not fail the case: they say nothing about this repo's skills.
pass@k is the share of cases where at least one of the k runs passed; pass^k, where all k did. k is `runs` in the file,
or --runs.

Needs `claude` logged in, so CI does not run it. Concurrency is at most 3, every run is under `nice -n 19`, the runs
use `--permission-mode default` and `--tools` with a short read-only list (the user's own settings allow Bash, and a trigger
test must not run commands), and the permission flags that skip prompts are never used. It refuses to start when the
1-minute load average is above 25 or the free memory under 30 %: wait and run it again.

Exit 0 when every case passes pass@k, 1 when one does not, 2 when it could not run.

Python 3.10+, standard library only.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parent.parent
MAX_JOBS = 3
MAX_LOAD = 25.0
MIN_FREE_MEMORY = 30
MAX_ACTIONS = 8  # tool calls a run may make without calling one of this repo's skills
TOOLS = "Skill,Read,Grep,Glob,WebSearch,WebFetch"  # read-only: enough to look around, nothing that changes a file
PLUGIN_PREFIX = re.compile(r"^.*:")  # `plugin:skill` is the skill `skill`


class Run:
    """One `claude -p` run: what it called and why it ended."""

    def __init__(self, case: dict, number: int) -> None:
        self.case = case
        self.number = number
        self.repo_skills: list[str] = []  # this repo's skills it called, in order
        self.other_skills: list[str] = []  # any other installed skill it called
        self.actions = 0
        self.ended = ""  # skill, result, actions, timeout or error
        self.detail = ""
        self.seconds = 0.0
        self.cost = 0.0
        self.passed = False


class Runner:
    def __init__(self, skills: set[str], model: str, timeout: float, quiet: bool) -> None:
        self.skills = skills
        self.model = model
        self.timeout = timeout
        self.quiet = quiet
        self.live: set[subprocess.Popen] = set()
        self.lock = threading.Lock()

    def command(self) -> list[str]:
        return [
            "nice",
            "-n",
            "19",
            "claude",
            "-p",
            "--model",
            self.model,
            "--output-format",
            "stream-json",
            "--verbose",
            "--permission-mode",
            "default",
            "--strict-mcp-config",
            "--no-session-persistence",
            "--tools",
            TOOLS,
        ]

    def run(self, case: dict, number: int) -> Run:
        run = Run(case, number)
        started = time.monotonic()
        with tempfile.TemporaryDirectory(prefix="triggers-") as neutral:
            try:
                self.stream(run, neutral)
            except OSError as error:
                run.ended, run.detail = "error", str(error)
        run.seconds = time.monotonic() - started
        run.passed = self.verdict(run)
        if not self.quiet:
            called = ", ".join(run.repo_skills + run.other_skills) or "no skill"
            print(
                f"  {'ok  ' if run.passed else 'FAIL'} {case['id']} #{number + 1}: {called} ({run.ended}, {run.seconds:.0f}s)",
                flush=True,
            )
        return run

    def stream(self, run: Run, cwd: str) -> None:
        """Start claude in `cwd`, feed it the prompt and read events until the run is decided or over."""
        proc = subprocess.Popen(
            self.command(),
            cwd=cwd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        with self.lock:
            self.live.add(proc)
        timer = threading.Timer(self.timeout, self.kill, args=(proc, run))
        timer.start()
        errors: list[str] = []
        reader = threading.Thread(target=lambda: errors.append(proc.stderr.read() if proc.stderr else ""), daemon=True)
        reader.start()
        try:
            if proc.stdin:
                try:
                    proc.stdin.write(run.case["prompt"])
                    proc.stdin.close()
                except BrokenPipeError:
                    pass
            for line in proc.stdout or []:
                if self.read_event(run, line):
                    break
            if not run.ended:
                run.ended = "error"
        finally:
            timer.cancel()
            self.kill(proc)
            proc.wait()
            reader.join(timeout=2)
            with self.lock:
                self.live.discard(proc)
        if run.ended == "error" and not run.detail:
            run.detail = (errors[0] if errors else "").strip()[-300:] or "claude ended with no result"

    def read_event(self, run: Run, line: str) -> bool:
        """Update `run` from one stream-json line; True when the run is decided."""
        try:
            event = json.loads(line)
        except ValueError:
            return False
        kind = event.get("type")
        if kind == "result":
            run.ended = "result"
            run.cost = float(event.get("total_cost_usd") or 0)
            if event.get("is_error"):
                run.ended, run.detail = "error", str(event.get("result", ""))[:300]
            return True
        if kind != "assistant":
            return False
        for block in (event.get("message") or {}).get("content") or []:
            if block.get("type") != "tool_use":
                continue
            run.actions += 1
            if block.get("name") == "Skill":
                name = PLUGIN_PREFIX.sub("", str((block.get("input") or {}).get("skill", "")))
                if name in self.skills:
                    run.repo_skills.append(name)
                    run.ended = "skill"
                    return True
                run.other_skills.append(name)
            if run.actions >= MAX_ACTIONS:
                run.ended = "actions"
                return True
        return False

    @staticmethod
    def kill(proc: subprocess.Popen, run: Run | None = None) -> None:
        if proc.poll() is None:
            if run is not None:
                run.ended = "timeout"
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()

    def stop_all(self) -> None:
        with self.lock:
            live = list(self.live)
        for proc in live:
            self.kill(proc)

    @staticmethod
    def verdict(run: Run) -> bool:
        if run.ended in {"error", "timeout"}:  # no verdict: the run did not finish its own decision
            return False
        expect = run.case.get("expect")
        if expect is None:
            return not run.repo_skills
        return bool(run.repo_skills) and run.repo_skills[0] in {expect, *run.case.get("accept", [])}


def preflight() -> str:
    """Return why it should not start now, or an empty string."""
    load = os.getloadavg()[0]
    if load > MAX_LOAD:
        return f"the 1-minute load average is {load:.1f}, above {MAX_LOAD:g}: wait, then run it again"
    if shutil.which("memory_pressure"):
        out = subprocess.run(["memory_pressure"], capture_output=True, text=True, check=False).stdout  # noqa: S607
        found = re.search(r"free percentage:\s*(\d+)%", out)
        if found and int(found.group(1)) < MIN_FREE_MEMORY:
            return f"free memory is {found.group(1)} %, under {MIN_FREE_MEMORY} %: wait, then run it again"
    return ""


def report(cases: list[dict], runs: dict[str, list[Run]], k: int) -> int:
    """Print the table and the per-skill totals; return how many cases failed pass@k."""
    print(f"\n{'case':<26} {'expect':<16} runs  pass@{k}  pass^{k}  loaded")
    by_skill: dict[str, list[bool]] = {}
    failed = []
    for case in cases:
        results = runs[case["id"]]
        marks = "".join("+" if r.passed else "-" for r in results)
        at_k, all_k = any(r.passed for r in results), all(r.passed for r in results)
        loaded = sorted({s for r in results for s in r.repo_skills + [f"({o})" for o in r.other_skills]})
        print(
            f"{case['id']:<26} {case.get('expect') or '(none)':<16} {marks:<5} {'yes' if at_k else 'NO':<6} {'yes' if all_k else 'no':<7} {', '.join(loaded) or '-'}"
        )
        by_skill.setdefault(case.get("expect") or "(none)", []).append(at_k)
        if not at_k:
            failed.append(case["id"])
    print(
        f"\nper skill, cases that passed pass@{k} (a case with expect null is a prompt that should load none of the repo's skills):"
    )
    for skill, flags in sorted(by_skill.items()):
        print(f"  {skill:<16} {sum(flags)}/{len(flags)}")
    total = [flag for flags in by_skill.values() for flag in flags]
    print(f"  {'all':<16} {sum(total)}/{len(total)}")
    done = [r for rs in runs.values() for r in rs]
    ran_out = [r for r in done if r.cost]
    print(
        f"{len(done)} runs, {sum(r.seconds for r in done) / 60:.1f} min of runs; the {len(ran_out)} that ran to the end cost "
        f"{sum(r.cost for r in ran_out):.2f} USD at list price (a run stopped at its skill call reports no cost)"
    )
    errors = [r for r in done if r.ended == "error"]
    for r in errors:
        print(f"error in {r.case['id']} #{r.number + 1}: {r.detail}")
    if failed:
        print(f"failed pass@{k}: {', '.join(failed)}")
    return len(failed)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    parser.add_argument("--runs", type=int, help="runs per case (k); default: `runs` in triggers.json")
    parser.add_argument("--case", action="append", help="only this case id (repeat for more)")
    parser.add_argument("--model", default="sonnet")
    parser.add_argument("--jobs", type=int, default=MAX_JOBS, help=f"runs at once, at most {MAX_JOBS}")
    parser.add_argument("--timeout", type=float, default=240, help="seconds one run may take")
    parser.add_argument("--json", type=Path, help="write every run to this file")
    parser.add_argument("--quiet", action="store_true", help="print only the report")
    args = parser.parse_args(argv)
    if not 1 <= args.jobs <= MAX_JOBS:
        parser.error(f"--jobs is 1 to {MAX_JOBS}")
    if not shutil.which("claude"):
        print("claude is not on the PATH", file=sys.stderr)
        return 2
    data = json.loads((ROOT / "evals" / "triggers.json").read_text(encoding="utf-8"))
    k = args.runs or int(data.get("runs", 1))
    cases = [c for c in data["cases"] if not args.case or c["id"] in args.case]
    unknown = set(args.case or []) - {c["id"] for c in cases}
    if unknown or not cases:
        print(f"no such case: {', '.join(sorted(unknown)) or '(none selected)'}", file=sys.stderr)
        return 2
    if why := preflight():
        print(f"not starting: {why}", file=sys.stderr)
        return 2
    skills = {path.name for path in (ROOT / "skills").iterdir() if path.is_dir()}
    runner = Runner(skills, args.model, args.timeout, args.quiet)
    jobs = [(case, n) for case in cases for n in range(k)]
    print(f"{len(cases)} cases x {k} runs, {min(args.jobs, len(jobs))} at a time, model {args.model}", flush=True)
    results: dict[str, list[Run]] = {case["id"]: [] for case in cases}
    pool = ThreadPoolExecutor(max_workers=min(args.jobs, len(jobs)))
    try:
        for run in pool.map(lambda job: runner.run(*job), jobs):
            results[run.case["id"]].append(run)
    except KeyboardInterrupt:
        runner.stop_all()
        pool.shutdown(wait=True, cancel_futures=True)
        print("interrupted: the runs in flight were stopped", file=sys.stderr)
        return 2
    finally:
        pool.shutdown(wait=True)
    if args.json:
        rows = [vars(r) | {"case": r.case["id"]} for rs in results.values() for r in rs]
        args.json.write_text(json.dumps(rows, indent=2), encoding="utf-8")
    return 1 if report(cases, results, k) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
