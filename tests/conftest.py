import struct
import subprocess

import pytest

from launch_anything.checks import run_all
from launch_anything.github import GitHubInfo
from launch_anything.repo import Repo

README = """# Tidy

[![ci](https://img.shields.io/x.svg)](https://example.org)

Sort a messy folder into dated subfolders.

![Before and after](docs/demo.gif)

## Install

    pipx install tidy-folders

## Use

```bash
tidy ~/Downloads
```

See [the guide](docs/guide.md#start) and [open issues](../../issues).
"""
READY_ON_GITHUB = GitHubInfo("", "someone/tidy", ["cli"], True)


def png(width: int, height: int) -> bytes:
    return b"\x89PNG\r\n\x1a\n" + struct.pack(">I4sII", 13, b"IHDR", width, height)


class Project:
    """A repo folder that starts complete, so each test breaks exactly one thing."""

    def __init__(self, root):
        self.root = root
        self.write("README.md", README)
        self.write("LICENSE", "MIT License\n\nCopyright (c) 2026 Someone\n")
        self.write("pyproject.toml", '[project]\nname = "tidy-folders"\nscripts = {tidy = "t:m"}\n')
        self.write("docs/guide.md", "# Guide\n")
        self.write("docs/demo.gif", b"GIF89a")
        self.write("docs/social-preview.png", png(1280, 640))

    def write(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))

    def replace(self, old, new):
        assert old in README
        self.write("README.md", README.replace(old, new))

    def remove(self, name):
        (self.root / name).unlink()

    def git_init(self):
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)

    def results(self, github=READY_ON_GITHUB):
        return {r.check: r for r in run_all(Repo.load(self.root), github)}

    def outcome(self, check, github=READY_ON_GITHUB):
        result = self.results(github)[check]
        return result.status, result.message


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "tidy"
    root.mkdir()
    return Project(root)
