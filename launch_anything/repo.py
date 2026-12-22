"""Everything the checks need to know about a repo on disk."""

import json
import os
import subprocess
import sys
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path

from launch_anything.readme import Readme, parse

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

GIT_TIMEOUT_SECONDS = 30
SKIPPED_FOLDERS = {".git", ".venv", "venv", "node_modules", "__pycache__", "dist", "build"}


@dataclass
class Repo:
    root: Path
    files: list[str] = field(default_factory=list)
    is_git: bool = False

    @classmethod
    def load(cls, root: Path) -> "Repo":
        root = root.resolve()
        listed = _git_files(root)
        return cls(root, _walk(root) if listed is None else listed, listed is not None)

    @cached_property
    def paths(self) -> set[str]:
        """Every file and folder, with the exact letter case GitHub will use."""
        found = set(self.files)
        for name in self.files:
            found.update(parent.as_posix() for parent in Path(name).parents)
        return found

    @cached_property
    def readme(self) -> Readme | None:
        names = [f for f in self.files if f.lower() in ("readme.md", "readme.markdown")]
        if not names:
            return None
        return parse(names[0], self.read(names[0]))

    @cached_property
    def package(self) -> "Package":
        return _read_package(self)

    @cached_property
    def npm_scripts(self) -> set[str]:
        """Script names from every package.json, since a README may `cd` into a subfolder."""
        found: set[str] = set()
        for name in self.files:
            if Path(name).name != "package.json":
                continue
            try:
                found.update(json.loads(self.read(name)).get("scripts", {}))
            except (json.JSONDecodeError, AttributeError, TypeError):
                continue  # a broken manifest names no scripts
        return found

    def read(self, name: str) -> str:
        return (self.root / name).read_text(encoding="utf-8", errors="replace")


@dataclass
class Package:
    """Names from the manifest: what is installed, and what a user types."""

    ecosystem: str = ""
    name: str = ""
    commands: list[str] = field(default_factory=list)


def _git_files(root: Path) -> list[str] | None:
    """List files that are, or would be, committed. None when this is not a git repo."""
    command = ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"]
    try:
        done = subprocess.run(command, cwd=root, capture_output=True, timeout=GIT_TIMEOUT_SECONDS)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if done.returncode != 0:
        return None
    names = {n for n in done.stdout.decode("utf-8", "replace").split("\0") if n}
    return sorted(n for n in names if (root / n).is_file())


def _walk(root: Path) -> list[str]:
    found = []
    for folder, subfolders, names in os.walk(root):
        subfolders[:] = [s for s in subfolders if s not in SKIPPED_FOLDERS]
        found += [(Path(folder) / name).relative_to(root).as_posix() for name in names]
    return sorted(found)


def _read_package(repo: Repo) -> Package:
    """Read the first manifest that names a package. A broken manifest counts as none."""
    readers = [
        ("pyproject.toml", _from_pyproject),
        ("package.json", _from_package_json),
        ("Cargo.toml", _from_cargo),
    ]
    for manifest, reader in readers:
        if manifest not in repo.files:
            continue
        try:
            package = reader(repo.read(manifest))
        except (tomllib.TOMLDecodeError, json.JSONDecodeError, AttributeError):
            continue
        if package.name:
            return package
    return Package()


def _from_pyproject(text: str) -> Package:
    data = tomllib.loads(text)
    project = data.get("project") or data.get("tool", {}).get("poetry", {})
    return Package("python", project.get("name", ""), list(project.get("scripts", {})))


def _from_package_json(text: str) -> Package:
    data = json.loads(text)
    binaries = data.get("bin", {})
    return Package("node", data.get("name", ""), list(binaries) if type(binaries) is dict else [])


def _from_cargo(text: str) -> Package:
    data = tomllib.loads(text)
    binaries = [item["name"] for item in data.get("bin", []) if "name" in item]
    return Package("rust", data.get("package", {}).get("name", ""), binaries)
