"""Turn finished commands into a terminal-style GIF. The output is drawn, not screen-captured."""

from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageDraw

from launch_anything import draw
from launch_anything.session import Step

FONT_SIZE = 18
LINE_HEIGHT = 24
PADDING = 20
BAR_HEIGHT = 36
ROWS = 22
CHARS_PER_FRAME = 2
TYPING_MS = 60
BEFORE_OUTPUT_MS = 500
READING_MS = 2000
FINAL_MS = 4000
COLOURS = 64


@dataclass
class Terminal:
    """The visible lines, each as (text, colour), and the frames drawn so far."""

    columns: int
    lines: list[tuple[str, str]] = field(default_factory=list)
    undrawable: set[str] = field(default_factory=set)
    frames: list[Image.Image] = field(default_factory=list)
    durations: list[int] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.face = draw.font("mono", FONT_SIZE)
        self.cell = max(1, round(self.face.getlength("M")))

    def add(self, text: str, colour: str) -> None:
        missing = draw.missing_characters(text, self.face)
        self.undrawable |= missing
        text = "".join("?" if c in missing else c for c in text)
        for start in range(0, max(len(text), 1), self.columns):
            self.lines.append((text[start : start + self.columns], colour))

    def snapshot(self, milliseconds: int) -> None:
        size = (self.columns * self.cell + 2 * PADDING, BAR_HEIGHT + ROWS * LINE_HEIGHT + PADDING)
        image = Image.new("RGB", size, draw.BACKGROUND)
        canvas = ImageDraw.Draw(image)
        canvas.rectangle((0, 0, size[0], BAR_HEIGHT - 8), fill=draw.PANEL)
        for index, colour in enumerate(("#ff5f56", "#ffbd2e", "#27c93f")):
            left = PADDING + index * 20
            canvas.ellipse((left, 8, left + 12, 20), fill=colour)
        for row, (text, colour) in enumerate(self.lines[-ROWS:]):
            self._write(canvas, row, text, colour)
        self.frames.append(image)
        self.durations.append(milliseconds)

    def _write(self, canvas, row: int, text: str, colour: str) -> None:
        # One cell per character, so columns line up even without a monospace font.
        top = BAR_HEIGHT + row * LINE_HEIGHT
        for column, char in enumerate(text):
            if char != " ":
                place = (PADDING + column * self.cell, top)
                canvas.text(place, char, font=self.face, fill=colour)


def _type(terminal: Terminal, command: str) -> None:
    kept = len(terminal.lines)
    for end in range(0, len(command) + CHARS_PER_FRAME, CHARS_PER_FRAME):
        del terminal.lines[kept:]
        terminal.add(f"$ {command[:end]}", draw.ACCENT)
        terminal.snapshot(TYPING_MS)


def render(steps: list[Step], columns: int) -> Terminal:
    terminal = Terminal(columns)
    for step in steps:
        _type(terminal, step.command)
        terminal.durations[-1] = BEFORE_OUTPUT_MS
        for line in step.output.split("\n") if step.output else []:
            terminal.add(line, draw.TEXT)
        terminal.add("", draw.TEXT)
        terminal.snapshot(READING_MS)
    terminal.durations[-1] = FINAL_MS
    return terminal


def save(terminal: Terminal, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # One palette from the fullest frame, so colours do not flicker between frames.
    palette = terminal.frames[-1].quantize(COLOURS)
    frames = [f.quantize(palette=palette, dither=Image.Dither.NONE) for f in terminal.frames]
    frames[0].save(
        path,
        "GIF",
        save_all=True,
        append_images=frames[1:],
        duration=terminal.durations,
        loop=0,
        optimize=True,
    )
