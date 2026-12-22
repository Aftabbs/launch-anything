"""Pull the parts of a README that the checks look at. Not a full Markdown parser."""

import re
from dataclasses import dataclass, field

FENCE = re.compile(r"^\s*(`{3,}|~{3,})\s*(\w*)")
LIST_ITEM = re.compile(r"^\s*([-*+]|\d+[.)])\s")
HEADING = re.compile(r"^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$")
SETEXT = re.compile(r"^\s{0,3}(=+|-{2,})\s*$")
COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
INLINE_CODE = re.compile(r"(`+)(?!`).+?(?<!`)\1(?!`)")
TARGET = r"\(\s*(?:<([^>]*)>|((?:[^()\s]|\([^()\s]*\))+))(?:\s+(?:\"[^\"]*\"|'[^']*'))?\s*\)"
MD_IMAGE = re.compile(r"!\[[^\]]*\]" + TARGET)
MD_LINK = re.compile(r"(?<!!)\[(?:[^\[\]]|\[[^\]]*\])*\]" + TARGET)
MD_REFERENCE = re.compile(r"^\s{0,3}\[([^\]^][^\]]*)\]:\s*<?([^\s>]+)>?", re.MULTILINE)
MD_REFERENCE_IMAGE = re.compile(r"!\[([^\]]*)\](?:\[([^\]]*)\])?(?!\()")
HTML_MEDIA = re.compile(r"<(?:img|video|source)\b[^>]*?\bsrc\s*=\s*[\"']([^\"']+)", re.IGNORECASE)
HTML_LINK = re.compile(r"<a\b[^>]*?\bhref\s*=\s*[\"']([^\"']+)", re.IGNORECASE)
HTML_HEADING = re.compile(r"<h([1-6])\b[^>]*>(.*?)</h\1>", re.IGNORECASE | re.DOTALL)
HTML_BLOCK_END = re.compile(r"</(?:p|div)>|<br\s*/?>", re.IGNORECASE)
HTML_TAG = re.compile(r"</?[a-zA-Z][^>]*>")
TAGLINE_LEVEL = 3


@dataclass
class CodeBlock:
    language: str = ""
    lines: list[str] = field(default_factory=list)


@dataclass
class Readme:
    name: str
    prose: str = ""
    code_blocks: list[CodeBlock] = field(default_factory=list)
    images: list[str] = field(default_factory=list)
    links: list[str] = field(default_factory=list)


def parse(name: str, text: str) -> Readme:
    prose, code_blocks = _split_code(COMMENT.sub("", text.lstrip("\ufeff")))
    linkable = INLINE_CODE.sub("", prose)
    references = {label.lower(): url for label, url in MD_REFERENCE.findall(linkable)}
    images = [a or b for a, b in MD_IMAGE.findall(linkable)] + HTML_MEDIA.findall(linkable)
    for alt, label in MD_REFERENCE_IMAGE.findall(linkable):
        url = references.get((label or alt).lower())
        if url:
            images.append(url)
    links = [a or b for a, b in MD_LINK.findall(linkable)] + HTML_LINK.findall(linkable)
    links += [url for url in references.values() if url not in images]
    return Readme(name, prose, code_blocks, images, links)


def _split_code(text: str) -> tuple[str, list[CodeBlock]]:
    """Separate prose from fenced and indented code blocks."""
    prose: list[str] = []
    blocks: list[CodeBlock] = []
    fence = ""
    in_list = in_indented = False
    previous_blank = True
    for line in text.splitlines():
        marker = FENCE.match(line)
        if fence:
            if marker and marker[1].startswith(fence) and not line.strip().strip(fence[0]):
                fence = ""
            else:
                blocks[-1].lines.append(line.strip())
            continue
        if marker:
            fence, in_indented, previous_blank = marker[1], False, True
            blocks.append(CodeBlock(marker[2].lower()))
            prose.append("")
            continue
        is_blank = not line.strip()
        is_indented = line.startswith(("    ", "\t")) and not is_blank
        if is_indented and not in_list and (in_indented or previous_blank):
            if not in_indented:
                blocks.append(CodeBlock())
                prose.append("")
            blocks[-1].lines.append(line.strip())
            in_indented = True
        else:
            in_indented = in_indented and is_blank
            if LIST_ITEM.match(line):
                in_list = True
            elif not is_blank and not line[0].isspace():
                in_list = False
            prose.append(line)
        previous_blank = is_blank
    return "\n".join(prose), [block for block in blocks if any(block.lines)]


def opening_paragraph(prose: str) -> str:
    """Return the first real sentence block between the title and the next section."""
    prose = HTML_HEADING.sub(lambda m: f"\n\n{'#' * int(m[1])} {_flat(m[2])}\n\n", prose)
    prose = HTML_BLOCK_END.sub("\n\n", prose)
    lines = prose.splitlines()
    paragraph: list[str] = []
    is_title_seen = False
    for index, line in enumerate(lines):
        following = lines[index + 1] if index + 1 < len(lines) else ""
        heading = HEADING.match(line)
        is_setext = bool(line.strip() and SETEXT.match(following)) and not LIST_ITEM.match(line)
        if heading or is_setext:
            if _is_sentence(paragraph):
                break
            if is_title_seen and heading and len(heading[1]) >= TAGLINE_LEVEL:
                paragraph = [heading[2]]  # some READMEs write the tagline as a small heading
                if _is_sentence(paragraph):
                    break
                paragraph = []
                continue
            if is_title_seen:
                return ""
            is_title_seen, paragraph = True, []
            continue
        if SETEXT.match(line):
            continue
        if line.strip():
            paragraph.append(line)
            continue
        if _is_sentence(paragraph):
            break
        paragraph = []
    return _plain(paragraph) if _is_sentence(paragraph) else ""


def _is_sentence(paragraph: list[str]) -> bool:
    """Reject badge rows, navigation links, lists and tables."""
    if not paragraph or LIST_ITEM.match(paragraph[0]) or paragraph[0].lstrip().startswith("|"):
        return False
    without_links = MD_LINK.sub("", MD_IMAGE.sub("", " ".join(paragraph)))
    without_links = re.sub(r"<a\b.*?</a>", "", without_links, flags=re.IGNORECASE)
    return len(re.findall(r"\w+", HTML_TAG.sub(" ", without_links))) >= 3


def _plain(paragraph: list[str]) -> str:
    text = MD_IMAGE.sub("", " ".join(line.lstrip(" >") for line in paragraph))
    text = re.sub(r"\[([^\]]*)\]" + TARGET, r"\1", text)
    return _flat(re.sub(r"[*`]|(?<!\w)_|_(?!\w)", "", text))


def _flat(text: str) -> str:
    return " ".join(HTML_TAG.sub(" ", text).split())
