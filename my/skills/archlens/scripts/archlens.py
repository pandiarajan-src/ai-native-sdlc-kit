#!/usr/bin/env python3
"""Helper of the archlens skill. It needs only Python 3.8+ and never changes a file in the repository.

  archlens.py start [initial|update]   choose the mode and list what changed since the last run
  archlens.py check [--render]         check docs/architectureDDMMYYYY.md and docs/archlens.json
"""
import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from datetime import date, datetime
from fnmatch import fnmatchcase
from pathlib import Path
from urllib.parse import unquote

SECTIONS = ["Project Overview", "Tech Stack", "Repository Structure", "Architecture",
            "Third-Party Components & Integration Points", "Data Flow", "Cloud Infrastructure & Deployment",
            "Design Patterns & Conventions", "Build, Run & Scripts", "Dependencies & Environment", "Open Questions"]
HEADINGS = [f"{n}. {title}" for n, title in enumerate(SECTIONS, 1)] + ["Changelog"]
DIAGRAMS = ["c4-context", "c4-container", "c4-component", "c4-code", "flow-primary", "flow-critical", "flow-error",
            "data-model", "deployment"]
ALWAYS_DRAWN = {"c4-context", "c4-container"}
STATE = "docs/archlens.json"
DOCUMENT = re.compile(r"architecture(\d{8})\.md")
# Our own output, and skills that were deployed into the repository, are not part of its architecture.
IGNORED = re.compile(r"docs/(archlens\.json|architecture\d{8}\.md)$|\.aisdlc/|\.(claude|github|agents)/skills/")
SECRETS = {
    "private key": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    "AWS key": r"\b(AKIA|ASIA)[0-9A-Z]{16}\b",
    "GitHub token": r"\b(gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{50,})",
    "Slack token": r"\bxox[abprs]-[A-Za-z0-9-]{10,}",
    "API key": r"\bsk[-_](live[-_]|ant-|proj-)?[A-Za-z0-9_-]{24,}",
    "password in a URL": r"\w+://[^\s:/@<>{}$*]+:[^\s:/@<>{}$*]+@",
}


# --- the repository ---

def git(root, *args):
    """The output of a git command, or None if it failed."""
    result = subprocess.run(["git", "-C", str(root), *args], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    return result.stdout.decode("utf-8", "surrogateescape") if result.returncode == 0 else None


def find_root():
    top = git(Path.cwd(), "rev-parse", "--show-toplevel")
    return (Path(top.strip()), True) if top else (Path.cwd(), False)


def list_files(root, has_git):
    if has_git:
        names = (git(root, "ls-files", "-co", "--exclude-standard", "-z") or "").split("\0")
        names = [n for n in names if n and (root / n).exists()]
    else:
        names = [p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()]
    return sorted({n for n in names if not IGNORED.match(n)})


def fingerprint(path):
    return hashlib.sha1(path.read_bytes()).hexdigest() if path.is_file() else "deleted"


def changes_since(root, base):
    """The status of each file that differs from a commit, including changes that are not committed."""
    parts = (git(root, "diff", "--name-status", "--no-renames", "-z", base, "--") or "").split("\0")
    changed = {name: status[0] for status, name in zip(parts[::2], parts[1::2])}
    for name in (git(root, "ls-files", "-o", "--exclude-standard", "-z") or "").split("\0"):
        if name:
            changed[name] = "A"
    return {name: status for name, status in changed.items() if not IGNORED.match(name)}


def matches(name, pattern):
    pattern = pattern[2:] if pattern.startswith("./") else pattern
    return name == pattern or fnmatchcase(name, pattern) or name.startswith(pattern.rstrip("/") + "/")


def documents(root):
    folder = root / "docs"
    return sorted(p for p in folder.glob("architecture*.md") if DOCUMENT.fullmatch(p.name)) if folder.is_dir() else []


def load_state(root):
    """The content of archlens.json, and the problem with it if it cannot be read."""
    path = root / STATE
    if not path.exists():
        return {}, None
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as error:
        return {}, f"{STATE} is not valid JSON: {error}"
    return (state, None) if isinstance(state, dict) else ({}, f"{STATE} must contain an object")


# --- the document ---

def without_code_blocks(text):
    return re.sub(r"^(```+|~~~+).*?^\1[ \t]*$", "", text, flags=re.M | re.S)


def split_sections(text):
    """The text below each ## heading. Headings inside code blocks do not count."""
    sections, title, fence = {}, None, None
    for line in text.splitlines():
        mark = re.match(r"(```+|~~~+)", line)
        if mark and (fence is None or line.strip() == fence):
            fence = mark.group(1) if fence is None else None
        if fence is None and line.startswith("## "):
            title = line[3:].strip()
            sections[title] = []
        elif title:
            sections[title].append(line)
    return {title: "\n".join(lines).strip() for title, lines in sections.items()}


def questions(text):
    """Each open question of section 11, with its answer and status."""
    found = []
    for block in re.split(r"^### (?=Q\d)", split_sections(text).get(HEADINGS[10], ""), flags=re.M)[1:]:
        title = block.splitlines()[0]
        status = re.search(r"\*\*Status:\*\*[ \t]*(\w+)", block)
        answer = re.search(r"\*\*Answer:\*\*(.*?)(?=^\s*- \*\*|\Z)", block, flags=re.M | re.S)
        found.append({"id": re.match(r"Q\d+", title).group(), "question": title,
                      "answer": answer.group(1).strip() if answer else None,
                      "status": status.group(1).capitalize() if status else None})
    return found


# --- diagrams ---

def quote_problems(line):
    """Labels without quotes break on brackets and other special characters."""
    bare = re.search(r"\b\w+[\[({]+[/\\]?(?![\[({/\\\"])[^\s]", line)
    return bool(bare) or any(label.strip() != '""' for label in re.findall(r"\|([^|]*)\|", line))


def read_flowchart(lines):
    declared, groups, used, errors = set(), set(), set(), []
    depth = 0
    for line in lines:
        line = re.sub(r'"[^"]*"', '""', line)
        word = line.split()[0]
        if '"' in line.replace('""', ""):
            errors.append(f"a double quote is missing: {line}")
        if word == "subgraph":
            depth += 1
            groups.update(re.findall(r"^subgraph\s+(\w+)", line))
            continue
        if word == "end":
            depth -= 1
            continue
        if word in ("classDef", "class", "style", "linkStyle", "click", "direction"):
            continue
        if quote_problems(line):
            errors.append(f"put this label in double quotes: {line}")
        declared.update(re.findall(r"\b([A-Za-z_]\w*)(?=[\[({]|>\")", line))
        line = re.sub(r"\|[^|]*\|", " ", line)
        for piece in re.split(r"\s+[<ox]?[-=.~]{2,}[>ox]?\s+|\s+&\s+", line):
            used.update(re.findall(r"^\s*([A-Za-z_]\w*)", piece))
    if depth:
        errors.append("the number of 'subgraph' and 'end' lines differs")
    if "end" in declared | used:
        errors.append("a node must not be named 'end'")
    return declared, used - declared - groups - {"end"}, errors


def read_sequence(lines):
    declared, used, errors = set(), set(), []
    for line in lines:
        person = re.match(r"(?:create\s+)?(?:participant|actor)\s+(\w+)", line)
        message = re.match(r"(\w+)\s*<{0,2}--?(?:>>|>|x|\))\s*[+-]?\s*(\w+)\s*:", line)
        if person:
            declared.add(person.group(1))
        elif message:
            used.update(message.groups())
            if ";" in line:
                errors.append(f"a ';' ends the message too early: {line}")
    opened = sum(bool(re.match(r"(alt|opt|loop|par|critical|break|rect|box)\b", line)) for line in lines)
    if opened != lines.count("end"):
        errors.append("the number of blocks (alt, opt, loop ...) and 'end' lines differs")
    return declared, used - declared, errors


def read_blocks(pattern):
    def read(lines):
        return {m.group(1) for m in (re.match(pattern, line) for line in lines) if m}, set(), []
    return read


READERS = {
    "flowchart": read_flowchart,
    "sequenceDiagram": read_sequence,
    "erDiagram": read_blocks(r"([\w-]+)(?:\[[^\]]*\])?\s*\{"),
    "classDiagram": read_blocks(r"class\s+(\w+)"),
    "stateDiagram-v2": read_blocks(r"state\s+(?:\"[^\"]*\"\s+as\s+)?(\w+)"),
}


def find_diagrams(text):
    """Each mermaid block as (marker or None, code)."""
    pattern = r"(?:<!--\s*diagram:\s*([\w-]+)\s*-->[ \t]*\n\s*)?^```mermaid[ \t]*\n(.*?)^```[ \t]*$"
    return re.findall(pattern, text, flags=re.M | re.S)


def check_diagram(name, code, nodes):
    lines = [line.strip() for line in code.splitlines()]
    lines = [line for line in lines if line and not line.startswith("%%")]
    kind = lines[0].split()[0] if lines else "nothing"
    if kind not in READERS:
        return [f"use one of {', '.join(READERS)}, not {kind}"]
    declared, undeclared, errors = READERS[kind](lines[1:])
    if not declared:
        errors.append("no declared nodes found")
    errors += [f"'{node}' is used but not declared" for node in sorted(undeclared)]
    errors += [f"node '{node}' has no evidence in {STATE}" for node in sorted(declared - set(nodes))]
    errors += [f"node '{node}' is in {STATE} but not in the diagram" for node in sorted(set(nodes) - declared)]
    return errors


# --- start ---

def start(wanted):
    root, has_git = find_root()
    state, problem = load_state(root)
    docs = documents(root)
    warnings = [problem] if problem else []
    last = state.get("last_run") or {}
    base = last.get("commit")
    current = root / "docs" / str(state.get("document"))
    head = (git(root, "rev-parse", "--verify", "HEAD") or "").strip() or None

    if not docs and not state:
        blocker = "there is no earlier run"
    elif problem or not last:
        blocker = f"{STATE} has no complete earlier run"
    elif current not in docs:
        blocker = f"the document named in {STATE} is missing"
    elif not has_git or not base:
        blocker = "without a Git commit there is nothing to compare with"
    elif git(root, "cat-file", "-e", base + "^{commit}") is None:
        blocker = f"commit {base[:12]} of the last run is not in this clone"
        warnings.append("If this is a shallow clone, 'git fetch --unshallow' may bring the commit back.")
    else:
        blocker = None

    if wanted == "initial":
        mode, reason = "initial", "the user asked for it"
    elif blocker:
        mode, reason = "initial", blocker
        if wanted == "update":
            warnings.append("An update was asked for, but it is not possible. Tell the user why before you start.")
    else:
        mode, reason = "update", "the user asked for it" if wanted else f"there is a document from {last.get('date')}"

    files = list_files(root, has_git)
    if has_git and git(root, "check-ignore", "-q", STATE) is not None:
        warnings.append("Git ignores docs/ here, so the team will not get the document.")
    if len(docs) > 1:
        warnings.append("There is more than one architecture document. Only one may stay: " + ", ".join(d.name for d in docs))
    dirty = changes_since(root, "HEAD") if head else {}
    output = {
        "mode": mode, "reason": reason, "root": root.as_posix(),
        "document": f"docs/architecture{date.today():%d%m%Y}.md",
        "existing_documents": [f"docs/{d.name}" for d in docs],
        "document_uncommitted": any(not has_git or git(root, "status", "--porcelain", "--ignored", "--", f"docs/{d.name}")
                                    for d in docs),
        "branch": (git(root, "branch", "--show-current") or "").strip() or None,
        "last_run": {"mode": mode, "date": f"{date.today():%Y-%m-%d}", "commit": head,
                     "dirty": {name: fingerprint(root / name) for name in sorted(dirty)}},
    }
    if state.get("progress"):
        output["progress"] = state["progress"]
    if docs:
        document = current if current in docs else docs[-1]
        output["answered_questions"] = [q for q in questions(document.read_text(encoding="utf-8"))
                                        if q["answer"] and q["status"] == "Open"]
    if mode == "initial":
        output["inventory"] = {
            "files": len(files),
            "top_level": dict(sorted(Counter(n.split("/")[0] + "/" if "/" in n else n for n in files).items())),
            "types": dict(Counter(Path(n).suffix or Path(n).name for n in files).most_common(20)),
        }
    else:
        before = last.get("dirty") or {}
        changed = changes_since(root, base)
        for name in before:
            changed.setdefault(name, "M")  # it was changed back since the last run
        changed = {n: s for n, s in sorted(changed.items()) if before.get(n) != fingerprint(root / n)}
        sections = state.get("sections") or {}
        diagrams = {name: [p for paths in (d.get("nodes") or {}).values() for p in paths]
                    for name, d in (state.get("diagrams") or {}).items()}
        affected = {n for n, patterns in sections.items() if any(matches(c, p) for c in changed for p in patterns)}
        if any(status != "M" for status in changed.values()):
            affected.add("3")  # files came or went, so the structure may differ
        output.update({
            "base": base,
            "changed": changed,
            "affected_sections": [f"{n}. {title}" for n, title in enumerate(SECTIONS, 1) if str(n) in affected],
            "affected_diagrams": [d for d, paths in diagrams.items() if any(matches(c, p) for c in changed for p in paths)],
            "unmapped": [c for c in changed if not any(matches(c, p) for patterns in sections.values() for p in patterns)],
        })
    if warnings:
        output["warnings"] = warnings
    print(json.dumps(output, indent=2, ensure_ascii=False))
    return 0


# --- check ---

def check(render=False, puppeteer_config=None):
    root, has_git = find_root()
    state, problem = load_state(root)
    docs = documents(root)
    errors, notes = [problem] if problem else [], []
    if not state and not problem:
        errors.append(f"{STATE} is missing")
    if len(docs) != 1:
        errors.append(f"docs/ must have exactly one architectureDDMMYYYY.md, found {len(docs)}")
    if not docs:
        return report(errors, notes)
    document = root / "docs" / str(state.get("document"))
    if document not in docs:
        errors.append(f"{STATE} names the document {state.get('document')}, which does not exist")
        document = docs[-1]
    try:
        datetime.strptime(DOCUMENT.fullmatch(document.name).group(1), "%d%m%Y")
    except ValueError:
        errors.append(f"{document.name} has no valid DDMMYYYY date")

    text = document.read_text(encoding="utf-8")
    files = list_files(root, has_git)
    asked = questions(text)
    errors += check_text(root, text, files, asked)
    errors += check_diagrams(text, state, files, {q["id"] for q in asked})
    errors += check_state(root, text, state, files, has_git, notes)
    for name, pattern in SECRETS.items():
        for where, content in ((document.name, text), (STATE, json.dumps(state))):
            if re.search(pattern, content):
                errors.append(f"{where} seems to contain a secret ({name})")
    if render and not errors:
        errors += render_diagrams(document, puppeteer_config)
    elif not render:
        notes.append("The diagrams were not rendered. Use --render for that.")
    return report(errors, notes)


def check_text(root, text, files, asked):
    errors = []
    sections = split_sections(text)
    if list(sections) != HEADINGS:
        missing = [h for h in HEADINGS if h not in sections]
        extra = [h for h in sections if h not in HEADINGS]
        errors.append(f"the ## headings differ from the template (missing: {missing}, extra: {extra}, or a different order)")
    errors += [f"section '{title}' is empty" for title, body in sections.items() if not without_code_blocks(body).strip()]

    prose = without_code_blocks(text)
    if re.search(r"\{\{.*?\}\}", re.sub(r"`[^`]*`", "", prose)) or "`{{" in prose:
        errors.append("a {{placeholder}} of the template is left")
    anchors = Counter()
    for heading in re.findall(r"^#+ (.+)$", prose, flags=re.M):
        slug = re.sub(r"[^\w\- ]", "", re.sub(r"\]\([^)]*\)", "", heading).strip().lower()).replace(" ", "-")
        anchors[slug if not anchors[slug] else f"{slug}-{anchors[slug]}"] += 1
    for link in sorted(set(re.findall(r"\]\(<?([^)>\s]+)>?\)", re.sub(r"`[^`]*`", "`", prose)))):
        path, _, anchor = link.partition("#")
        if re.match(r"[a-z][a-z0-9+.-]*:", link, flags=re.I):
            continue
        if not path:
            if anchor not in anchors:
                errors.append(f"no heading for the link #{anchor}")
            continue
        target = (root / "docs" / unquote(path)).resolve()
        if not target.exists():
            errors.append(f"broken link: {link} (links are relative to docs/)")
        elif root.resolve() not in [target, *target.parents]:
            errors.append(f"link outside the repository: {link}")

    structure = sections.get(HEADINGS[2], "")
    for folder in sorted({n.split("/")[0] for n in files if "/" in n}):
        if not re.search(rf"(?<![\w.-]){re.escape(folder)}/", structure):
            errors.append(f"top-level folder {folder}/ is not in section 3")
    ids = Counter(q["id"] for q in asked)
    errors += [f"question {q} exists more than once" for q, count in ids.items() if count > 1]
    for q in asked:
        if q["status"] not in ("Open", "Confirmed") or q["answer"] is None:
            errors.append(f"question {q['id']} needs an **Answer:** line and the **Status:** Open or Confirmed")
    if "(inferred)" in prose and not asked:
        errors.append("there are (inferred) statements but no open questions")
    return errors


def check_diagrams(text, state, files, question_ids):
    errors = []
    recorded = state.get("diagrams") or {}
    drawn = {}
    for name, code in find_diagrams(text):
        if not name:
            errors.append(f"a diagram has no <!-- diagram: name --> line above it: {code.strip().splitlines()[:1]}")
        elif name in drawn:
            errors.append(f"diagram {name} exists more than once")
        else:
            drawn[name] = code
    if len(re.findall(r"^\s*(?:```+|~~~+)\s*mermaid", text, flags=re.M)) != len(find_diagrams(text)):
        errors.append("a ```mermaid block is not closed or is indented")
    for name, code in drawn.items():
        nodes = (recorded.get(name) or {}).get("nodes") or {}
        errors += [f"diagram {name}: {error}" for error in check_diagram(name, code, nodes)]
        for node, sources in nodes.items():
            if not sources:
                errors.append(f"diagram {name}: node '{node}' has an empty evidence list")
            for source in sources:
                if source not in question_ids and not any(matches(f, source) for f in files):
                    errors.append(f"diagram {name}: evidence {source} of '{node}' is not a file or an open question")
    for name in DIAGRAMS:
        if any(d == name or d.startswith(name + "-") for d in drawn):
            continue
        reason = (recorded.get(name) or {}).get("skipped")
        if name in ALWAYS_DRAWN:
            errors.append(f"diagram {name} is required")
        elif not reason:
            errors.append(f"diagram {name} is missing. Draw it, or give the reason as 'skipped' in {STATE}")
    errors += [f"diagram {name} is in {STATE} but not in the document"
               for name, d in recorded.items() if name not in drawn and not d.get("skipped")]
    return errors


def check_state(root, text, state, files, has_git, notes):
    errors = []
    last = state.get("last_run") or {}
    if state.get("progress"):
        errors.append(f"{STATE} still has 'progress'. Remove it when the document is complete")
    if last.get("mode") not in ("initial", "update") or not last.get("date"):
        errors.append(f"{STATE} needs last_run with mode, date, commit and dirty")
    elif last["date"] not in split_sections(text).get("Changelog", ""):
        errors.append(f"the Changelog has no row for {last['date']}")
    head = (git(root, "rev-parse", "--verify", "HEAD") or "").strip()
    if has_git and head and last.get("commit") != head:
        notes.append("last_run.commit is not the current commit. That is right only if commits came after the run.")
    sections = state.get("sections") or {}
    for number in map(str, range(1, 11)):
        if not sections.get(number):
            errors.append(f"{STATE} lists no files for section {number}")
        for pattern in sections.get(number) or []:
            if not pattern.strip("./*"):
                errors.append(f"{STATE}, section {number}: '{pattern}' matches everything. Name the files or folders")
            elif not any(matches(f, pattern) for f in files):
                errors.append(f"{STATE}, section {number}: no file matches {pattern}")
    checklist = Path(__file__).resolve().parent.parent / "references" / "quality-checklist.md"
    for item in re.findall(r"^- \*\*(C\d+)\*\*", checklist.read_text(encoding="utf-8"), flags=re.M):
        proof = str((state.get("checklist") or {}).get(item) or "")
        if len(proof) < 10:
            errors.append(f"checklist item {item} has no proof in {STATE}")
    return errors


def render_diagrams(document, puppeteer_config):
    tool = shutil.which("mmdc")
    if not tool:
        return ["mmdc is not installed, so nothing was rendered. Install it with: npm install -g @mermaid-js/mermaid-cli"]
    with tempfile.TemporaryDirectory() as folder:
        command = [tool, "-i", str(document), "-o", str(Path(folder) / "out.md")]
        command += ["-p", puppeteer_config] if puppeteer_config else []
        result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        drawn = len(list(Path(folder).glob("out-*.svg")))
    if result.returncode:
        output = result.stdout.decode("utf-8", "replace").strip().splitlines()
        return ["mmdc failed:\n    " + "\n    ".join(output[:12])]
    print(f"Rendered {drawn} diagrams.")
    return []


def report(errors, notes):
    for note in notes:
        print(f"Note: {note}")
    for error in errors:
        print(f"ERROR: {error}")
    print(f"{len(errors)} error(s)." if errors else "All checks passed.")
    return 1 if errors else 0


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")  # Windows consoles may use another encoding
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("start").add_argument("mode", nargs="?", choices=["initial", "update"])
    checker = commands.add_parser("check")
    checker.add_argument("--render", action="store_true", help="also draw every diagram with mmdc")
    checker.add_argument("--puppeteer-config", help="settings file for the browser that mmdc uses")
    args = parser.parse_args(argv)
    return start(args.mode) if args.command == "start" else check(args.render, args.puppeteer_config)


if __name__ == "__main__":
    sys.exit(main())
