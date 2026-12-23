"""Look for newer versions of the vendor packs, and move the catalog to them."""
import re
import subprocess
import tempfile
from dataclasses import dataclass, field, replace

from .hub import HubError, Item

# Files an agent or a developer could run, so a reviewer should read their changes first.
SCRIPTS = (".sh", ".bash", ".ps1", ".bat", ".cmd", ".py", ".js", ".mjs", ".cjs", ".ts", ".rb")


@dataclass
class Update:
    """A newer version of one pack."""

    old: Item
    new: Item  # skills and agents are filled in after a trial install
    files: list[str] = field(default_factory=list)  # changed files

    @property
    def skill_files(self) -> list[str]:
        """Changed files that belong to a skill or agent, so not the vendor's own tests and docs."""
        folders = {"agents", *self.old.skills, *self.new.skills}
        return [f for f in self.files if folders & set(f.split("/")[:-1])]

    @property
    def scripts(self) -> list[str]:
        return [f for f in self.skill_files if f.endswith(SCRIPTS)]

    @property
    def link(self) -> str:
        return f"{self.old.git.removesuffix('.git')}/compare/{self.old.ref}...{self.new.ref}"

    def names(self) -> list[str]:
        """Skills and agents that come or go, like '+ skill plan'."""
        lines = []
        for kind in ("skill", "agent"):
            before, after = set(getattr(self.old, f"{kind}s")), set(getattr(self.new, f"{kind}s"))
            lines += [f"+ {kind} {name}" for name in sorted(after - before)] + [f"- {kind} {name}" for name in sorted(before - after)]
        return lines


def _git(*args: str) -> str:
    result = subprocess.run(["git", *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode:
        raise HubError(result.stderr.strip() or f"git {args[0]} failed")
    return result.stdout


def _number(tag: str, prefix: str) -> tuple[int, ...] | None:
    """(1, 2, 0) for v1.2.0. None for other tags and for previews such as v2.0.0-beta.1."""
    match = re.fullmatch(re.escape(prefix) + r"(\d+(?:\.\d+)+)", tag)
    return tuple(int(n) for n in match[1].split(".")) if match else None


def find_update(pack: Item) -> Update | None:
    """The newest version of this pack, or None when the catalog already has it."""
    refs = {}
    for line in _git("ls-remote", pack.git, "HEAD", "refs/tags/*").splitlines():
        commit, _, name = line.partition("\t")
        refs[name.removeprefix("refs/tags/")] = commit
    # An annotated tag is listed twice. The line ending in ^{} has the commit.
    refs |= {name.removesuffix("^{}"): commit for name, commit in refs.items() if name.endswith("^{}")}

    if pack.tag_prefix is None:
        version, ref = "", refs["HEAD"]
        if ref == pack.ref:
            return None
    else:
        tags = {number: tag for tag in refs if tag not in pack.skip_tags and (number := _number(tag, pack.tag_prefix))}
        current = _number(pack.version, "v")
        if refs.get(tags.get(current, ""), pack.ref) != pack.ref:
            raise HubError(f"the tag {tags[current]} now points to another commit. Find out why before you update it")
        newest = max(tags, default=current)
        if newest <= current:
            return None
        version, ref = f"v{'.'.join(map(str, newest))}", refs[tags[newest]]

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        _git("init", "--quiet", tmp)
        _git("-C", tmp, "fetch", "--quiet", "--depth", "1", pack.git, pack.ref, ref)
        changed = _git("-C", tmp, "diff", "--name-only", "-z", pack.ref, ref, "--", pack.path or ".")
        version = version or _git("-C", tmp, "show", "-s", "--format=%cs", ref).strip()
    return Update(pack, replace(pack, version=version, ref=ref), [f for f in changed.split("\0") if f])


def edit_catalog(text: str, updates: list[Update]) -> str:
    """Change only the version and ref of the updated packs, so comments and layout stay."""
    for update in updates:
        start = re.search(rf"^  - id: {re.escape(update.old.id)}\s*$", text, re.M).start()
        end = text.find("\n  - id: ", start + 1)
        end = len(text) if end < 0 else end
        block = text[start:end]
        block = block.replace(f"\n    version: {update.old.version}", f"\n    version: {update.new.version}", 1)
        block = block.replace(update.old.ref, update.new.ref, 1)
        text = text[:start] + block + text[end:]
    return text


def report(updates: list[Update], problems: list[str], clashes: list[str]) -> str:
    """What a reviewer needs to know, in Markdown."""
    lines = []
    if updates:
        lines += ["Skills are instructions that an agent follows, so read the changes before you merge.", "",
                  "| Pack | From | To | All files changed | In skills and agents | Scripts among them |", "| --- | --- | --- | --- | --- | --- |"]
        lines += [f"| {u.old.name} | {u.old.version} | {u.new.version} | [{len(u.files)}]({u.link}) | {len(u.skill_files)} | {len(u.scripts)} |"
                  for u in updates]
        for u in updates:
            details = [f"- `{line}`" for line in u.names()] + [f"- script changed: `{f}`" for f in u.scripts[:20]]
            if u.new.server:
                details.append(f"- this pack is a program (`{u.new.server['command']}`), so read its release notes too")
            if len(u.scripts) > 20:
                details.append(f"- and {len(u.scripts) - 20} more scripts")
            if details:
                lines += ["", f"**{u.old.name}**", "", *details]
    for title, found in (("Same name in two packs. `deploy` will ask which one to keep", clashes), ("Not updated, needs a look", problems)):
        if found:
            lines += ["", f"**{title}:**", "", *(f"- {line}" for line in found)]
    return "\n".join(lines).strip() + "\n"
