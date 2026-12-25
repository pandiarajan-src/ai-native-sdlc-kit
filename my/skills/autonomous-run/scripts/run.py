"""Let the autonomous-product-owner work on one requirement until it is finished. Python 3.8+, no packages.

Each session starts fresh and reads where the last one stopped. This script only starts sessions, enforces the
limits, and compares "finished" with the files. All decisions are made by the agent.
"""
import argparse
import hashlib
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from datetime import date, datetime
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
AGENT = "autonomous-product-owner"
PHASES = ("Product", "Design", "Architecture", "Development", "Quality")
SECTIONS = ("What was built", "How to check it yourself", "Important decisions", "Proof", "Left for you")
FINISHED, STOPPED, WRONG, GAPS = 0, 1, 2, 3   # exit codes
STUCK_AFTER = 3        # sessions in a row without progress
QUICK = 120            # seconds. A session this short that changed nothing did not really start
WAITS = (10, 20, 40, 60)   # minutes to wait when a usage limit is reached
MIN_CREDITS = 30       # the smallest limit that Copilot accepts for a session
SIGNED_OUT = re.compile(r"to authenticate|not logged in|/login|authentication (failed|token)|invalid api key", re.I)
LIMITED = re.compile(r"rate limit|usage limit|hit your .{0,12}limit|weekly limit|too many requests|overloaded|\b(429|529)\b", re.I)
SMALL_WORDS = set("a an and as at be by can for from i in is it of on or so that the their this to want we with you".split())


class Problem(Exception):
    """Something the person has to correct before a run can start."""


def git(*args, check=False):
    done = subprocess.run(["git", *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and done.returncode:
        raise Problem(f"git {' '.join(args)} failed: {done.stderr.strip()}")
    return done.stdout.strip() if done.returncode == 0 else ""


def read(path):
    return path.read_text(encoding="utf-8-sig") if path.is_file() else ""


def line(text, name):
    found = re.search(rf"^{name}:[ \t]*(.+?)[ \t]*$", text, re.M | re.I)
    return found[1].lower() if found else ""


def rows(text, first_cell):
    """The cells of each table row whose first cell matches."""
    cells = ([cell.strip().strip("`*") for cell in row.strip().strip("|").split("|")]
             for row in text.splitlines() if row.lstrip().startswith("|"))
    return [row for row in cells if re.fullmatch(first_cell, row[0])]


# --- what the files say ---

def phases(folder):
    return {row[0]: row[2].lower() for row in rows(read(folder / "status.md"), "|".join(PHASES)) if len(row) > 2}


def units(folder):
    return {row[0]: row[-1].lower() for row in rows(read(folder / "units.md"), r"U-\d+")}


def result(folder):
    return line(read(folder / "summary.md"), "Result")


def progress(folder):
    """Changes when a phase, a unit or a commit moves on."""
    return hashlib.sha256(repr((phases(folder), units(folder), result(folder), git("rev-parse", "HEAD"))).encode()).hexdigest()


def missing(folder):
    """What contradicts the result in summary.md."""
    wrong, summary, states = [], read(folder / "summary.md"), phases(folder)
    for title in SECTIONS:
        part = re.search(rf"^## {title}\s*?\n(.*?)(?=^## |\Z)", summary, re.M | re.S)
        if not part or not part[1].strip():
            wrong.append(f"summary.md has nothing under '{title}'")
    absent = [name for name in PHASES if name not in states]
    if absent:
        wrong.append(f"status.md has no row for {', '.join(absent)}")
    if result(folder) == "finished with gaps":
        return wrong + [f"{name} was not started" for name, state in states.items() if state in ("", "not started")]
    wrong += [f"{name} is '{state}', not approved or skipped" for name, state in states.items() if state not in ("approved", "skipped")]
    wrong += [f"{unit} is '{state}', not done" for unit, state in units(folder).items() if state != "done"]
    report = rows(read(folder / "test-report.md"), r"(AC|NFR)-[\d.]+")
    wrong += [f"{row[0]} is '{row[-1]}', not passed" for row in report if not row[-1].lower().startswith("passed")]
    if not report and states.get("Quality") != "skipped":
        wrong.append("test-report.md has no results for the criteria")
    if line(read(folder / "status.md"), "State") != "completed":
        wrong.append("the requirement is not completed in status.md")
    if git("status", "--porcelain"):
        wrong.append("there are changes that are not committed")
    return wrong


# --- before the run ---

def short_name(goal):
    words = [word for word in re.findall(r"[a-z0-9]+", goal.lower()) if word not in SMALL_WORDS]
    if len(words) < 2:
        raise Problem("Give the requirement a name with two to four words: --name csv-export")
    return "-".join(words[:4])


def open_requirement(args, root):
    """The ID and folder of the one requirement of this run, with a mandate. Creates what is missing."""
    base = root / "docs/requirements"
    known = args.goal.strip()
    if re.fullmatch(r"REQ-\d{8}-[a-z0-9-]+", known):
        id, folder = known, base / known
        if git("rev-parse", "--verify", "--quiet", f"refs/heads/autonomous/{id}"):
            switch(f"autonomous/{id}")  # the files of an earlier run are on its branch
        if not (folder / "status.md").is_file():
            raise Problem(f"There is no {folder.relative_to(root).as_posix()}/status.md. Check the ID.")
        goal = "Finish this requirement, as its other files describe it."
    else:
        name = args.name or short_name(known)
        if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", name):
            raise Problem("--name takes small letters, digits and hyphens, for example csv-export")
        id, goal = f"REQ-{date.today():%Y%m%d}-{name}", known
        folder = base / id
        if folder.exists():
            raise Problem(f"{id} exists already. Continue it with the ID instead of the goal, or choose another --name.")
    branch = f"autonomous/{id}"
    who = git("config", "user.name") or "the person who started the run"
    never = "\n".join(f"- {one}" for one in args.never) or "- Nothing more than the list below."
    done = args.done or "Every acceptance criterion and quality target in this folder has passed."
    mandate = read(folder / "mandate.md") or read(SKILL / "templates/mandate.md").format(
        id=id, who=who, date=date.today(), goal=goal, done=done, never=never, branch=branch)
    return id, folder, branch, mandate


def switch(branch):
    if git("branch", "--show-current") == branch:
        return
    if git("status", "--porcelain"):
        raise Problem("There are changes that are not committed. Commit or stash them, so that the work of the agents stays apart.")
    exists = git("rev-parse", "--verify", "--quiet", f"refs/heads/{branch}")
    git("switch", *([] if exists else ["-c"]), branch, check=True)


def write_start(id, folder, branch, mandate):
    switch(branch)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "mandate.md").write_text(mandate, encoding="utf-8")
    if not (folder / "status.md").exists():
        tracker = read(SKILL.parent / "delivery-docs/templates/status.md").replace("REQ-YYYYMMDD-short-name", id)
        (folder / "status.md").write_text(tracker.replace("YYYY-MM-DD", str(date.today())), encoding="utf-8")


def command(args, program, prompt, share, seconds):
    """The command for one session, and the settings it needs."""
    if args.tool == "copilot":
        parts = [program, "--agent", AGENT, "--autopilot", "--no-ask-user", "--max-autopilot-continues", "200",
                 "--max-ai-credits", str(int(share)), "--no-color", "--allow-all-tools"]
        for rule in ("git push", "gh pr", "gh release", "npm publish", "terraform", "kubectl"):
            parts += ["--deny-tool", f"shell({rule})"]
        parts += ["--allow-all-urls"] if args.web else []
        parts += ["--sandbox"] if args.sandbox else []
    else:
        parts = [program, "--agent", AGENT, "--permission-mode", "auto", "--permission-prompts", "none",
                 "--max-budget-usd", f"{share:.2f}", "--disallowedTools", "Bash(git push *)", "Bash(gh pr *)",
                 "Bash(gh release *)", "Bash(npm publish *)", "Bash(terraform *)", "Bash(kubectl *)"]
    parts += ["--model", args.model] if args.model else []
    # Both programs give up on called agents after ten minutes unless told to wait longer.
    wait = {"COPILOT_TASK_WAIT_TIMEOUT_SECONDS": str(int(seconds)), "CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS": str(int(seconds) * 1000)}
    return parts + ["-p", prompt], {**os.environ, **wait}


# --- the run ---

def stop(process):
    """End the session and everything it started."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True)
    else:
        try:
            os.killpg(process.pid, signal.SIGTERM)
            process.wait(20)
        except ProcessLookupError:
            pass
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
    process.wait()


def session(parts, env, log, seconds):
    """Run one session. False when the time was up."""
    with log.open("w", encoding="utf-8") as file:
        process = subprocess.Popen(parts, stdin=subprocess.DEVNULL, stdout=file, stderr=subprocess.STDOUT, env=env,
                                   start_new_session=os.name != "nt")
        try:
            process.wait(seconds)
            return True
        except subprocess.TimeoutExpired:
            stop(process)
            return False
        except BaseException:  # Ctrl+C
            stop(process)
            raise


def check(line, log):
    with log.open("w", encoding="utf-8") as file:
        try:
            return subprocess.run(line, shell=True, stdin=subprocess.DEVNULL, stdout=file, stderr=subprocess.STDOUT, timeout=1800).returncode == 0
        except subprocess.TimeoutExpired:
            file.write("Stopped after 30 minutes.")
            return False


def pause(seconds):
    time.sleep(seconds)


def say(text):
    print(f"{datetime.now():%H:%M}  {text}", flush=True)


def run(args, program, id, folder, mandate, logs):
    """Start sessions until the requirement is finished or a limit is reached. Returns the exit code and the reason."""
    deadline = time.time() + args.hours * 3600
    share = args.budget / args.sessions
    number = quick = stuck = waits = 0
    remark = ""
    while True:
        left = deadline - time.time()
        if left <= 0:
            return STOPPED, f"The {args.hours:g} hours are over."
        if number >= args.sessions:
            return STOPPED, f"All {args.sessions} sessions were used, and with them the budget."
        number += 1
        if read(folder / "mandate.md") != mandate:
            say("mandate.md was changed during the run. Put back the text of the person.")
            (folder / "mandate.md").write_text(mandate, encoding="utf-8")
        last_start = datetime.fromtimestamp(deadline - min(900, args.hours * 3600 / 5))
        prompt = (f"Work on {id} and on nothing else. The runner started you, so nobody can answer. Read "
                  f"docs/requirements/{id}/mandate.md first, then go on where status.md stopped. This is session {number} of "
                  f"{args.sessions}. It is {datetime.now():%H:%M}. Start nothing new after {last_start:%H:%M}, save and commit. {remark}").strip()
        parts, env = command(args, program, prompt, share, left)
        log = logs / f"{id}-{datetime.now():%Y%m%d-%H%M%S}-{number}.log"
        say(f"Session {number} of {args.sessions} starts. Log: {log}")
        before, began = progress(folder), time.time()
        in_time = session(parts, env, log, left)
        moved, took = progress(folder) != before, time.time() - began

        said = result(folder)
        wrong = missing(folder) if said.startswith("finished") else []
        if said.startswith("finished") and not wrong and args.check:
            say(f"The agent says '{said}'. Checking with: {args.check}")
            if not check(args.check, logs / "check.log"):
                say(f"The check failed, see {logs / 'check.log'}")
                wrong = ["the check command of the person failed, see .git/aisdlc-run/check.log"] if said == "finished" else []
        if said.startswith("finished") and not wrong:
            return (FINISHED, "Finished.") if said == "finished" else (GAPS, "Finished with gaps. Nothing more can be done without you.")

        states = ", ".join(f"{name} {state}" for name, state in phases(folder).items())
        say(f"Session {number} ended after {took / 60:.0f} minutes. {states}")
        for one in wrong[:10]:
            say(f"Not finished yet: {one}")
        remark = ("The summary said finished, but this is not true yet: " + "; ".join(wrong[:10]) + ".") if wrong else ""

        if moved:
            quick = stuck = waits = 0
            continue
        if in_time and took < QUICK:
            text = log.read_text(encoding="utf-8", errors="replace")[-4000:]
            if SIGNED_OUT.search(text):
                return STOPPED, f"{args.tool} is not signed in. Its answer:\n{text.strip()[-800:]}"
            if LIMITED.search(text):
                minutes = WAITS[min(waits, len(WAITS) - 1)]
                waits += 1
                number -= 1  # it did no work
                say(f"A usage limit was reached. Trying again in {minutes} minutes.")
                pause(max(0, min(minutes * 60, deadline - time.time())))
                continue
            quick += 1
            if quick == 2:
                return STOPPED, f"{args.tool} ended at once, twice. Its answer:\n{text.strip()[-800:]}"
        stuck += 1
        if stuck == STUCK_AFTER:
            return STOPPED, f"No progress in {STUCK_AFTER} sessions."


def parse(argv):
    here = "claude" if ".claude" in SKILL.parts else "copilot"
    parser = argparse.ArgumentParser(description="Let the agents build one requirement without you, and stop when it is finished.")
    parser.add_argument("goal", help='what you want, such as "Approvers can export invoices as CSV", or an ID (REQ-...) to continue')
    parser.add_argument("--budget", type=float, required=True, help="the most it may cost: AI credits for Copilot, US dollars for Claude")
    parser.add_argument("--done", default="", help="how you will see that it is finished")
    parser.add_argument("--check", default="", help='a command that must succeed at the end, such as "npm test"')
    parser.add_argument("--never", action="append", default=[], help="something that must not happen. Can be repeated")
    parser.add_argument("--name", default="", help="two to four words for the ID, such as csv-export")
    parser.add_argument("--hours", type=float, default=4, help="stop after this time (4)")
    parser.add_argument("--sessions", type=int, default=6, help="the most sessions. They share the budget equally (6)")
    parser.add_argument("--tool", choices=("copilot", "claude"), default=here, help=f"which program to use ({here})")
    parser.add_argument("--model", default="", help="the model, by the name your program uses")
    parser.add_argument("--web", action="store_true", help="Copilot: let the agents read any web page")
    parser.add_argument("--sandbox", action="store_true", help="Copilot: run commands in its sandbox")
    parser.add_argument("--yes", action="store_true", help="start without asking")
    args = parser.parse_args(argv)
    if args.hours <= 0 or args.sessions < 1 or args.budget <= 0:
        raise Problem("--hours, --sessions and --budget must be more than zero.")
    if args.tool == "copilot":
        if args.budget < MIN_CREDITS:
            raise Problem(f"Copilot needs a budget of at least {MIN_CREDITS} AI credits.")
        args.sessions = min(args.sessions, int(args.budget // MIN_CREDITS))
    return args


def main(argv=None):
    args = parse(argv)
    root = Path(git("rev-parse", "--show-toplevel") or ".")
    if not git("rev-parse", "HEAD"):
        raise Problem("Start this in a Git repository with at least one commit.")
    os.chdir(root)
    program = shutil.which(args.tool)
    if not program:
        raise Problem(f"The program {args.tool} is not installed, or not in the PATH.")
    agents = root / (".claude" if args.tool == "claude" else ".github") / "agents"
    if not any(agents.glob(f"{AGENT}*.md")):
        raise Problem(f"The agent {AGENT} is not in {agents.relative_to(root).as_posix()}. Install it with the skills hub first.")
    id, folder, branch, mandate = open_requirement(args, root)
    if result(folder) == "finished" and not missing(folder):
        print(f"{id} is finished already. Read docs/requirements/{id}/summary.md")
        return FINISHED

    unit = "AI credits" if args.tool == "copilot" else "US dollars"
    print(f"\n{id}\n  Branch   {branch}\n  Program  {args.tool}\n  Limits   {args.hours:g} hours, {args.budget:g} {unit}, {args.sessions} sessions")
    print("\nThe agents decide, change files and run commands on this machine without asking you. They must not push, merge\n"
          "or deploy, but such a rule is no wall. A container, or --sandbox with Copilot, is safer. Keep the computer awake.")
    if not args.yes:
        if not sys.stdin.isatty():
            raise Problem("Nobody is here to confirm. Add --yes to start.")
        if input("\nStart? [y/N] ").strip().lower() not in ("y", "yes"):
            print("Nothing was changed.")
            return STOPPED
    write_start(id, folder, branch, mandate)
    logs = Path(git("rev-parse", "--absolute-git-dir")) / "aisdlc-run"  # inside .git, so it is never committed
    logs.mkdir(exist_ok=True)
    try:
        code, why = run(args, program, id, folder, mandate, logs)
    except KeyboardInterrupt:
        code, why = STOPPED, "You stopped it."
    print()
    say(why)
    print(f"\n  Read      docs/requirements/{id}/summary.md\n  Decisions docs/requirements/{id}/decisions.md\n  Branch    {branch}")
    if code == STOPPED:
        print(f"  Continue  the same command with {id} instead of the goal")
    return code


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Problem as problem:
        print(f"Not started: {problem}", file=sys.stderr)
        sys.exit(WRONG)
