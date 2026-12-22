import json
import subprocess

import pytest

from launch_anything import github
from launch_anything.cli import main
from launch_anything.repo import Repo


def test_prints_a_summary_and_writes_the_report(project, tmp_path, capsys):
    project.remove("LICENSE")
    code = main(["check", str(project.root), "--offline", "--out", str(tmp_path / "out")])
    output = capsys.readouterr().out
    report = (tmp_path / "out" / "launch-anything.report.md").read_text(encoding="utf-8")
    assert code == 0
    assert "FAIL  licence         there is no LICENSE file" in output
    assert "tidy: 7 of 9 checks passed, 1 failed, 1 skipped" in output
    assert "## To fix\n\n- **licence**: there is no LICENSE file\n  - Fix: Add one" in report


def test_json_output_has_every_check(project, tmp_path, capsys):
    main(["check", str(project.root), "--offline", "--json", "--out", str(tmp_path)])
    data = json.loads(capsys.readouterr().out)
    assert (data["passed"], data["failed"], data["skipped"]) == (8, 0, 1)
    assert len(data["checks"]) == 9


@pytest.mark.parametrize(("is_broken", "expected"), [(False, 0), (True, 1)])
def test_strict_exit_code(project, tmp_path, is_broken, expected):
    if is_broken:
        project.remove("LICENSE")
    argv = ["check", str(project.root), "--offline", "--strict", "--out", str(tmp_path)]
    assert main(argv) == expected


def test_a_missing_folder_exits_2(tmp_path, capsys):
    assert main(["check", str(tmp_path / "nope")]) == 2
    assert "is not a folder" in capsys.readouterr().err


def fake_gh(monkeypatch, returncode=0, stdout=b"", error=None):
    def run(command, **_):
        if error:
            raise error
        return subprocess.CompletedProcess(command, returncode, stdout, b"")

    monkeypatch.setattr(github.subprocess, "run", run)


def test_reads_topics_from_gh(monkeypatch, tmp_path):
    reply = {
        "nameWithOwner": "a/b",
        "repositoryTopics": [{"name": "cli"}],
        "usesCustomOpenGraphImage": True,
    }
    fake_gh(monkeypatch, stdout=json.dumps(reply).encode())
    assert github.fetch(tmp_path) == github.GitHubInfo("", "a/b", ["cli"], True)


@pytest.mark.parametrize(
    ("failure", "problem"),
    [
        ({"error": FileNotFoundError()}, "not installed"),
        ({"error": subprocess.TimeoutExpired("gh", 20)}, "in time"),
        ({"returncode": 1}, "not signed in"),
    ],
)
def test_explains_why_github_was_not_read(monkeypatch, tmp_path, failure, problem):
    fake_gh(monkeypatch, **failure)
    assert problem in github.fetch(tmp_path).problem


@pytest.mark.parametrize(
    ("manifest", "text", "expected"),
    [
        ("package.json", '{"name": "tidy", "bin": {"td": "x.js"}}', ("node", "tidy", ["td"])),
        ("package.json", "{broken", ("", "", [])),
        ("Cargo.toml", '[package]\nname = "tidy"', ("rust", "tidy", [])),
    ],
)
def test_reads_the_package_name(tmp_path, manifest, text, expected):
    (tmp_path / manifest).write_text(text, encoding="utf-8")
    package = Repo.load(tmp_path).package
    assert (package.ecosystem, package.name, package.commands) == expected
