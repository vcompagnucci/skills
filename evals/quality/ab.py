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
import hashlib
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
CONCURRENCY = 2  # claude -p processes at a time by default, answers and judges alike (--concurrency)
BUSY_LOAD, MAX_LOAD = 20.0, 25.0  # 1-minute load: above BUSY at most 2 at a time, above MAX none start
DRAWS = 2000  # bootstrap resamples in compare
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

Also list, for each answer, the rubric items it fully meets, by number. A partly met item is not in the list.

Reply with one JSON object and nothing else:
{{"a_met": [numbers of the rubric items answer A fully meets, [] if none], "b_met": [...], "score_a": 0-10, \
"score_b": 0-10, "winner": "A" or "B" or "tie", "reason": "one sentence"}}"""


def question_skills(qdir: Path) -> list[str]:
    return sorted(p.stem for p in qdir.glob("*.json"))


def sha(data: bytes | str) -> str:
    return hashlib.sha256(data.encode() if isinstance(data, str) else data).hexdigest()[:16]


def positive(text: str) -> int:
    if int(text) < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return int(text)


def check_out(path: str | Path, repo: Path = REPO) -> Path:
    """The resolved --out folder, or a refusal: answers and verdicts must not land in the repo, not even through a link."""
    out = Path(path).expanduser().resolve()
    if out.is_relative_to(repo.resolve()):
        raise SystemExit(f"--out {out} is inside the repo ({repo}): results go outside it")
    return out


_slots = {"active": 0, "limit": CONCURRENCY}
_lock = threading.Lock()


def allowed_now() -> int:
    """How many claude -p may run right now: none under memory pressure 4 or load above MAX_LOAD, at most 2 above BUSY_LOAD."""
    out = subprocess.check_output(["sysctl", "-n", "kern.memorystatus_vm_pressure_level", "vm.loadavg"], text=True)
    pressure, load = int(out.split()[0]), float(out.split()[2])
    if pressure >= 4 or load > MAX_LOAD:
        return 0
    return min(2, _slots["limit"]) if load > BUSY_LOAD else _slots["limit"]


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


def inside(path: str | Path, root: Path) -> Path | None:
    """The path relative to root, or None when it is not inside root."""
    try:
        return Path(path).resolve().relative_to(root.resolve())
    except ValueError:
        return None


def read_label(path: str | None, plugin: Path | None) -> str | None:
    """A file a run read, relative to its plugin folder; a file elsewhere keeps only its name, never a home path."""
    if not path:
        return path
    rel = inside(path, plugin) if plugin else None
    return str(rel) if rel else f"(outside the plugin) {Path(path).name}"


def scrub_paths(text: str, roots: list[tuple[Path, str]]) -> str:
    """Replace each absolute prefix with its placeholder, as the path is written, resolved, and dash-encoded (Claude's
    project folders are named after the working folder with / turned into -), longest prefix first."""
    pairs = {}
    for root, placeholder in roots:
        for form in (str(root), str(root.resolve()), str(root.resolve()).replace("/", "-")):
            if len(form) > 3:
                pairs[form] = placeholder
    for form in sorted(pairs, key=len, reverse=True):
        text = text.replace(form, pairs[form])
    return text


def parse_stream(text: str, plugin: Path | None = None) -> dict:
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
                    meta["reads"].append(read_label(block.get("input", {}).get("file_path"), plugin))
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
    roots = [
        (desk.parent, "<scratch>"),
        (Path(tempfile.gettempdir()), "<scratch>"),
        (REPO, "<repo>"),
        (Path.home(), "~"),
    ]
    md.with_suffix(".jsonl").write_text(scrub_paths(p.stdout, [*([(plugin, "<plugin>")] if plugin else []), *roots]))
    meta = parse_stream(p.stdout, plugin)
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


def parse_met(raw: object, n_items: int) -> list[int] | None:
    """The rubric items (1-based) a judge says an answer fully meets: whole numbers from 1 to n_items, once each, sorted.

    None when the judge did not give a list, so the caller can ask again.
    """
    if not isinstance(raw, list):
        return None
    numbers = {int(str(x).strip()) for x in raw if str(x).strip().isdecimal()}
    return sorted(i for i in numbers if 1 <= i <= n_items)


def judge_record(verdict: dict, a_arm: str, n_items: int) -> dict:
    """One trial's verdict keyed by arm (t, c) instead of by position (A, B). Raises ValueError or KeyError on a bad reply."""
    b_arm = "c" if a_arm == "t" else "t"
    side = {a_arm: "a", b_arm: "b"}
    record = {
        "shown_as_A": a_arm,
        "n_items": n_items,
        "winner": {"A": a_arm, "B": b_arm}.get(verdict.get("winner"), "tie"),
        "reason": verdict.get("reason", ""),
    }
    for arm in ("t", "c"):
        met = parse_met(verdict.get(f"{side[arm]}_met"), n_items)
        if met is None:
            raise ValueError(f"no {side[arm]}_met list in the judge's reply")
        record[f"{arm}_score"] = verdict[f"score_{side[arm]}"]
        record[f"{arm}_met"] = met
    return record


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
            record = judge_record(verdict, a_arm, len(q["rubric"]))
        except (json.JSONDecodeError, KeyError, ValueError):
            if attempt == 2:
                return f"FAILED judge {q['id']} trial {trial}: {p.stdout[-300:]} {p.stderr[-300:]}"
            continue
        record = {**record, "judge_models": sorted(res.get("modelUsage", {})), "raw": verdict}
        dest.write_text(json.dumps(record, indent=1))
        return (
            f"ok judge {q['id']} trial {trial}: t {record['t_score']} ({len(record['t_met'])} items) "
            f"c {record['c_score']} ({len(record['c_met'])} items) winner {record['winner']}"
        )
    return "unreachable"


def arm_label(path: Path) -> str:
    """How arms.json names a skill folder: relative to the repo when inside it, else a hash of its path. Never absolute."""
    rel = inside(path, REPO)
    return f"{rel} @ {git_state(path)}" if rel else f"path-sha256:{sha(str(path.resolve()))} @ {git_state(path)}"


def git_state(path: Path) -> str:
    try:
        sha = subprocess.check_output(
            ["git", "-C", str(path), "rev-parse", "HEAD"], text=True, stderr=subprocess.DEVNULL
        ).strip()  # noqa: S607
        dirty = subprocess.check_output(
            ["git", "-C", str(path), "status", "--porcelain", "."], text=True, stderr=subprocess.DEVNULL
        ).strip()  # noqa: S607
    except (subprocess.CalledProcessError, FileNotFoundError):
        return "not in git"
    return sha + (" (with uncommitted changes)" if dirty else "")


def pool(fn, jobs: list) -> None:
    with ThreadPoolExecutor(_slots["limit"]) as ex:
        for line in ex.map(fn, jobs):
            print(line, flush=True)


def resume_problem(old: dict, new: dict) -> str:
    """Why a folder with answers already in it cannot take this run: its questions or its judge prompt were not these."""
    for key in ("questions_sha256", "judge_prompt_sha256"):
        if old and old.get(key) != new[key]:
            return f"{key} differs from the one in this results folder"
    return ""


def cmd_run(args: argparse.Namespace) -> None:
    out = check_out(args.out)  # first, so a refused --out has touched nothing
    _slots["limit"] = args.concurrency
    qdir = Path(args.questions).expanduser().resolve() if args.questions else QUESTIONS
    skills = question_skills(qdir) if args.all else args.skill
    ids = {i for item in args.ids or [] for i in item.split(",")}
    banks = {}
    for skill in skills:
        if not (qdir / f"{skill}.json").is_file():
            raise SystemExit(f"no {skill}.json in the questions folder {qdir}")
        banks[skill] = (qdir / f"{skill}.json").read_bytes()
    known = {q["id"] for raw in banks.values() for q in json.loads(raw)["questions"]}
    if ids - known:
        raise SystemExit(f"no question with id {', '.join(sorted(ids - known))}")
    work = Path(args.work or tempfile.gettempdir()).resolve() / f"desk-{out.name}"
    desk = work / "notes"
    desk.mkdir(parents=True, exist_ok=True)
    answer_jobs, judge_jobs = [], []
    for skill, raw in banks.items():
        qs = [q for q in json.loads(raw)["questions"] if not ids or q["id"] in ids]
        treat_src = Path(args.treatment.replace("{skill}", skill)) if args.treatment else REPO / "skills" / skill
        ctrl_src = None if args.control == "none" else Path(args.control.replace("{skill}", skill))
        arms = {
            "treatment": arm_label(treat_src),
            "control": "none" if ctrl_src is None else arm_label(ctrl_src),
            "k": args.k,
            "answer_model": ANSWER_MODEL,
            "judge_model": JUDGE_MODEL,
            "questions_path_sha256": sha(str(qdir / f"{skill}.json")),
            "questions_sha256": sha(raw),
            "judge_prompt_sha256": sha(JUDGE_PROMPT),
        }
        arms_file = out / skill / "arms.json"
        if problem := resume_problem(json.loads(arms_file.read_text()) if arms_file.exists() else {}, arms):
            raise SystemExit(f"{skill}: {problem}; use a new --out")
        plugins = {"t": build_plugin(treat_src, skill, work / skill / "t")}
        plugins["c"] = build_plugin(ctrl_src, skill, work / skill / "c") if ctrl_src else None
        arms_file.parent.mkdir(parents=True, exist_ok=True)
        arms_file.write_text(json.dumps(arms, indent=1))
        for q in qs:
            for trial in range(1, args.k + 1):
                answer_jobs += [(skill, q, arm, trial, plugins[arm], desk, out) for arm in ("t", "c")]
                judge_jobs.append((skill, q, trial, out))
    print(f"{len(answer_jobs)} answer runs ({ANSWER_MODEL}), {len(judge_jobs)} judge calls ({JUDGE_MODEL})", flush=True)
    pool(run_answer, answer_jobs)
    pool(run_judge, judge_jobs)
    shutil.rmtree(work, ignore_errors=True)
    summarize(out)


def mean(xs: list) -> float | None:
    return round(sum(xs) / len(xs), 2) if xs else None


def na(x: object) -> str:
    return "n/a" if x is None else str(x)


def length_only(score_change: float | None, items_change: float | None) -> bool:
    """A gain in score without a gain in rubric items hit: what a longer answer does, not a better one."""
    return score_change is not None and items_change is not None and score_change > 0 and items_change <= 0


def load_judged(skill_dir: Path) -> list[dict]:
    """Every judge verdict of one skill's results, with the question id, the trial and the chars of both answers."""
    records = []
    for qdir in sorted(p for p in skill_dir.iterdir() if p.is_dir()):
        for j in sorted(qdir.glob("judge*.json")):
            rec = json.loads(j.read_text())
            rec["trial"] = int(j.stem.removeprefix("judge"))
            rec["qid"] = qdir.name
            for arm in ("t", "c"):
                rec[f"{arm}_chars"] = json.loads((qdir / f"{arm}{rec['trial']}.json").read_text())["chars"]
            records.append(rec)
    return records


def results_dirs(out: Path) -> list[Path]:
    return sorted(p for p in out.iterdir() if p.is_dir() and (p / "arms.json").exists())


def gate(flagged: bool, items_change: float | None) -> str:
    if items_change is None:
        return "n/a (no item lists)"
    return "LENGTH-ONLY: score up, items hit not" if flagged else "ok"


def summarize(out: Path) -> None:
    rows, lines = {}, []
    detail = ["| question | trial | t | c | winner | reason |", "|---|---|---|---|---|---|"]
    for skill_dir in results_dirs(out):
        skill = skill_dir.name
        v, metas = load_judged(skill_dir), {"t": [], "c": []}
        for qdir in sorted(p for p in skill_dir.iterdir() if p.is_dir()):
            for arm in ("t", "c"):
                metas[arm] += [json.loads(m.read_text()) for m in sorted(qdir.glob(f"{arm}[0-9]*.json"))]
        for rec in v:
            if rec["winner"] != "t":
                detail.append(
                    f"| {rec['qid']} | {rec['trial']} | {rec['t_score']} | {rec['c_score']} | {rec['winner']} "
                    f"| {rec['reason'].replace('|', '/')} |"
                )
        if not v:
            continue
        n = len(v)
        trials = sorted({r["trial"] for r in v})
        per_trial = {t: mean([r["t_score"] - r["c_score"] for r in v if r["trial"] == t]) for t in trials}
        spread = [
            abs(a["t_score"] - b["t_score"])
            for a in v
            for b in v
            if a["qid"] == b["qid"] and a["trial"] == 1 and b["trial"] == 2
        ]
        decisive = [r for r in v if r["winner"] != "tie"]
        met = [r for r in v if "t_met" in r and "c_met" in r]  # verdicts that came with item lists
        n_items = sum(r["n_items"] for r in met)
        rows[skill] = {
            "questions": len({r["qid"] for r in v}),
            "pairs": n,
            "wins": sum(r["winner"] == "t" for r in v),
            "ties": sum(r["winner"] == "tie" for r in v),
            "losses": sum(r["winner"] == "c" for r in v),
            "mean_t": mean([r["t_score"] for r in v]),
            "mean_c": mean([r["c_score"] for r in v]),
            "delta": mean([r["t_score"] - r["c_score"] for r in v]),
            "delta_by_trial": per_trial,
            "t_trial_spread": mean(spread),
            "items_t": mean([len(r["t_met"]) for r in met]),
            "items_c": mean([len(r["c_met"]) for r in met]),
            "items_delta": mean([len(r["t_met"]) - len(r["c_met"]) for r in met]),
            "hit_rate_t": round(sum(len(r["t_met"]) for r in met) / n_items, 3) if n_items else None,
            "hit_rate_c": round(sum(len(r["c_met"]) for r in met) / n_items, 3) if n_items else None,
            "t_used_skill": f"{sum(bool(m['skill_calls']) for m in metas['t'])}/{len(metas['t'])}",
            "c_used_skill": f"{sum(bool(m['skill_calls']) for m in metas['c'])}/{len(metas['c'])}",
            "t_chars": mean([r["t_chars"] for r in v]),
            "c_chars": mean([r["c_chars"] for r in v]),
            "longer_won": f"{sum((r['t_chars'] > r['c_chars']) == (r['winner'] == 't') for r in decisive)}/{len(decisive)}",
            "t_tells": sum(m.get("tells", 0) for m in metas["t"]),
            "judge_models": sorted({m for r in v for m in r["judge_models"]}),
        }
        rows[skill]["length_only"] = length_only(rows[skill]["delta"], rows[skill]["items_delta"])
    lines += [
        "| skill | pairs | win rate | ties | losses | mean t | mean c | delta | delta by trial | t run spread |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for s, r in rows.items():
        lines.append(
            f"| {s} | {r['pairs']} | {r['wins'] / r['pairs']:.0%} | {r['ties']} | {r['losses']} | {r['mean_t']} "
            f"| {r['mean_c']} | {r['delta']:+} | {' / '.join(f'{d:+}' for d in r['delta_by_trial'].values())} "
            f"| {na(r['t_trial_spread'])} |"
        )
    lines += ["", "Rubric items fully met per answer (the judge's list, in the same call as the score):", ""]
    lines += [
        "| skill | items hit t | items hit c | items delta | hit rate t | hit rate c |",
        "|---|---|---|---|---|---|",
    ]
    lines += [
        f"| {s} | {na(r['items_t'])} | {na(r['items_c'])} | {na(r['items_delta'])} | {na(r['hit_rate_t'])} "
        f"| {na(r['hit_rate_c'])} |"
        for s, r in rows.items()
    ]
    lines += [
        "",
        "| skill | t used skill | c used skill | t chars | c chars | longer answer won | tells in t | length gate |",
    ]
    lines += ["|---|---|---|---|---|---|---|---|"]
    lines += [
        f"| {s} | {r['t_used_skill']} | {r['c_used_skill']} | {r['t_chars']} | {r['c_chars']} | {r['longer_won']} "
        f"| {r['t_tells']} | {gate(r['length_only'], r['items_delta'])} |"
        for s, r in rows.items()
    ]
    lines += ["", "Pairs where the treatment lost or tied:", "", *detail]
    (out / "summary.json").write_text(json.dumps(rows, indent=1))
    (out / "summary.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


METRICS = {
    "score (t-c)": lambda r: r["t_score"] - r["c_score"],
    "items hit (t-c)": lambda r: len(r["t_met"]) - len(r["c_met"]),
}


def bootstrap_change(base: dict[str, list[float]], cand: dict[str, list[float]], draws: int = DRAWS) -> tuple:
    """(base mean, candidate mean, low, high): the 95% interval is for candidate minus baseline, over the questions both
    have (each maps a question id to its trials' values).

    Each draw picks questions with replacement, then picks the trials of each picked question with replacement, so the
    interval counts both the spread between questions and the spread between runs. Seeded, so the same inputs give the
    same interval.
    """
    qids = sorted(base.keys() & cand.keys())
    rng = random.Random(0)  # noqa: S311

    def side_mean(side: dict[str, list[float]], picks: list[str]) -> float:
        values = [rng.choice(side[q]) for q in picks for _ in side[q]]
        return sum(values) / len(values)

    def pooled(side: dict[str, list[float]]) -> float:
        values = [x for q in qids for x in side[q]]
        return sum(values) / len(values)

    changes = sorted(
        side_mean(cand, picks) - side_mean(base, picks)
        for picks in (rng.choices(qids, k=len(qids)) for _ in range(draws))
    )
    return pooled(base), pooled(cand), changes[int(0.025 * draws)], changes[int(0.975 * draws) - 1]


def by_question(records: list[dict], metric) -> dict[str, list[float]]:
    out: dict[str, list[float]] = {}
    for r in records:
        out.setdefault(r["qid"], []).append(metric(r))
    return out


def arms_problems(base: dict, cand: dict) -> tuple[list[str], list[str]]:
    """What differs between two results folders' arms.json: (breaks the comparison, worth knowing)."""
    fatal = [k for k in ("questions_sha256", "judge_prompt_sha256") if base.get(k) != cand.get(k)]
    warn = [k for k in ("control", "k", "answer_model", "judge_model") if base.get(k) != cand.get(k)]
    return fatal, warn


def compare(base_out: Path, cand_out: Path, draws: int = DRAWS) -> list[str]:
    """Candidate against baseline, each already judged against the same control: the change in each metric with its interval."""
    lines = [
        "| skill | questions | metric | baseline | candidate | change | 95% interval | excludes 0 |",
        "|---|---|---|---|---|---|---|---|",
    ]
    notes = []
    cand_dirs = {p.name: p for p in results_dirs(cand_out)}
    for base_dir in results_dirs(base_out):
        skill = base_dir.name
        if skill not in cand_dirs:
            continue
        fatal, warn = arms_problems(
            json.loads((base_dir / "arms.json").read_text()), json.loads((cand_dirs[skill] / "arms.json").read_text())
        )
        if fatal:
            raise SystemExit(
                f"{skill}: {', '.join(fatal)} differ between the two folders, so the numbers do not compare"
            )
        notes += [f"{skill}: {k} differs between the two folders" for k in warn]
        base, cand = load_judged(base_dir), load_judged(cand_dirs[skill])
        if not all("t_met" in r and "c_met" in r for r in base + cand):
            raise SystemExit(f"{skill}: a verdict has no item list (judged before items hit existed)")
        shared = {r["qid"] for r in base} & {r["qid"] for r in cand}
        if not shared:
            notes.append(f"{skill}: no question in both folders")
            continue
        change = {}
        for name, metric in METRICS.items():
            b, c = by_question(base, metric), by_question(cand, metric)
            b_mean, c_mean, lo, hi = bootstrap_change(b, c, draws)
            change[name] = c_mean - b_mean
            lines.append(
                f"| {skill} | {len(shared)} | {name} | {b_mean:+.2f} | {c_mean:+.2f} | {change[name]:+.2f} "
                f"| [{lo:+.2f}, {hi:+.2f}] | {'yes' if lo > 0 or hi < 0 else 'no'} |"
            )
        t_chars = [mean([r["t_chars"] for r in side if r["qid"] in shared]) for side in (base, cand)]
        notes.append(f"{skill}: t answer chars {t_chars[0]} -> {t_chars[1]}")
        if length_only(change["score (t-c)"], change["items hit (t-c)"]):
            notes.append(f"{skill}: LENGTH-ONLY: the score rose and the items hit did not")
    return [*lines, "", *notes]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    run = sub.add_parser("run")
    pick = run.add_mutually_exclusive_group(required=True)
    pick.add_argument("--skill", action="append")
    pick.add_argument("--all", action="store_true")
    run.add_argument("--out", required=True, help="results folder, outside the repo")
    run.add_argument("--questions", help="folder with <skill>.json files (default: evals/quality/questions)")
    run.add_argument("--k", type=positive, default=2, help="trials per arm and question (agent-evals asks 15)")
    run.add_argument("--concurrency", type=positive, default=CONCURRENCY, help="claude -p processes at a time")
    run.add_argument("--treatment", help="skill folder under test, {skill} is replaced (default: skills/<skill>)")
    run.add_argument("--control", default="none", help="'none', or a skill folder to compare against")
    run.add_argument("--ids", nargs="*", help="only these question ids (space or comma separated)")
    run.add_argument("--work", help="parent of the scratch folder (default: the system temp folder)")
    summ = sub.add_parser("summary")
    summ.add_argument("--out", required=True)
    comp = sub.add_parser("compare", help="change in score and items hit between two results folders")
    comp.add_argument("baseline")
    comp.add_argument("candidate")
    args = ap.parse_args()
    if args.cmd == "run":
        cmd_run(args)
    elif args.cmd == "summary":
        summarize(check_out(args.out))
    else:
        print("\n".join(compare(Path(args.baseline).resolve(), Path(args.candidate).resolve())))


if __name__ == "__main__":
    os.environ.pop("CLAUDECODE", None)
    sys.exit(main())
