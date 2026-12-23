"""Command line entry point."""

import argparse
import json
import sys
from pathlib import Path

from launch_anything import __version__, github, report
from launch_anything.checks import run_all
from launch_anything.model import FAIL, UsageError
from launch_anything.repo import Repo

REPORT_NAME = "launch-anything.report.md"
MIN_COLUMNS, MAX_COLUMNS = 40, 160


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="launch-anything", description="Get a repo launch-ready.")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)
    _add_check(commands)
    _add_preview(commands)
    _add_gif(commands)
    return parser


def _add_check(commands) -> None:
    check = commands.add_parser("check", help="list what is missing before you launch")
    check.set_defaults(run=run_check)
    check.add_argument("path", nargs="?", default=".", type=Path, help="the repo folder")
    check.add_argument("--out", type=Path, default=Path(), help="folder for the report")
    check.add_argument("--json", action="store_true", help="print JSON instead of text")
    check.add_argument("--strict", action="store_true", help="exit 1 if any check fails")
    check.add_argument("--offline", action="store_true", help="do not ask GitHub for topics")


def _add_preview(commands) -> None:
    preview = commands.add_parser("preview", help="draw the 1280x640 social preview image")
    preview.set_defaults(run=run_preview)
    preview.add_argument("path", nargs="?", default=".", type=Path, help="the repo folder")
    preview.add_argument("--out", type=Path, help="default: <repo>/docs/social-preview.png")
    preview.add_argument("--title", default="", help="default: the README title")
    preview.add_argument("--tagline", default="", help="default: the README's first sentence")
    preview.add_argument("--screenshot", type=Path, help="an image to place on the right")
    preview.add_argument("--force", action="store_true", help="replace an existing file")


def _add_gif(commands) -> None:
    gif = commands.add_parser("gif", help="run a script of commands and draw it as a GIF")
    gif.set_defaults(run=run_gif)
    gif.add_argument("script", type=Path, help="a file with one command per line; it is executed")
    gif.add_argument("path", nargs="?", default=".", type=Path, help="the repo folder")
    gif.add_argument("--out", type=Path, help="default: <repo>/docs/demo.gif")
    gif.add_argument("--columns", type=int, default=90, help="terminal width (default: 90)")
    gif.add_argument("--timeout", type=float, default=60, help="seconds per command")
    gif.add_argument("--force", action="store_true", help="replace an existing file")


def run_check(args: argparse.Namespace) -> int:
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


def run_preview(args: argparse.Namespace) -> int:
    from launch_anything import preview  # Pillow is only loaded when an image is drawn

    out = _target(args, "social-preview.png")
    card = preview.read_card(Repo.load(args.path), args.title, args.tagline)
    preview.save(preview.render(card, args.screenshot), out)
    print(f"wrote {out} (1280x640, {out.stat().st_size // 1000} KB)")
    print("upload it in the repo settings under Social preview; GitHub has no API for that")
    return 0


def run_gif(args: argparse.Namespace) -> int:
    from launch_anything import gif, session

    if not MIN_COLUMNS <= args.columns <= MAX_COLUMNS:
        raise UsageError(f"--columns must be between {MIN_COLUMNS} and {MAX_COLUMNS}")
    out = _target(args, "demo.gif")
    commands = session.read_script(args.script)
    steps = session.run(commands, args.path, args.columns, args.timeout)
    for step in steps:
        if step.exit_code:
            print(f"note: '{step.command}' exited {step.exit_code}", file=sys.stderr)
    terminal = gif.render(steps, args.columns)
    gif.save(terminal, out)
    if terminal.undrawable:
        count = len(terminal.undrawable)
        print(f"note: the font lacks {count} characters, drawn as '?'", file=sys.stderr)
    print(f"wrote {out} ({len(steps)} commands, {out.stat().st_size // 1000} KB)")
    return 0


def _target(args: argparse.Namespace, name: str) -> Path:
    """Where to write, without overwriting a file the user already has."""
    out = args.out or args.path / "docs" / name
    if out.exists() and not args.force:
        raise UsageError(f"{out} already exists; pass --force to replace it")
    return out


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):  # a README quote may not fit the console encoding
        sys.stdout.reconfigure(errors="replace")
    if not args.path.is_dir():
        print(f"error: {args.path} is not a folder", file=sys.stderr)
        return 2
    try:
        return args.run(args)
    except UsageError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
