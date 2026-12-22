"""Command line entry point."""

import argparse
import json
import sys
from pathlib import Path

from launch_anything import __version__, github, report
from launch_anything.checks import run_all
from launch_anything.model import FAIL
from launch_anything.repo import Repo

REPORT_NAME = "launch-anything.report.md"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="launch-anything", description="Get a repo launch-ready.")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check", help="list what is missing before you launch")
    check.add_argument("path", nargs="?", default=".", type=Path, help="the repo folder")
    check.add_argument("--out", type=Path, default=Path(), help="folder for the report")
    check.add_argument("--json", action="store_true", help="print JSON instead of text")
    check.add_argument("--strict", action="store_true", help="exit 1 if any check fails")
    check.add_argument("--offline", action="store_true", help="do not ask GitHub for topics")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):  # a README quote may not fit the console encoding
        sys.stdout.reconfigure(errors="replace")
    if not args.path.is_dir():
        print(f"error: {args.path} is not a folder", file=sys.stderr)
        return 2
    repo = Repo.load(args.path)
    info = github.GitHubInfo("skipped with --offline") if args.offline else github.fetch(repo.root)
    results = run_all(repo, info)
    name = repo.root.name
    args.out.mkdir(parents=True, exist_ok=True)
    report_path = args.out / REPORT_NAME
    report_path.write_text(report.markdown(name, results), encoding="utf-8")
    if args.json:
        print(json.dumps({**report.as_dict(name, results), "report": str(report_path)}, indent=2))
    else:
        print(f"{report.terminal(name, results)}\nreport: {report_path}")
    has_failure = any(result.status == FAIL for result in results)
    return 1 if args.strict and has_failure else 0
