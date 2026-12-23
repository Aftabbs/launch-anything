from PIL import Image

from launch_anything.cli import main
from launch_anything.preview import read_card, render
from launch_anything.repo import Repo


def preview(project, *extra):
    return main(["preview", str(project.root), "--force", *extra])


def test_writes_an_image_that_passes_the_social_check(project):
    project.remove("docs/social-preview.png")
    assert preview(project) == 0
    assert project.outcome("social-preview") == ("pass", "docs/social-preview.png is 1280x640")


def test_takes_the_words_from_the_readme(project):
    card = read_card(Repo.load(project.root))
    assert (card.title, card.tagline, card.command) == (
        "Tidy",
        "Sort a messy folder into dated subfolders.",
        "pipx install tidy-folders",
    )


def test_does_not_overwrite_without_force(project, capsys):
    before = (project.root / "docs/social-preview.png").read_bytes()
    assert main(["preview", str(project.root)]) == 2
    assert "pass --force" in capsys.readouterr().err
    assert (project.root / "docs/social-preview.png").read_bytes() == before


def test_refuses_to_invent_a_tagline(project, capsys):
    project.write("README.md", "# Tidy\n")
    assert preview(project) == 2
    assert "pass --tagline" in capsys.readouterr().err
    assert preview(project, "--tagline", "Sorts folders.") == 0


def test_rejects_a_tagline_that_does_not_fit(project, capsys):
    assert preview(project, "--tagline", "word " * 200) == 2
    assert "shorter --tagline" in capsys.readouterr().err


def test_a_screenshot_is_placed_on_the_right(project):
    Image.new("RGB", (900, 600), "#ff0000").save(project.root / "shot.png")
    card = read_card(Repo.load(project.root))
    image = render(card, project.root / "shot.png")
    assert image.size == (1280, 640)
    assert image.getpixel((1150, 120)) == (255, 0, 0)


def test_a_broken_screenshot_is_a_clear_error(project, capsys):
    project.write("shot.png", "not an image")
    assert preview(project, "--screenshot", str(project.root / "shot.png")) == 2
    assert "cannot read the screenshot" in capsys.readouterr().err


def test_refuses_to_draw_empty_boxes(project, capsys):
    assert preview(project, "--tagline", "Sorts \U0010fffd folders.") == 2
    assert "cannot draw" in capsys.readouterr().err


def test_an_emoji_the_font_lacks_is_left_out(project):
    assert preview(project, "--title", "\U0001fae0 Tidy") == 0
