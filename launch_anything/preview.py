"""Draw the 1280x640 social preview from what the repo already says about itself."""

import re
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, UnidentifiedImageError

from launch_anything import draw
from launch_anything.checks import INSTALL, INSTALL_PLACEHOLDER, MAX_SOCIAL_BYTES, SOCIAL_SIZE
from launch_anything.model import UsageError
from launch_anything.readme import HEADING, HTML_HEADING, HTML_TAG, opening_paragraph
from launch_anything.repo import Repo

MARGIN = 80
TITLE_SIZE, TAGLINE_SIZE, COMMAND_SIZE = 84, 40, 28
MAX_TITLE_LINES, MAX_TAGLINE_LINES = 2, 4
SCREENSHOT_WIDTH = 520
COLOURS = 256


@dataclass
class Card:
    title: str
    tagline: str
    command: str = ""


def read_card(repo: Repo, title: str = "", tagline: str = "") -> Card:
    """Take the words from the README. Refuse to invent a tagline."""
    prose = repo.readme.prose if repo.readme else ""
    tagline = tagline or re.split(r"(?<=[.!?])\s", opening_paragraph(prose), maxsplit=1)[0]
    if not tagline:
        raise UsageError("the README has no opening sentence; add one or pass --tagline")
    title = title or _heading(prose) or repo.package.name or repo.root.name
    return Card(title, tagline, _install_command(repo))


def _heading(prose: str) -> str:
    html = HTML_HEADING.search(prose)
    if html and html[1] == "1":
        return " ".join(HTML_TAG.sub(" ", html[2]).split())
    for line in prose.splitlines():
        match = HEADING.match(line)
        if match and len(match[1]) == 1:
            text = re.sub(r"!\[[^\]]*\]\([^)]*\)|\[([^\]]*)\]\([^)]*\)", r"\1", match[2])
            return HTML_TAG.sub("", text).strip(" `*")
    return ""


def _install_command(repo: Repo) -> str:
    blocks = repo.readme.code_blocks if repo.readme else []
    for line in (line for block in blocks for line in block.lines):
        command = re.sub(r"^(?:\$|>|PS>)\s+", "", line)
        is_usable = INSTALL.search(command) and not INSTALL_PLACEHOLDER.search(command)
        if is_usable and not command.startswith("#"):
            return command
    return ""


def render(card: Card, screenshot: Path | None = None) -> Image.Image:
    image = Image.new("RGB", SOCIAL_SIZE, draw.BACKGROUND)
    canvas = ImageDraw.Draw(image)
    width = SOCIAL_SIZE[0] - 2 * MARGIN
    if screenshot:
        width -= SCREENSHOT_WIDTH + MARGIN // 2
        _paste_screenshot(image, screenshot)
    canvas.rectangle((MARGIN, MARGIN, MARGIN + 96, MARGIN + 8), fill=draw.ACCENT)
    top = _block(canvas, card.title, ("bold", TITLE_SIZE, draw.TEXT), (MARGIN + 36, width))
    _block(canvas, card.tagline, ("sans", TAGLINE_SIZE, draw.MUTED), (top + 24, width))
    if card.command:
        _command(canvas, card.command)
    return image


def _block(canvas, text: str, style: tuple, place: tuple[int, int]) -> int:
    """Write wrapped text at (top, width) and return where it ends."""
    name, size, colour = style
    top, width = place
    face = draw.font(name, size)
    is_title = name == "bold"
    limit = MAX_TITLE_LINES if is_title else MAX_TAGLINE_LINES
    flag = "--title" if is_title else "--tagline"
    text, is_missing_letters = draw.drop_undrawable_symbols(text, face)
    if is_missing_letters:
        raise UsageError(f"the font cannot draw some of these characters; pass another {flag}")
    lines = draw.wrap(canvas, text, face, width)
    if len(lines) > limit:
        raise UsageError(f"the text is too long for the image; pass a shorter {flag}")
    for line in lines:
        canvas.text((MARGIN, top), line, font=face, fill=colour)
        top += round(size * 1.25)
    return top


def _command(canvas, command: str) -> None:
    """Show the install command in a bar at the bottom, only if it fits whole."""
    face = draw.font("mono", COMMAND_SIZE)
    text = f"$ {command}"
    length = canvas.textlength(text, font=face)
    if length > SOCIAL_SIZE[0] - 2 * MARGIN - 48:
        return
    bottom = SOCIAL_SIZE[1] - MARGIN
    canvas.rounded_rectangle((MARGIN, bottom - 68, MARGIN + length + 48, bottom), 12, draw.PANEL)
    canvas.text((MARGIN + 24, bottom - 34), text, font=face, fill=draw.ACCENT, anchor="lm")


def _paste_screenshot(image: Image.Image, path: Path) -> None:
    try:
        shot = Image.open(path).convert("RGB")
    except (OSError, UnidentifiedImageError) as error:
        raise UsageError(f"cannot read the screenshot {path}") from error
    shot.thumbnail((SCREENSHOT_WIDTH, SOCIAL_SIZE[1] - 2 * MARGIN - 100))
    left = SOCIAL_SIZE[0] - MARGIN - shot.width
    image.paste(shot, (left, MARGIN))


def save(image: Image.Image, path: Path) -> None:
    """Write a PNG under GitHub's size limit, dropping to a palette if needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, "PNG", optimize=True)
    if path.stat().st_size >= MAX_SOCIAL_BYTES:
        image.quantize(COLOURS).save(path, "PNG", optimize=True)
