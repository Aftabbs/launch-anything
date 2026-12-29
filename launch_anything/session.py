"""Run the commands of a demo script and keep what they really printed."""

import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from launch_anything import secrets
from launch_anything.model import UsageError

ANSI = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)|[@-_])")
CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


@dataclass
class Step:
    command: str
    output: str
    exit_code: int


def read_script(path: Path) -> list[str]:
    """One command per line. Blank lines and lines starting with # are left out."""
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as error:
        raise UsageError(f"cannot read the script {path}") from error
    lines = [line.strip() for line in text.splitlines()]
    commands = [line for line in lines if line and not line.startswith("#")]
    if not commands:
        raise UsageError(f"{path} has no commands in it")
    return commands


def run(commands: list[str], folder: Path, columns: int, timeout: float) -> list[Step]:
    env = {**os.environ, "COLUMNS": str(columns), "NO_COLOR": "1", "PYTHONIOENCODING": "utf-8"}
    steps = []
    for command in commands:
        try:
            done = subprocess.run(
                command,
                shell=True,  # the script is the user's own, and pipes must work
                cwd=folder,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired as error:
            raise UsageError(f"'{command}' ran for more than {timeout:g} seconds") from error
        output = clean(done.stdout.decode("utf-8", "replace"))
        steps.append(Step(_hide_home(command), output, done.returncode))
    _refuse_secrets(steps)
    return steps


def clean(output: str) -> str:
    """Drop colour codes, redrawn progress lines and the path to the home folder."""
    lines = []
    for line in ANSI.sub("", output).replace("\r\n", "\n").split("\n"):
        lines.append(CONTROL.sub("", line.rstrip("\r").split("\r")[-1].expandtabs()).rstrip())
    return _hide_home("\n".join(lines).strip("\n"))


def _hide_home(text: str) -> str:
    """A published GIF should not show the user's account name."""
    parts = Path.home().parts
    if len(parts) < 2:
        return text
    # One home folder, many spellings: C:\\Users\\a, the same with doubled backslashes (JSON,
    # tracebacks), C:/Users/a, and /c/Users/a from Git Bash or /mnt/c/Users/a from WSL.
    drive = re.fullmatch(r"([A-Za-z]):\\?", parts[0])
    root = rf"(?:{drive[1]}:|(?:/mnt)?/{drive[1]})" if drive else ""
    separator = r"[\\/]+"
    pattern = root + separator + separator.join(re.escape(part) for part in parts[1:])
    return re.sub(pattern + r"(?![\w-]|\.\w)", "~", text, flags=re.IGNORECASE)


def _refuse_secrets(steps: list[Step]) -> None:
    for step in steps:
        kinds = secrets.kinds_in(f"{step.command}\n{step.output}")
        if kinds:
            found = ", ".join(kinds)
            raise UsageError(f"'{step.command}' shows a possible secret ({found}); no GIF written")
