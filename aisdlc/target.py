"""The repository being deployed to: its apm.yml, its lock file and the APM runs."""
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

from ruamel.yaml import YAML

from . import offline
from .hub import HubError, Item

# harness name -> (APM target, folder skills go to, other skill folders it reads, agents folder, agent suffix)
HARNESSES = {
    "claude": ("claude", ".claude/skills", (), ".claude/agents", ".md"),
    "github-copilot": ("copilot", ".github/skills", (".agents/skills", ".claude/skills"), ".github/agents", ".agent.md"),
}

ANSWERS = "answers"  # the key in choices.json next to the harness names

yaml = YAML()
yaml.preserve_quotes = True
yaml.width = 4096
yaml.indent(mapping=2, sequence=4, offset=2)


def is_git_repo(path: Path) -> bool:
    result = subprocess.run(["git", "-C", str(path), "rev-parse", "--is-inside-work-tree"], capture_output=True, text=True)
    return result.stdout.strip() == "true"


def run_apm(path: Path, *args: str, verbose: bool = False) -> None:
    apm = Path(sys.executable).parent / ("apm.exe" if sys.platform == "win32" else "apm")
    command = str(apm) if apm.exists() else shutil.which("apm")
    if not command:
        raise HubError("Microsoft APM is not installed. Run the hub through aisdlc.py, which installs it.")
    if offline.active():
        offline.check_git()
    # Outside CI, APM also writes private copies for any other harness it notices on this machine.
    env = {**os.environ, "CI": "true"}
    if verbose:
        result = subprocess.run([command, *args], cwd=path, env=env)
        output = ""
    else:
        result = subprocess.run([command, *args], cwd=path, env=env, text=True, encoding="utf-8", errors="replace",
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        output = "\n".join(result.stdout.strip().splitlines()[-15:])
    if result.returncode:
        raise HubError(f"APM could not finish the install. Nothing was changed.\n{output}".rstrip())


def delete_folder(path: Path) -> None:
    """Delete a folder, also when Git marked files read-only (Windows refuses those at first)."""
    def make_writable(function, name, _):
        os.chmod(name, stat.S_IWRITE)
        function(name)
    if path.exists():
        shutil.rmtree(path, onerror=make_writable)


def _entry_owner(entry) -> str:
    """The same name as Item.owner, for an entry in apm.yml."""
    if isinstance(entry, str):
        text = entry.split("#")[0]
        path = ""
    else:
        text = str(entry.get("git") or "")
        path = str(entry.get("path") or "")
    repo = re.sub(r"^(https://)?github\.com/|\.git$", "", text)
    return "/".join(filter(None, [repo, path])).rstrip("/").lower()


def _server_name(entry) -> str:
    """The name of a server that apm.yml describes in full. Servers from a public list are never the hub's."""
    return str(entry.get("name")) if isinstance(entry, dict) and entry.get("registry") is False else ""


class Target:
    def __init__(self, path: Path):
        self.path = path
        self.manifest = path / "apm.yml"
        self.choices_file = path / ".aisdlc/choices.json"
        self.answers = self.load_choices().get(ANSWERS, {})  # per server: the answers to its questions
        self.data = (yaml.load(self.manifest.read_text(encoding="utf-8")) if self.manifest.exists() else None) or {}

    @property
    def entries(self) -> list:
        return (self.data.get("dependencies") or {}).get("apm") or []

    @property
    def servers(self) -> list:
        return (self.data.get("dependencies") or {}).get("mcp") or []

    @property
    def targets(self) -> list[str]:
        """Every APM target in apm.yml, which may use the older single 'target' key."""
        value = self.data.get("targets") or self.data.get("target") or []
        return [value] if isinstance(value, str) else list(value)

    def _entry_targets(self, entry) -> list[str]:
        """An entry without its own targets goes to all of them."""
        own = entry.get("targets") if isinstance(entry, dict) else None
        return list(own or self.targets)

    def installed(self, items: list[Item], harness: str) -> set[str]:
        owners = {_entry_owner(entry) for entry in self.entries if HARNESSES[harness][0] in self._entry_targets(entry)}
        servers = {_server_name(entry) for entry in self.servers if HARNESSES[harness][0] in self._entry_targets(entry)}
        return {item.id for item in items if (item.server_name in servers if item.server else item.owner in owners)}

    def foreign_servers(self, items: list[Item]) -> list[str]:
        """Tools that .mcp.json already starts in another way, set up by somebody else. APM refuses to replace those."""
        file, tools = self.path / ".mcp.json", [item for item in items if item.server]
        if not tools or not file.exists():
            return []
        try:
            servers = json.loads(file.read_text(encoding="utf-8")).get("mcpServers") or {}
        except (ValueError, AttributeError):
            raise HubError(f"{file} is not valid. Fix it first, because the hub has to add to it.") from None
        ours = {name for harness in HARNESSES for name in self.installed(tools, harness)}
        return [item.server_name for item in tools if item.server_name in servers and item.id not in ours
                and any(servers[item.server_name].get(key) != value for key, value in item.server.items())]

    def _from_lock(self, items: list[Item]) -> set[str]:
        """Files the hub installed, as recorded in apm.lock.yaml."""
        lock = self.path / "apm.lock.yaml"
        data = YAML(typ="safe").load(lock.read_text(encoding="utf-8")) if lock.exists() else None
        hub_owners = {item.owner for item in items}
        return {d["value"] for d in (data or {}).get("deployments") or []
                if str(d.get("active_owner", "")).lower() in hub_owners}

    def existing_names(self, harness: str, items: list[Item], ignore: list[Path] = ()) -> dict[str, set[str]]:
        """Skills and agents already in the repo that did not come from the hub."""
        _, skills_dir, also_read, agents_dir, suffix = HARNESSES[harness]
        from_hub = self._from_lock(items)
        found = [("skill", f.parent.name, f) for folder in (skills_dir, *also_read) for f in (self.path / folder).glob("*/SKILL.md")]
        found += [("agent", f.name.removesuffix(suffix), f) for f in (self.path / agents_dir).glob(f"*{suffix}")]
        paths = {f.relative_to(self.path).as_posix(): (kind, name) for kind, name, f in found
                 if f not in ignore and f.parent not in ignore}
        # Files git ignores are one developer's private copies, not part of the repo.
        private = self._git_ignored(paths)
        names = {"skill": set(), "agent": set()}
        for path, (kind, name) in paths.items():
            if path not in from_hub and path not in private:
                names[kind].add(name)
        return names

    def leftovers(self, items: list[Item]) -> list[Path]:
        """Skills and agents named like hub ones that neither apm.lock.yaml nor Git knows about.

        They stay behind when Git ignores the harness folder, because cleaning with Git skips ignored files."""
        if not is_git_repo(self.path):
            return []
        skills = {s for item in items for s in item.skills}
        agents = {a for item in items for a in item.agents}
        found = {}
        for _, skills_dir, also_read, agents_dir, suffix in HARNESSES.values():
            for folder in (skills_dir, *also_read):
                found |= {f.relative_to(self.path).as_posix(): f.parent
                          for f in (self.path / folder).glob("*/SKILL.md") if f.parent.name in skills}
            found |= {f.relative_to(self.path).as_posix(): f
                      for f in (self.path / agents_dir).glob(f"*{suffix}") if f.name.removesuffix(suffix) in agents}
        listed = subprocess.run(["git", "-C", str(self.path), "ls-files", "-z"], capture_output=True, text=True, encoding="utf-8")
        known = self._from_lock(items) | set(listed.stdout.split("\0"))
        # The lock file may name a skill by its folder or by its files.
        return sorted(p for file, p in found.items()
                      if not {file, p.relative_to(self.path).as_posix()} & known)

    def ignored_by_git(self, harness: str, servers: bool = False) -> list[str]:
        """Which of the folders and files this harness uses are hidden from the team by a .gitignore rule."""
        _, skills_dir, _, agents_dir, suffix = HARNESSES[harness]
        probes = {f"{skills_dir}/any/SKILL.md": skills_dir, f"{agents_dir}/any{suffix}": agents_dir,
                  **({".mcp.json": ".mcp.json"} if servers else {})}
        return [probes[p] for p in probes if p in self._git_ignored(probes)]

    def _git_ignored(self, paths) -> set[str]:
        result = subprocess.run(["git", "-C", str(self.path), "check-ignore", "-z", "--stdin"], input="\0".join(paths),
                                capture_output=True, text=True, encoding="utf-8")
        return set(result.stdout.split("\0"))

    def load_choices(self) -> dict[str, dict[str, str]]:
        """Earlier answers about name clashes, per harness."""
        return json.loads(self.choices_file.read_text(encoding="utf-8")) if self.choices_file.exists() else {}

    def deploy(self, harness: str, items: list[Item], chosen: list[Item], left_out: dict[str, set[str]],
               choices: dict[str, str], verbose: bool = False, delete: list[Path] = ()) -> None:
        """Write apm.yml and the copies of own items, then let APM do the install. Undo everything if it fails."""
        with tempfile.TemporaryDirectory() as tmp:
            backup = Path(tmp)
            had_manifest, had_folder = self.manifest.exists(), (self.path / ".aisdlc").exists()
            if had_manifest:
                shutil.copy2(self.manifest, backup / "apm.yml")
            if had_folder:
                shutil.copytree(self.path / ".aisdlc", backup / ".aisdlc")
            moved = []
            try:
                for number, path in enumerate(delete):
                    shutil.move(path, backup / f"leftover-{number}")
                    moved.append((backup / f"leftover-{number}", path))
                self._write_manifest(harness, items, chosen, left_out)
                self._write_own_items(items)
                self._write_choices(harness, choices)
                # Without this flag APM puts Copilot skills in .agents/skills instead of .github/skills.
                run_apm(self.path, "install", "--no-frozen", "--legacy-skill-paths", verbose=verbose)
            except BaseException:
                for saved, path in moved:
                    if not path.exists():
                        path.parent.mkdir(parents=True, exist_ok=True)
                        shutil.move(saved, path)
                shutil.rmtree(self.path / ".aisdlc", ignore_errors=True)
                if had_folder:
                    shutil.copytree(backup / ".aisdlc", self.path / ".aisdlc")
                self.manifest.unlink(missing_ok=True)
                if had_manifest:
                    shutil.copy2(backup / "apm.yml", self.manifest)
                raise
        for folder in {parent for path in delete for parent in (path.parent, path.parent.parent)}:
            if folder.is_dir() and all(p.is_dir() and not p.is_symlink() for p in folder.rglob("*")):
                delete_folder(folder)
        self._delete_download_cache(items)

    def _delete_download_cache(self, items: list[Item]) -> None:
        """apm_modules/ is only APM's download cache. Keep it if the repo also uses APM for its own packages."""
        hub_owners = {item.owner for item in items}
        if all(_entry_owner(entry) in hub_owners for entry in self.entries):
            try:
                delete_folder(self.path / "apm_modules")
            except OSError as error:
                print(f"Could not delete the download cache ({error}). You can delete apm_modules/ yourself.")

    def _write_own_items(self, items: list[Item]) -> None:
        picked = {item.id for harness in HARNESSES for item in items if item.id in self.installed([item], harness)}
        for item in (i for i in items if i.mine and not i.server):
            copy = self.path / ".aisdlc" / item.id
            shutil.rmtree(copy, ignore_errors=True)
            if item.id not in picked:
                continue
            ignore = shutil.ignore_patterns(".DS_Store", "__pycache__")
            if item.skills:
                shutil.copytree(item.source, copy, ignore=ignore)
                continue
            # APM installs an agent or a hook only from a package folder, so wrap it in one.
            if item.hook:
                shutil.copytree(item.source, copy / ".apm/hooks", ignore=ignore)
            else:
                (copy / ".apm/agents").mkdir(parents=True)
                shutil.copy2(item.source, copy / f".apm/agents/{item.name}.agent.md")
            (copy / "apm.yml").write_text(f"name: {item.name}\nversion: 1.0.0\n", encoding="utf-8", newline="\n")

    def _write_choices(self, harness: str, choices: dict[str, str]) -> None:
        used = {_server_name(entry) for entry in self.servers}
        everything = {**self.load_choices(), harness: choices, ANSWERS: {k: v for k, v in self.answers.items() if k in used}}
        everything = {name: value for name, value in everything.items() if name in (*HARNESSES, ANSWERS) and value}
        if everything:
            self.choices_file.parent.mkdir(exist_ok=True)
            self.choices_file.write_text(json.dumps(everything, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
        else:
            self.choices_file.unlink(missing_ok=True)

    def _write_manifest(self, harness: str, items: list[Item], chosen: list[Item], left_out: dict[str, set[str]]) -> None:
        data = self.data
        data.setdefault("name", re.sub(r"[^a-z0-9-]+", "-", self.path.name.lower()).strip("-") or "project")
        data.setdefault("version", "1.0.0")
        this = HARNESSES[harness][0]
        others = {id(entry): [t for t in self._entry_targets(entry) if t != this] for entry in self.entries}
        targets = self.targets
        data.pop("target", None)
        data["targets"] = targets if this in targets else [*targets, this]
        # An empty block turns on APM's approval gate, so packs cannot install hooks or servers unasked.
        if not isinstance(data.get("executables"), dict):
            data["executables"] = {}

        by_owner = {item.owner: item for item in items}
        entries = []
        for entry in self.entries:
            item = by_owner.get(_entry_owner(entry))
            if not item:
                entries.append(entry)
            elif others[id(entry)]:
                # Another harness uses this one too. Leave its choice alone, at the version in the catalog.
                entries.append({**entry, **({} if item.mine else {"ref": item.ref}), "targets": others[id(entry)]})
        for item in (i for i in chosen if not i.server):
            if item.mine:
                entries.append({"path": f"./.aisdlc/{item.id}", "targets": [this]})
                continue
            dropped = left_out.get(item.id, set())
            entry = {"git": item.git, "ref": item.ref}
            if item.path:
                entry["path"] = item.path
            # Naming skills makes APM write plain files instead of a plugin.
            entry["skills"] = [s for s in item.skills if s not in dropped] if dropped else ["*"]
            entry["targets"] = [this]
            entries.append(entry)
        if not isinstance(data.get("dependencies"), dict):
            data["dependencies"] = {}
        data["dependencies"]["apm"] = entries
        self._approve_own_hooks(items)
        servers = self._server_entries(this, items, chosen)
        if servers != self.servers:
            data["dependencies"]["mcp"] = servers
            if not servers:
                del data["dependencies"]["mcp"]
        with self.manifest.open("w", encoding="utf-8", newline="\n") as file:
            yaml.dump(data, file)

    def _server_entries(self, this: str, items: list[Item], chosen: list[Item]) -> list:
        """The servers for apm.yml: those of the repository as they are, and one entry per tool of the hub."""
        tools = {item.server_name: item for item in items if item.server}
        others = {_server_name(entry): [t for t in self._entry_targets(entry) if t != this] for entry in self.servers}
        entries = [entry for entry in self.servers if _server_name(entry) not in tools]
        picked = {item.id for item in chosen}
        for name, item in tools.items():
            targets = others.get(name, []) + ([this] if item.id in picked else [])
            if targets:
                transport = "http" if "url" in item.server else "stdio"
                entries.append({"name": name, "registry": False, "transport": transport, **item.server, "targets": targets})
        return entries

    def _approve_own_hooks(self, items: list[Item]) -> None:
        """Let APM install the hooks picked from the hub, and withdraw that for the others."""
        block = self.data["executables"]
        allowed = dict(block.get("allow") or {})
        for item in (i for i in items if i.hook):
            package = f"./.aisdlc/{item.id}"
            allowed.pop(package, None)
            if any(self.installed([item], harness) for harness in HARNESSES):
                allowed[package] = {"hooks": True}
        if allowed:
            block["allow"] = allowed
        else:
            block.pop("allow", None)
