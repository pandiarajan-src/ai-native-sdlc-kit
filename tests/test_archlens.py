"""The helper script of the archlens skill."""
import importlib.util
import json
import re
import subprocess
from datetime import date

import pytest

from aisdlc.hub import HUB

SKILL = HUB / "my/skills/archlens"
spec = importlib.util.spec_from_file_location("archlens", SKILL / "scripts/archlens.py")
archlens = importlib.util.module_from_spec(spec)
spec.loader.exec_module(archlens)

FLOWCHART = """```mermaid
flowchart TB
    subgraph shop["Shop (all of it)"]
        api["Order API<br/>[Container]"]:::container
        db[("Orders DB")]
    end
    api -->|"SQL"| db
    classDef container fill:#1168bd
```"""
QUESTION = "### Q1: Is it used?\n\n- **Why it matters:** x\n- **Answer:**\n- **Status:** Open"


def git(repo, *args):
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com", *args], check=True, capture_output=True)


def write(repo, text, state):
    (repo / "docs" / state["document"]).write_text(text, encoding="utf-8")
    (repo / archlens.STATE).write_text(json.dumps(state), encoding="utf-8")


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """A small committed repository with a complete document from one earlier run."""
    root = tmp_path / "my shop"
    (root / "src").mkdir(parents=True)
    (root / "docs").mkdir()
    (root / "src/app.py").write_text("print('hi')\n")
    (root / "README.md").write_text("# Shop\n")
    git(tmp_path, "init", "-q", str(root))
    git(root, "add", "-A")
    git(root, "commit", "-qm", "start")
    monkeypatch.chdir(root / "src")
    return root


@pytest.fixture
def documented(repo, capsys):
    archlens.main(["start"])
    first = json.loads(capsys.readouterr().out)
    bodies = {title: "Text about [app](../src/app.py)." for title in archlens.HEADINGS}
    bodies["3. Repository Structure"] = "`src/` is the code."
    bodies["4. Architecture"] = "\n\n".join(f"Shown here.\n\n<!-- diagram: {name} -->\n{FLOWCHART}" for name in ("c4-context", "c4-container"))
    bodies["11. Open Questions"] = QUESTION
    bodies["Changelog"] = f"| {date.today():%Y-%m-%d} | first |"
    text = "# Shop\n\n" + "\n\n".join(f"## {title}\n\n{body}" for title, body in bodies.items()) + "\n"
    nodes = {"nodes": {"api": ["src/app.py"], "db": ["Q1"]}}
    state = {
        "version": 1, "document": first["document"].removeprefix("docs/"), "last_run": first["last_run"],
        "sections": {str(n): ["src/"] if n > 1 else ["README.md"] for n in range(1, 11)},
        "diagrams": {name: nodes if name in archlens.ALWAYS_DRAWN else {"skipped": "too small"} for name in archlens.DIAGRAMS},
        "checklist": {f"C{n}": "compared with the code" for n in range(1, 16)},
    }
    write(repo, text, state)
    return repo, text, state


def start(capsys, *args):
    capsys.readouterr()
    assert archlens.main(["start", *args]) == 0
    return json.loads(capsys.readouterr().out)


def test_template_and_script_agree():
    template = (SKILL / "references/document-template.md").read_text(encoding="utf-8")
    assert list(archlens.split_sections(template)) == archlens.HEADINGS
    guide = (SKILL / "references/diagram-guide.md").read_text(encoding="utf-8")
    assert re.findall(r"^\| `([\w-]+)` \|", guide, flags=re.M) == archlens.DIAGRAMS
    example = re.search(r"^```mermaid\n(.*?)^```", guide, flags=re.M | re.S)[1]
    assert archlens.check_diagram("x", example, dict.fromkeys(["customer", "web", "api", "db", "stripe"])) == []


def test_first_run_is_initial_even_when_an_update_was_asked(repo, capsys):
    result = start(capsys, "update")
    assert result["mode"] == "initial" and result["warnings"]
    assert result["document"] == f"docs/architecture{date.today():%d%m%Y}.md"
    assert result["inventory"]["top_level"] == {"README.md": 1, "src/": 1}


def test_update_lists_what_changed(documented, capsys):
    repo, text, state = documented
    result = start(capsys)
    assert result["mode"] == "update" and result["changed"] == {} and result["answered_questions"] == []

    (repo / "src/app.py").write_text("print('new')\n")
    (repo / "infra").mkdir()
    (repo / "infra/main tf.txt").write_text("x")
    write(repo, text.replace("- **Answer:**", "- **Answer:** Yes, by\n  the mobile app."), state)
    result = start(capsys)
    assert result["changed"] == {"infra/main tf.txt": "A", "src/app.py": "M"}
    assert "1. Project Overview" not in result["affected_sections"] and "6. Data Flow" in result["affected_sections"]
    assert result["affected_diagrams"] == ["c4-context", "c4-container"]
    assert result["unmapped"] == ["infra/main tf.txt"]
    assert result["answered_questions"][0]["answer"].startswith("Yes, by")
    assert start(capsys, "initial")["mode"] == "initial"


def test_uncommitted_files_of_the_last_run_are_compared_by_content(documented, capsys):
    repo, text, state = documented
    (repo / "src/app.py").write_text("print('draft')\n")
    state["last_run"] = start(capsys)["last_run"]
    write(repo, text, state)
    assert start(capsys)["changed"] == {}
    git(repo, "commit", "-qam", "draft")
    assert start(capsys)["changed"] == {}
    git(repo, "checkout", "-q", "HEAD~1", "--", "src/app.py")
    assert start(capsys)["changed"] == {"src/app.py": "M"}


def test_unknown_commit_falls_back_to_initial(documented, capsys):
    repo, text, state = documented
    state["last_run"]["commit"] = "1" * 40
    write(repo, text, state)
    assert "not in this clone" in start(capsys)["reason"]


def test_complete_document_passes(documented, capsys):
    assert archlens.main(["check"]) == 0, capsys.readouterr().out


@pytest.mark.parametrize("old, new, message", [
    ("## 6. Data Flow", "## 6. Data", "headings differ"),
    ("`src/` is the code.", "Nothing here.", "top-level folder src/"),
    ("(../src/app.py)", "(../src/gone.py)", "broken link"),
    ("# Shop", "# {{project name}}", "placeholder"),
    ('"Order API<br/>[Container]"', "Order API", "double quotes"),
    ('api -->|"SQL"| db', 'api -->|"SQL"| cache', "'cache' is used but not declared"),
    ("    end\n", "", "'subgraph' and 'end'"),
    ("db[(\"Orders DB\")]", "db[(\"Orders DB\")]\n        queue[\"Queue\"]", "'queue' has no evidence"),
    ("- **Status:** Open", "", "question Q1 needs"),
    ("# Shop", "# Shop\n\npostgres://admin:hunter2@db/x", "password in a URL"),
])
def test_mistakes_in_the_document_are_found(documented, capsys, old, new, message):
    repo, text, state = documented
    assert old in text
    write(repo, text.replace(old, new), state)
    assert archlens.main(["check"]) == 1
    assert message in capsys.readouterr().out


@pytest.mark.parametrize("change, message", [
    ({"progress": {"done": ["src"]}}, "still has 'progress'"),
    ({"checklist": {"C1": "yes"}}, "checklist item C1 "),
    ({"sections": {"1": ["*"]}}, "matches everything"),
    ({"diagrams": {"c4-context": {"nodes": {"api": ["src/gone.py"], "db": ["Q9"]}}}}, "evidence src/gone.py"),
    ({"diagrams": {}}, "diagram data-model is missing"),
])
def test_mistakes_in_the_json_file_are_found(documented, capsys, change, message):
    repo, text, state = documented
    write(repo, text, {**state, **change})
    assert archlens.main(["check"]) == 1
    assert message in capsys.readouterr().out


def test_only_one_document_may_stay(documented, capsys):
    repo, text, _ = documented
    (repo / "docs/architecture01012020.md").write_text(text, encoding="utf-8")
    (repo / "docs/architecture.md").write_text("The team's own file.")
    assert archlens.main(["check"]) == 1
    assert "found 2" in capsys.readouterr().out


def test_sequence_and_other_diagrams():
    check = archlens.check_diagram
    good = "sequenceDiagram\n  actor a as A\n  participant b as B\n  opt x\n  a->>+b: hi\n  end\n  b-->>-a: ok"
    assert check("x", good, {"a": [], "b": []}) == []
    assert "'c' is used but not declared" in check("x", good + "\n  a->>c: hi", {"a": [], "b": []})
    assert check("x", "erDiagram\n  ORDER ||--o{ LINE : has\n  ORDER {\n    int id\n  }\n  LINE {\n    int id\n  }", {"ORDER": [], "LINE": []}) == []
    assert check("x", "classDiagram\n  class Order {\n    +pay()\n  }\n  class Line", {"Order": [], "Line": []}) == []
    assert "not C4Context" in check("x", "C4Context\n  title x", {})[0]
