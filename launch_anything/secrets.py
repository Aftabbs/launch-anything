"""Find strings that are almost certainly live credentials. Never prints the value."""

import re
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor

from launch_anything.repo import Repo

MAX_FILE_BYTES = 1_000_000
MAX_READERS = 8
BINARY_SNIFF_BYTES = 8_000

# Only formats with a fixed prefix, so hashes in lockfiles do not match. The first item lists
# those prefixes: a plain substring test on them skips the slow regex for almost every file.
PATTERNS = {
    "AWS access key": (("AKIA", "ASIA"), r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    "GitHub token": (
        ("ghp_", "gho_", "ghu_", "ghs_", "ghr_", "github_pat_"),
        r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{60,})",
    ),
    "Anthropic API key": (("sk-ant-",), r"\bsk-ant-[A-Za-z0-9_-]{32,}"),
    "OpenAI API key": (("sk-",), r"\bsk-(?:proj-|svcacct-)?(?!ant-)[A-Za-z0-9_-]{40,}"),
    "Google API key": (("AIza",), r"\bAIza[0-9A-Za-z_-]{35}"),
    "Slack token": (("xox",), r"\bxox[abprs]-[0-9A-Za-z-]{20,}"),
    "Stripe live key": (("k_live_",), r"\b[sr]k_live_[0-9A-Za-z]{20,}"),
    "Hugging Face token": (("hf_",), r"\bhf_[A-Za-z0-9]{34,}"),
    "Groq API key": (("gsk_",), r"\bgsk_[A-Za-z0-9]{40,}"),
    "PyPI token": (("pypi-AgE",), r"\bpypi-AgE[A-Za-z0-9_-]{50,}"),
    "npm token": (("npm_",), r"\bnpm_[A-Za-z0-9]{36}\b"),
    "private key": (
        ("PRIVATE KEY-----",),
        r"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----\s*\S*[A-Za-z0-9+/=]{40}",
    ),
}
COMPILED = {kind: (prefixes, re.compile(rule)) for kind, (prefixes, rule) in PATTERNS.items()}
PLACEHOLDER = re.compile(r"example|placeholder|your|(.)\1{7}", re.IGNORECASE)
ENV_FILE = re.compile(r"(?:^|/)\.env(?:\.(?:local|production|development))?$")


def find(repo: Repo) -> list[str]:
    """Return 'path:line (kind)' for each hit."""
    # Opening files is the slow part, above all under Windows antivirus, and threads overlap it.
    with ThreadPoolExecutor(MAX_READERS) as pool:
        return [hit for hits in pool.map(lambda f: _scan(repo, f), repo.files) for hit in hits]


def _scan(repo: Repo, name: str) -> list[str]:
    hits = []
    # Without git we cannot tell whether a .env would be committed.
    if repo.is_git and ENV_FILE.search(name):
        hits.append(f"{name} (environment file is not ignored by git)")
    text = _text(repo, name)
    for kind, start in _matches(text):
        line = text.count("\n", 0, start) + 1
        hits.append(f"{name}:{line} ({kind})")
    return hits


def kinds_in(text: str) -> list[str]:
    """Return the kinds of secret found in a string, such as captured command output."""
    return sorted({kind for kind, _ in _matches(text)})


def _matches(text: str) -> Iterator[tuple[str, int]]:
    for kind, (prefixes, pattern) in COMPILED.items():
        if not any(prefix in text for prefix in prefixes):
            continue
        for match in pattern.finditer(text):
            if not PLACEHOLDER.search(match[0]):
                yield kind, match.start()


def _text(repo: Repo, name: str) -> str:
    path = repo.root / name
    if path.stat().st_size > MAX_FILE_BYTES:
        return ""
    data = path.read_bytes()
    if b"\0" in data[:BINARY_SNIFF_BYTES]:
        return ""
    return data.decode("utf-8", "replace")
