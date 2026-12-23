"""Fonts, colours and text layout shared by the preview image and the terminal GIF."""

import unicodedata

from PIL import ImageDraw, ImageFont

BACKGROUND = "#0f1419"
PANEL = "#171e26"
TEXT = "#e6edf3"
MUTED = "#9da7b3"
ACCENT = "#7ee787"

NO_SUCH_CHARACTER = "\U0010fffe"
EMOJI_PLANE = range(0x1F000, 0x20000)
VARIATION_SELECTORS = {chr(code) for code in range(0xFE00, 0xFE10)}

FONT_FILES = {
    "mono": ("consola.ttf", "DejaVuSansMono.ttf", "Menlo.ttc", "LiberationMono-Regular.ttf"),
    "sans": ("segoeui.ttf", "DejaVuSans.ttf", "Helvetica.ttc", "LiberationSans-Regular.ttf"),
    "bold": ("segoeuib.ttf", "DejaVuSans-Bold.ttf", "Helvetica.ttc", "LiberationSans-Bold.ttf"),
}


def font(style: str, size: int) -> ImageFont.FreeTypeFont:
    """Return the first system font that exists, else the one built into Pillow."""
    for name in FONT_FILES[style]:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def missing_characters(text: str, face) -> set[str]:
    """Characters the font would draw as an empty box."""
    box = _shape(face, NO_SUCH_CHARACTER)
    visible = {c for c in text if not c.isspace() and unicodedata.category(c) != "Cf"}
    return {c for c in visible - VARIATION_SELECTORS if _shape(face, c) == box}


def drop_undrawable_symbols(text: str, face) -> tuple[str, bool]:
    """Leave out emoji the font lacks. Say whether anything else cannot be drawn."""
    missing = missing_characters(text, face)
    symbols = {c for c in missing if _is_symbol(c)}
    kept = "".join(c for c in text if c not in symbols)
    return " ".join(kept.split()), bool(missing - symbols)


def _is_symbol(character: str) -> bool:
    category = unicodedata.category(character)
    # An older Python does not know the newest emoji yet and calls them unassigned.
    return category == "So" or (category == "Cn" and ord(character) in EMOJI_PLANE)


def _shape(face, character: str) -> tuple:
    mask = face.getmask(character)
    return mask.size, bytes(mask)


def wrap(
    canvas: ImageDraw.ImageDraw, text: str, face: ImageFont.FreeTypeFont, width: int
) -> list[str]:
    """Break text into lines that fit. A single word wider than the line is cut."""
    lines: list[str] = []
    for word in text.split():
        joined = f"{lines[-1]} {word}" if lines else word
        if lines and canvas.textlength(joined, font=face) <= width:
            lines[-1] = joined
            continue
        while canvas.textlength(word, font=face) > width and len(word) > 1:
            cut = _fitting(canvas, word, face, width)
            lines.append(word[:cut])
            word = word[cut:]
        lines.append(word)
    return lines


def _fitting(canvas, word: str, face, width: int) -> int:
    cut = len(word) - 1
    while cut > 1 and canvas.textlength(word[:cut], font=face) > width:
        cut -= 1
    return cut
