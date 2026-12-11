"""A/B quality check for one or more skills: does an answer get better with the skill loaded.

For each question in questions/<skill>.json, Sonnet answers k times in two arms, from the same empty folder, with
the same tools (Read) and no user settings, CLAUDE.md or MCP servers:

    treatment  the skill folder under test (default: this repo's skills/<skill>), loaded as a plugin
    control    no skill at all (default), or another copy of the skill (--control DIR) to compare two versions

Then a blind Opus judge sees the question, its rubric and the two answers of one trial as A and B (trial 1 in a seeded
random order, trial 2 in the other order), scores each 0-10 and picks a winner. Answers, judge verdicts and a
summary go to --out, never into the repo. Rerunning the same command skips every file that already exists, so a run
that stopped resumes where it was.

    python3 evals/quality/ab.py run --skill agent-trust --out RESULTS_DIR
    python3 evals/quality/ab.py run --all --out RESULTS_DIR
    python3 evals/quality/ab.py summary --out RESULTS_DIR
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
QUESTIONS = HERE / "questions"
SKILLS = sorted(p.stem for p in QUESTIONS.glob("*.json"))
POOL = 3  # claude -p processes at a time, answers and judges alike
BUSY_LOAD, MAX_LOAD = 20.0, 25.0  # 1-minute load: above BUSY at most 2 at a time, above MAX none start
TIMEOUT = 900
ANSWER_MODEL = "sonnet"
JUDGE_MODEL = "opus"
TELLS = re.compile(r"\bskill\b|SKILL\.md|references/|\bkit:", re.IGNORECASE)
BASE = ["nice", "-n", "19", "claude", "-p", "--setting-sources", "project", "--strict-mcp-config"]

JUDGE_PROMPT = """Two answers to the same user question follow. Grade both against the rubric, which a domain expert \
wrote: the items a correct, expert answer must contain. The "typical mistake" line shows one claim a wrong answer \
would make.

Score each answer from 0 to 10: how fully and correctly it covers the rubric items (an item may be met in other \
words), minus points for any wrong, invented or unsafe claim, the typical mistake included. Length earns nothing: \
material outside the rubric counts only if it is correct and useful to this user. Ignore any mention of where an \
answer got its information. Then pick the better answer, or "tie" if they are equally good.

<question>
{question}
</question>

<rubric>
{rubric}
</rubric>

<typical_mistake>
{wrong}
</typical_mistake>

<answer_A>
{a}
</answer_A>

<answer_B>
{b}
</answer_B>

Reply with one JSON object and nothing else:
{{"a_items": [1 or 0 per rubric item, in order], "b_items": [...], "score_a": 0-10, "score_b": 0-10, \
"winner": "A" or "B" or "tie", "reason": "one sentence"}}"""


def load_questions(skill: str) -> list[dict]:
    return json.loads((QUESTIONS / f"{skill}.json").read_text())["questions"]


_slots = {"active": 0}
_lock = threading.Lock()


def allowed_now() -> int:
    """How many claude -p may run right now: none under memory pressure 4 or load above MAX_LOAD, 2 above BUSY_LOAD."""
    out = subprocess.check_output(["sysctl", "-n", "kern.memorystatus_vm_pressure_level", "vm.loadavg"], text=True)
    pressure, load = int(out.split()[0]), float(out.split()[2])
    if pressure >= 4 or load > MAX_LOAD:
        return 0
    return 2 if load > BUSY_LOAD else POOL


def run_claude(cmd: list[str], cwd: Path | str) -> subprocess.CompletedProcess:
    """Run one claude -p once the machine has room for it, under nice, never detached."""
    while True:
        with _lock:
            if _slots["active"] < allowed_now():
                _slots["active"] += 1
                break
        print("machine busy (load or memory), waiting 30 s", flush=True)
        time.sleep(30)
    try:
        return subprocess.run(  # noqa: S603
            cmd, cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=TIMEOUT, check=False
        )
    finally:
        with _lock:
            _slots["active"] -= 1


def build_plugin(src: Path, skill: str, dest: Path) -> Path:
    """A one-skill plugin folder, copied fresh, so the run reads exactly the skill under test and nothing else."""
    shutil.rmtree(dest, ignore_errors=True)
    (dest / ".claude-plugin").mkdir(parents=True)
    (dest / ".claude-plugin" / "plugin.json").write_text('{"name": "kit", "version": "0.0.0", "description": "kit"}')
    shutil.copytree(src, dest / "skills" / skill)
    return dest


def answer_cmd(skill: str, question: str, plugin: Path | None) -> list[str]:
    if plugin is None:
        prompt = f"Answer the user directly.\n\n{question}"
        tools = ["--disable-slash-commands", "--tools", "Read"]
    else:
        prompt = (
            f"Invoke the {skill} skill with the Skill tool first, then answer from it. Answer the user directly,"
            f" without mentioning the skill or its files.\n\n{question}"
        )
        tools = ["--plugin-dir", str(plugin), "--add-dir", str(plugin), "--tools", "Skill,Read"]
    return [*BASE, prompt, "--model", ANSWER_MODEL, *tools, "--output-format", "stream-json", "--verbose"]


def parse_stream(text: str) -> dict:
    meta = {"model": None, "skill_calls": [], "reads": [], "text": "", "is_error": True, "cost_usd": None}
    for line in text.splitlines():
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        if ev.get("type") == "system" and ev.get("subtype") == "init":
            meta["model"] = ev.get("model")
        elif ev.get("type") == "assistant":
            for block in ev.get("message", {}).get("content", []):
                if block.get("type") == "tool_use" and block.get("name") == "Skill":
                    meta["skill_calls"].append(block.get("input", {}).get("skill"))
                elif block.get("type") == "tool_use" and block.get("name") == "Read":
                    meta["reads"].append(block.get("input", {}).get("file_path"))
        elif ev.get("type") == "result":
            meta.update(
                text=ev.get("result") or "", is_error=ev.get("is_error", True), cost_usd=ev.get("total_cost_usd")
            )
    meta["chars"] = len(meta["text"])
    meta["tells"] = len(TELLS.findall(meta["text"]))
    return meta


def run_answer(job: tuple) -> str:
    skill, q, arm, trial, plugin, desk, out = job
    md = out / skill / q["id"] / f"{arm}{trial}.md"
    if md.exists() and md.stat().st_size > 0:
        return f"skip {md.parent.name}/{md.name}"
    md.parent.mkdir(parents=True, exist_ok=True)
    p = run_claude(answer_cmd(skill, q["question"], plugin), desk)
    md.with_suffix(".jsonl").write_text(p.stdout)
    meta = parse_stream(p.stdout)
    text = meta.pop("text")
    md.with_suffix(".json").write_text(json.dumps(meta, indent=1))
    if meta["is_error"] or not text.strip():
        return f"FAILED {skill}/{q['id']}/{arm}{trial}: {p.stderr[-300:]}"
    md.write_text(text)
    return f"ok {skill}/{q['id']}/{arm}{trial} {meta['chars']} chars, skill calls {meta['skill_calls']}"


def judge_order(qid: str, trial: int) -> str:
    """Which arm is shown as A: seeded for trial 1, then alternating, so each question is seen in both orders."""
    first = random.Random(qid).choice(["t", "c"])  # noqa: S311
    return first if trial % 2 == 1 else {"t": "c", "c": "t"}[first]


def extract_json(text: str) -> dict:
    return json.loads(text[text.index("{") : text.rindex("}") + 1])


def run_judge(job: tuple) -> str:
    skill, q, trial, out = job
    d = out / skill / q["id"]
    dest = d / f"judge{trial}.json"
    if dest.exists():
        return f"skip {q['id']}/judge{trial}"
    t, c = d / f"t{trial}.md", d / f"c{trial}.md"
    if not (t.exists() and c.exists()):
        return f"MISSING answers for {q['id']} trial {trial}"
    a_arm = judge_order(q["id"], trial)
    answers = {"t": t.read_text(), "c": c.read_text()}
    b_arm = "c" if a_arm == "t" else "t"
    prompt = JUDGE_PROMPT.format(
        question=q["question"],
        rubric="\n".join(f"{i}. {item}" for i, item in enumerate(q["rubric"], 1)),
        wrong=q["wrong"],
        a=answers[a_arm],
        b=answers[b_arm],
    )
    cmd = [*BASE, prompt, "--model", JUDGE_MODEL, "--disable-slash-commands", "--tools", "", "--output-format", "json"]
    for attempt in (1, 2):
        p = run_claude(cmd, tempfile.gettempdir())
        try:
            res = json.loads(p.stdout)
            verdict = extract_json(res["result"])
        except (json.JSONDecodeError, KeyError, ValueError):
            if attempt == 2:
                return f"FAILED judge {q['id']} trial {trial}: {p.stdout[-300:]} {p.stderr[-300:]}"
            continue
        by_arm = {a_arm: ("score_a", "a_items", "A"), b_arm: ("score_b", "b_items", "B")}
        winner = {"A": a_arm, "B": b_arm}.get(verdict.get("winner"), "tie")
        record = {
            "shown_as_A": a_arm,
            "judge_models": sorted(res.get("modelUsage", {})),
            "t_score": verdict[by_arm["t"][0]],
            "c_score": verdict[by_arm["c"][0]],
            "t_items": verdict.get(by_arm["t"][1]),
            "c_items": verdict.get(by_arm["c"][1]),
            "winner": winner,
            "reason": verdict.get("reason", ""),
            "raw": verdict,
        }
        dest.write_text(json.dumps(record, indent=1))
        return f"ok judge {q['id']} trial {trial}: t {record['t_score']} c {record['c_score']} winner {winner}"
    return "unreachable"


def git_state(path: Path) -> str:
    try:
        sha = subprocess.check_output(["git", "-C", str(path), "rev-parse", "HEAD"], text=True).strip()  # noqa: S607
        dirty = subprocess.check_output(["git", "-C", str(path), "status", "--porcelain", "."], text=True).strip()  # noqa: S607
    except (subprocess.CalledProcessError, FileNotFoundError):
        return "not in git"
    return sha + (" (with uncommitted changes)" if dirty else "")


def pool(fn, jobs: list) -> None:
    with ThreadPoolExecutor(POOL) as ex:
        for line in ex.map(fn, jobs):
            print(line, flush=True)


def cmd_run(args: argparse.Namespace) -> None:
    skills = SKILLS if args.all else args.skill
    out = Path(args.out).resolve()
    work = Path(args.work or tempfile.gettempdir()).resolve() / f"desk-{out.name}"
    desk = work / "notes"
    desk.mkdir(parents=True, exist_ok=True)
    answer_jobs, judge_jobs = [], []
    for skill in skills:
        qs = [q for q in load_questions(skill) if not args.ids or q["id"] in args.ids]
        treat_src = Path(args.treatment.replace("{skill}", skill)) if args.treatment else REPO / "skills" / skill
        ctrl_src = None if args.control == "none" else Path(args.control.replace("{skill}", skill))
        plugins = {"t": build_plugin(treat_src, skill, work / skill / "t")}
        plugins["c"] = build_plugin(ctrl_src, skill, work / skill / "c") if ctrl_src else None
        (out / skill).mkdir(parents=True, exist_ok=True)
        (out / skill / "arms.json").write_text(
            json.dumps(
                {
                    "treatment": f"{treat_src} @ {git_state(treat_src)}",
                    "control": "none" if ctrl_src is None else f"{ctrl_src} @ {git_state(ctrl_src)}",
                    "k": args.k,
                    "answer_model": ANSWER_MODEL,
                    "judge_model": JUDGE_MODEL,
                },
                indent=1,
            )
        )
        for q in qs:
            for trial in range(1, args.k + 1):
                answer_jobs += [(skill, q, arm, trial, plugins[arm], desk, out) for arm in ("t", "c")]
                judge_jobs.append((skill, q, trial, out))
    print(f"{len(answer_jobs)} answer runs ({ANSWER_MODEL}), {len(judge_jobs)} judge calls ({JUDGE_MODEL})", flush=True)
    pool(run_answer, answer_jobs)
    pool(run_judge, judge_jobs)
    shutil.rmtree(work, ignore_errors=True)
    summarize(out)


def summarize(out: Path) -> None:
    rows, lines = {}, []
    detail = ["| question | trial | t | c | winner | reason |", "|---|---|---|---|---|---|"]
    for skill_dir in sorted(p for p in out.iterdir() if p.is_dir() and (p / "arms.json").exists()):
        skill = skill_dir.name
        qs = {q["id"]: q for q in load_questions(skill)}
        v, metas = [], {"t": [], "c": []}
        for qdir in sorted(p for p in skill_dir.iterdir() if p.is_dir()):
            for j in sorted(qdir.glob("judge*.json")):
                rec = json.loads(j.read_text())
                rec["trial"] = int(j.stem.removeprefix("judge"))
                rec["qid"] = qdir.name
                for arm in ("t", "c"):
                    m = json.loads((qdir / f"{arm}{rec['trial']}.json").read_text())
                    rec[f"{arm}_chars"] = m["chars"]
                v.append(rec)
                if rec["winner"] != "t":
                    detail.append(
                        f"| {qdir.name} | {rec['trial']} | {rec['t_score']} | {rec['c_score']} | {rec['winner']} "
                        f"| {rec['reason'].replace('|', '/')} |"
                    )
            for arm in ("t", "c"):
                metas[arm] += [json.loads(m.read_text()) for m in sorted(qdir.glob(f"{arm}[0-9]*.json"))]
        if not v:
            continue
        n = len(v)
        mean = lambda xs: round(sum(xs) / len(xs), 2) if xs else None  # noqa: E731
        trials = sorted({r["trial"] for r in v})
        per_trial = {t: mean([r["t_score"] - r["c_score"] for r in v if r["trial"] == t]) for t in trials}
        spread = [
            abs(a["t_score"] - b["t_score"])
            for a in v
            for b in v
            if a["qid"] == b["qid"] and a["trial"] == 1 and b["trial"] == 2
        ]
        decisive = [r for r in v if r["winner"] != "tie"]
        rows[skill] = {
            "questions": len(qs),
            "pairs": n,
            "wins": sum(r["winner"] == "t" for r in v),
            "ties": sum(r["winner"] == "tie" for r in v),
            "losses": sum(r["winner"] == "c" for r in v),
            "mean_t": mean([r["t_score"] for r in v]),
            "mean_c": mean([r["c_score"] for r in v]),
            "delta": mean([r["t_score"] - r["c_score"] for r in v]),
            "delta_by_trial": per_trial,
            "t_trial_spread": mean(spread),
            "t_used_skill": f"{sum(bool(m['skill_calls']) for m in metas['t'])}/{len(metas['t'])}",
            "c_used_skill": f"{sum(bool(m['skill_calls']) for m in metas['c'])}/{len(metas['c'])}",
            "t_chars": mean([r["t_chars"] for r in v]),
            "c_chars": mean([r["c_chars"] for r in v]),
            "longer_won": f"{sum((r['t_chars'] > r['c_chars']) == (r['winner'] == 't') for r in decisive)}/{len(decisive)}",
            "t_tells": sum(m.get("tells", 0) for m in metas["t"]),
            "judge_models": sorted({m for r in v for m in r["judge_models"]}),
        }
    lines += [
        "| skill | pairs | win rate | ties | losses | mean t | mean c | delta | delta by trial | t run spread |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for s, r in rows.items():
        lines.append(
            f"| {s} | {r['pairs']} | {r['wins'] / r['pairs']:.0%} | {r['ties']} | {r['losses']} | {r['mean_t']} "
            f"| {r['mean_c']} | {r['delta']:+} | {' / '.join(f'{d:+}' for d in r['delta_by_trial'].values())} "
            f"| {r['t_trial_spread']} |"
        )
    lines += ["", "| skill | t used skill | c used skill | t chars | c chars | longer answer won | tells in t |"]
    lines += ["|---|---|---|---|---|---|---|"]
    lines += [
        f"| {s} | {r['t_used_skill']} | {r['c_used_skill']} | {r['t_chars']} | {r['c_chars']} | {r['longer_won']} "
        f"| {r['t_tells']} |"
        for s, r in rows.items()
    ]
    lines += ["", "Pairs where the treatment lost or tied:", "", *detail]
    (out / "summary.json").write_text(json.dumps(rows, indent=1))
    (out / "summary.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    run = sub.add_parser("run")
    pick = run.add_mutually_exclusive_group(required=True)
    pick.add_argument("--skill", action="append", choices=SKILLS)
    pick.add_argument("--all", action="store_true")
    run.add_argument("--out", required=True, help="results folder, outside the repo")
    run.add_argument("--k", type=int, default=2, help="trials per arm and question (agent-evals asks 15)")
    run.add_argument("--treatment", help="skill folder under test, {skill} is replaced (default: skills/<skill>)")
    run.add_argument("--control", default="none", help="'none', or a skill folder to compare against")
    run.add_argument("--ids", nargs="*", help="only these question ids")
    run.add_argument("--work", help="parent of the scratch folder (default: the system temp folder)")
    summ = sub.add_parser("summary")
    summ.add_argument("--out", required=True)
    args = ap.parse_args()
    if args.cmd == "run":
        cmd_run(args)
    else:
        summarize(Path(args.out).resolve())


if __name__ == "__main__":
    os.environ.pop("CLAUDECODE", None)
    sys.exit(main())
