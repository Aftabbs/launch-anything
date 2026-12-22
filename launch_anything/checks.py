"""The nine checks. Each returns one Result with an exact reason."""

import re
from pathlib import PurePosixPath
from urllib.parse import unquote, urlsplit

from launch_anything import secrets
from launch_anything.github import GitHubInfo
from launch_anything.images import image_size
from launch_anything.model import FAIL, PASS, SKIP, Result
from launch_anything.readme import opening_paragraph
from launch_anything.repo import Repo

MAX_PROMISE_CHARS = 160
SOCIAL_SIZE = (1280, 640)
MAX_SOCIAL_BYTES = 1_000_000
MAX_LISTED = 5

NO_README = "there is no README.md"
WRITE_README = "Add a README.md at the top of the repo."
PROMISE_PLACEHOLDER = re.compile(r"\b(todo|tbd|lorem ipsum|project description)\b", re.IGNORECASE)
INSTALL = re.compile(
    r"\b(?:pip3?|pipx|uv(?: pip| tool)?|conda|mamba|brew|cargo|go|gem|apt(?:-get)?|winget|scoop"
    r"|choco|npm|pnpm|yarn|bun|code|composer|poetry) "
    r"(?:install|add|i|sync|--install-extension|global add|require)\b"
    r"|\b(?:npx|bunx|uvx|pipx run|docker run|docker pull|docker compose up|git clone)\b"
    r"|\bcurl\b.*\|\s*(?:ba|z)?sh\b"
)
PACKAGE_INSTALL = {
    "python": re.compile(r"\b(?:pip3?|pipx|uv pip|uv tool) install\s+(.+)"),
    "node": re.compile(r"\b(?:npm|pnpm) (?:install|i|add)\s+(.+)"),
}
INSTALL_PLACEHOLDER = re.compile(
    r"<[^>]*(?:user|name|org|repo)[^>]*>|\byour[-_]?(?:user(?:name)?|name|org)\b", re.IGNORECASE
)
# Blocks in these languages show output or diagrams, not something to run.
NOT_RUNNABLE = {"text", "txt", "mermaid", "output", "diff", "plaintext"}
PLAIN_PACKAGE = re.compile(r"^@?[A-Za-z0-9][\w.-]*(?:/[\w.-]+)?$")
SCRIPT_RUN = re.compile(
    r"\b(?:python3?|node|streamlit run|bash)\s+([\w./\\-]+\.(?:py|js|mjs|sh))\b"
)
NPM_RUN = re.compile(r"\b(?:npm|pnpm|yarn|bun) run ([\w:.-]+)")
PROJECT_RUN = re.compile(
    r"\b(?:(?:npm|pnpm|yarn|bun) (?:start|dev)|cargo run|go run|flutter run|make)\b"
)
BADGE = re.compile(r"shields\.io|badge|/workflows/|codecov|coveralls", re.IGNORECASE)
DECORATION = re.compile(r"logo|icon|banner|avatar|social", re.IGNORECASE)
MEDIA = re.compile(r"\.(?:gif|png|jpe?g|webp|svg|mp4|webm|mov)$", re.IGNORECASE)
HOSTED_VIDEO = re.compile(r"github\.com/user-attachments/assets/|asciinema\.org/a/")
SOCIAL_NAME = re.compile(r"social|og[-_]?image|open[-_]?graph", re.IGNORECASE)


def run_all(repo: Repo, github: GitHubInfo) -> list[Result]:
    return [
        check_promise(repo),
        check_install(repo),
        check_demo(repo),
        check_example(repo),
        check_links(repo),
        check_licence(repo),
        check_social(repo, github),
        check_topics(github),
        check_secrets(repo),
    ]


def check_promise(repo: Repo) -> Result:
    fix = "Under the title, say in one sentence what a user gets."
    if repo.readme is None:
        return Result("promise", FAIL, NO_README, WRITE_README)
    text = opening_paragraph(repo.readme.prose)
    if not text:
        return Result("promise", FAIL, "no sentence between the title and the first section", fix)
    if PROMISE_PLACEHOLDER.search(text):
        return Result("promise", FAIL, "the opening line is a placeholder", fix)
    sentence = re.split(r"(?<=[.!?])\s", text, maxsplit=1)[0]
    if len(sentence) > MAX_PROMISE_CHARS:
        reason = f"the opening sentence is {len(sentence)} characters, over {MAX_PROMISE_CHARS}"
        return Result("promise", FAIL, reason, fix)
    return Result("promise", PASS, f'"{sentence}"')


def check_install(repo: Repo) -> Result:
    fix = "Put the one install command in a code block near the top."
    if repo.readme is None:
        return Result("install", FAIL, NO_README, WRITE_README)
    commands = [line for line in _code_lines(repo) if INSTALL.search(line)]
    if not commands:
        return Result("install", FAIL, "no install command in a code block", fix)
    unfilled = [c for c in commands if INSTALL_PLACEHOLDER.search(c)]
    if unfilled:
        reason = f"the install command still has a placeholder: {unfilled[0]}"
        return Result("install", FAIL, reason, "Put the real owner and repo name in it.")
    wrong = _wrong_package(repo, commands)
    if wrong:
        reason = f"the README installs '{wrong}' but the package is named '{repo.package.name}'"
        return Result("install", FAIL, reason, "Use the name from the manifest.")
    return Result("install", PASS, f"found: {commands[0]}")


def _wrong_package(repo: Repo, commands: list[str]) -> str:
    """Return the package the README installs when no command installs this project."""
    pattern = PACKAGE_INSTALL.get(repo.package.ecosystem)
    installed = []
    for command in commands:
        match = pattern.search(command) if pattern else None
        words = match[1].split("#")[0].split() if match else []
        if match and (not words or any(word.startswith("-") for word in words)):
            return ""  # -r, -e, --index-url and friends: too varied to judge
        for word in words:
            bare = re.split(r"\[|[=<>~!]=|(?<=.)@", word.strip("\"'"), maxsplit=1)[0]
            if not PLAIN_PACKAGE.match(bare) or bare == ".":
                return ""
            installed.append(bare)
    # A README can install only helpers and get the project itself with git clone.
    if any("git clone" in command for command in commands):
        return ""
    is_match = _normal(repo.package.name) in {_normal(name) for name in installed}
    return "" if is_match or not installed else installed[0]


def check_demo(repo: Repo) -> Result:
    fix = "Add a GIF or screenshot of the tool working, and show it near the top."
    if repo.readme is None:
        return Result("demo", FAIL, NO_README, WRITE_README)
    images = [i for i in repo.readme.images if not BADGE.search(i)]
    videos = HOSTED_VIDEO.search(repo.readme.prose)
    candidates = [i for i in images if not DECORATION.search(PurePosixPath(urlsplit(i).path).name)]
    missing = []
    for image in candidates:
        local = _local_target(image)
        if local is None:
            return Result("demo", PASS, f"found: {image} (hosted elsewhere, not opened)")
        if local in repo.paths and MEDIA.search(local):
            return Result("demo", PASS, f"found: {local}")
        missing.append(local)
    if videos:
        return Result("demo", PASS, "found a hosted recording (not opened)")
    if missing:
        return Result("demo", FAIL, f"the README shows {missing[0]}, which is not in the repo", fix)
    if images:
        return Result("demo", FAIL, "the only images are a logo or banner", fix)
    return Result("demo", FAIL, "no demo image or GIF in the README", fix)


def check_example(repo: Repo) -> Result:
    fix = "Add a code block with a command or snippet the reader can paste and run."
    if repo.readme is None:
        return Result("example", FAIL, NO_README, WRITE_README)
    lines = [x for x in _code_lines(repo) if not INSTALL.search(x) and not x.startswith("cd ")]
    if not lines:
        return Result("example", FAIL, "no usage example in a code block", fix)
    missing = []
    for line in lines:
        script = SCRIPT_RUN.search(line)
        if script and _has_file(repo, script[1]):
            return Result("example", PASS, f"found: {line}")
        if script:
            missing.append(script[1])
        npm = NPM_RUN.search(line)
        if (npm and npm[1] in repo.npm_scripts) or PROJECT_RUN.search(line):
            return Result("example", PASS, f"found: {line}")
        if npm:
            missing.append(f"npm script '{npm[1]}'")
    names = [n for n in (repo.package.name, *repo.package.commands) if n]
    for line in lines:
        if any(_mentions(line, name) for name in names):
            return Result("example", PASS, f"found: {line}")
    if missing:
        reason = f"the README runs {missing[0]}, which is not in the repo"
        return Result("example", FAIL, reason, "Fix the file name in the example.")
    if names:
        return Result("example", FAIL, f"no code block uses '{names[-1]}'", fix)
    return Result("example", PASS, f"found: {lines[0]}")


def check_links(repo: Repo) -> Result:
    if repo.readme is None:
        return Result("links", FAIL, NO_README, WRITE_README)
    targets = [_local_target(t) for t in repo.readme.links + repo.readme.images]
    local = sorted({t for t in targets if t is not None})
    broken = [t for t in local if t not in repo.paths]
    if not broken:
        return Result("links", PASS, f"{len(local)} relative links, all resolve")
    by_lower = {p.lower(): p for p in repo.paths}
    named = [
        f"{t} (the file is {by_lower[t.lower()]})" if t.lower() in by_lower else t for t in broken
    ]
    fix = "Fix the path, or commit the file. GitHub paths are case-sensitive."
    return Result("links", FAIL, f"not in the repo: {_listed(named)}", fix)


def check_licence(repo: Repo) -> Result:
    names = [f for f in repo.files if re.match(r"(licen[cs]e|copying|unlicense)[^/]*$", f, re.I)]
    if not names:
        fix = "Add one, for example MIT: https://choosealicense.com."
        return Result("licence", FAIL, "there is no LICENSE file", fix)
    text = repo.read(names[0])
    if not text.strip():
        return Result("licence", FAIL, f"{names[0]} is empty", "Paste in the full licence text.")
    if re.search(r"\[(?:year|fullname)\]", text):
        reason = f"{names[0]} still has [year] or [fullname] in it"
        return Result("licence", FAIL, reason, "Fill in the year and your name.")
    return Result("licence", PASS, f"found: {names[0]}")


def check_social(repo: Repo, github: GitHubInfo) -> Result:
    wanted = f"{SOCIAL_SIZE[0]}x{SOCIAL_SIZE[1]}"
    fix = f"Save a {wanted} PNG as docs/social-preview.png and upload it in the repo settings."
    names = [
        f
        for f in repo.files
        if SOCIAL_NAME.search(PurePosixPath(f).name) and f.lower().endswith((".png", ".jpg"))
    ]
    if not names:
        if github.has_social_preview:
            return Result("social-preview", PASS, "uploaded on GitHub (size not checked)")
        return Result("social-preview", FAIL, "there is no social preview image", fix)
    problems = []
    for name in names:
        path = repo.root / name
        size = image_size(path)
        if size == SOCIAL_SIZE and path.stat().st_size < MAX_SOCIAL_BYTES:
            is_pending = not github.problem and not github.has_social_preview
            note = ", but not uploaded in the GitHub settings yet" if is_pending else ""
            return Result("social-preview", PASS, f"{name} is {wanted}{note}")
        if size is None:
            problems.append(f"{name} is not a readable PNG or JPEG")
        elif size != SOCIAL_SIZE:
            problems.append(f"{name} is {size[0]}x{size[1]}, not {wanted}")
        else:
            problems.append(f"{name} is over GitHub's 1 MB limit")
    return Result("social-preview", FAIL, problems[0], fix)


def check_topics(github: GitHubInfo) -> Result:
    if github.problem:
        return Result("topics", SKIP, github.problem)
    if not github.topics:
        fix = "Add a few: gh repo edit --add-topic <topic>"
        return Result("topics", FAIL, f"{github.name} has no topics", fix)
    return Result("topics", PASS, ", ".join(github.topics))


def check_secrets(repo: Repo) -> Result:
    hits = secrets.find(repo)
    if hits:
        fix = "Revoke the key first, then remove it. It stays in git history after a delete."
        return Result("secrets", FAIL, f"possible secret: {_listed(hits)}", fix)
    reason = f"no known key format in {len(repo.files)} files (current files only, not history)"
    return Result("secrets", PASS, reason)


def _code_lines(repo: Repo) -> list[str]:
    blocks = [b for b in repo.readme.code_blocks if b.language not in NOT_RUNNABLE]
    lines = [line for block in blocks for line in block.lines]
    commands = [re.sub(r"^(?:\$|>|PS>)\s+", "", line.strip()) for line in lines]
    return [c for c in commands if c and not c.startswith(("#", "//"))]


def _local_target(target: str) -> str | None:
    """Return the repo path a link points to, or None if it leads out of the repo."""
    parts = urlsplit(target)
    if parts.scheme or parts.netloc or not parts.path:
        return None
    resolved: list[str] = []
    for piece in unquote(parts.path).split("/"):
        if piece == "..":
            if not resolved:
                return None  # ../../issues is a valid GitHub link to outside the files
            resolved.pop()
        elif piece not in ("", "."):
            resolved.append(piece)
    return "/".join(resolved) or "."


def _has_file(repo: Repo, script: str) -> bool:
    """Match on the end of the path, since the README may `cd` into a folder first."""
    wanted = script.replace("\\", "/").removeprefix("./")
    return any(f == wanted or f.endswith("/" + wanted) for f in repo.files)


def _mentions(line: str, name: str) -> bool:
    spelling = r"[-_.]".join(re.escape(part) for part in re.split(r"[-_.]", name))
    # "tidy: 3 files moved" is output and "tidy/" is a folder listing, so neither counts.
    pattern = rf"(?<![\w-]){spelling}(?![\w-]|:\s|/(?:\s|$))"
    return re.search(pattern, line, re.IGNORECASE) is not None


def _normal(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _listed(items: list[str]) -> str:
    extra = len(items) - MAX_LISTED
    return ", ".join(items[:MAX_LISTED]) + (f" and {extra} more" if extra > 0 else "")
