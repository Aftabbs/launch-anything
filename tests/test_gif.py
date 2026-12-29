import os
import sys
from pathlib import Path

import pytest
from PIL import Image

from launch_anything.cli import main
from launch_anything.gif import render
from launch_anything.session import Step, clean

PYTHON = f'"{sys.executable}"'


def gif(project, script, *extra):
    project.write("demo.txt", script)
    return main(["gif", str(project.root / "demo.txt"), str(project.root), "--force", *extra])


def test_runs_the_script_and_writes_an_animated_gif(project, capsys):
    assert gif(project, f'# a comment\n\n{PYTHON} -c "print(6*7)"\n') == 0
    with Image.open(project.root / "docs/demo.gif") as image:
        assert image.n_frames > 3
        assert image.info["loop"] == 0
    assert "1 commands" in capsys.readouterr().out


def test_commands_run_inside_the_repo(project):
    code = "import pathlib; pathlib.Path('made-here').write_text('x')"
    assert gif(project, f'{PYTHON} -c "{code}"\n') == 0
    assert (project.root / "made-here").exists()


def test_reports_a_failing_command_but_still_draws_it(project, capsys):
    assert gif(project, f'{PYTHON} -c "raise SystemExit(3)"\n') == 0
    assert "exited 3" in capsys.readouterr().err


def test_writes_nothing_when_the_output_shows_a_secret(project, capsys):
    code = "print('ghp_' + 'a1B2c3D4e5' * 4)"
    assert gif(project, f'{PYTHON} -c "{code}"\n') == 2
    assert "possible secret (GitHub token)" in capsys.readouterr().err
    assert (project.root / "docs/demo.gif").read_bytes() == b"GIF89a"  # untouched


def test_a_slow_command_stops_the_run(project, capsys):
    code = "import time; time.sleep(5)"
    assert gif(project, f'{PYTHON} -c "{code}"\n', "--timeout", "0.5") == 2
    assert "ran for more than 0.5 seconds" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("script", "extra", "message"),
    [
        ("# nothing\n", [], "has no commands"),
        ("echo hi\n", ["--columns", "5"], "--columns must be"),
    ],
)
def test_bad_input_exits_2(project, capsys, script, extra, message):
    assert gif(project, script, *extra) == 2
    assert message in capsys.readouterr().err


def test_does_not_overwrite_without_force(project):
    project.write("demo.txt", "echo hi\n")
    argv = ["gif", str(project.root / "demo.txt"), str(project.root)]
    assert main(argv) == 2  # the fixture already has docs/demo.gif


def test_output_is_cleaned_before_drawing():
    home = str(Path.home())
    raw = f"\x1b[32mok\x1b[0m\r\n10%\r100%\n{home}{'/'}project\n"
    assert clean(raw) == "ok\n100%\n~/project"


def test_long_output_wraps_and_scrolls():
    terminal = render([Step("x", "\n".join(["y" * 100] * 30), 0)], columns=40)
    assert all(len(text) <= 40 for text, _ in terminal.lines)
    assert len({frame.size for frame in terminal.frames}) == 1
    assert len(terminal.frames) == len(terminal.durations)


def test_a_character_the_font_lacks_is_marked_not_drawn_as_a_box():
    terminal = render([Step("x", "ok \ufe0f \U0010fffd", 0)], columns=40)
    assert terminal.undrawable == {"\U0010fffd"}
    assert ("ok \ufe0f ?", "#e6edf3") in terminal.lines


def test_every_spelling_of_the_home_folder_is_hidden(monkeypatch):
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: cls("/home/sam")))
    raw = "/home/sam/a\n//home//sam/b\n/home/samuel/c\nno /home/sam."
    assert clean(raw) == "~/a\n~/b\n/home/samuel/c\nno ~."


@pytest.mark.skipif(os.name != "nt", reason="Windows path spellings")
def test_windows_spellings_of_the_home_folder_are_hidden(monkeypatch):
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: cls(r"C:\Users\Sam")))
    spellings = [
        r"C:\Users\Sam",
        r"C:\\Users\\Sam",
        "c:/users/sam",
        "/c/Users/Sam",
        "/mnt/c/Users/Sam",
    ]
    assert clean("\n".join(s + "/x" for s in spellings)) == "\n".join(["~/x"] * 5)
