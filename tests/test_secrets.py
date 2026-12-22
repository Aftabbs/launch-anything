import hashlib

import pytest

BODY = hashlib.sha256(b"made up for this test").hexdigest()

# Joined here so that no full key-shaped string is committed to this repo.
FAKES = {
    "AWS access key": "AKIA" + BODY[:16].upper(),
    "GitHub token": "ghp" + "_" + BODY[:36],
    "Anthropic API key": "sk-" + "ant-api03-" + BODY,
    "OpenAI API key": "sk-" + "proj-" + BODY,
    "Google API key": "AIza" + BODY[:35],
    "Slack token": "xox" + "b-" + BODY[:30],
    "Stripe live key": "sk_" + "live_" + BODY[:24],
    "Hugging Face token": "hf" + "_" + BODY[:34],
    "Groq API key": "gsk" + "_" + BODY[:52],
    "PyPI token": "pypi-" + "AgE" + BODY,
    "npm token": "npm" + "_" + BODY[:36],
    "private key": "-----BEGIN RSA " + "PRIVATE KEY-----\n" + BODY,
}


@pytest.mark.parametrize("kind", FAKES)
def test_finds_a_planted_key_without_printing_it(project, kind):
    project.write("config.py", f"# settings\nKEY = '{FAKES[kind]}'\n")
    status, message = project.outcome("secrets")
    assert (status, message) == ("fail", f"possible secret: config.py:2 ({kind})")
    assert BODY[:16].lower() not in message.lower()


@pytest.mark.parametrize(
    "text",
    [
        f'"integrity": "sha512-{BODY}{BODY}=="',
        f"--hash=sha256:{BODY}",
        "AKIA" + "IOSFODNN7EXAMPLE",
        "ghp" + "_" + "x" * 36,
        "-----BEGIN PRIVATE KEY-----\n...\n",
    ],
)
def test_ignores_hashes_and_placeholders(project, text):
    project.write("package-lock.json", text)
    assert project.outcome("secrets")[0] == "pass"


def test_reports_an_env_file_git_does_not_ignore(project):
    project.git_init()
    project.write(".env", "DEBUG=1\n")
    message = "possible secret: .env (environment file is not ignored by git)"
    assert project.outcome("secrets") == ("fail", message)


def test_accepts_an_ignored_env_file(project):
    project.git_init()
    project.write(".gitignore", ".env\n")
    project.write(".env", f"KEY={FAKES['GitHub token']}\n")
    assert project.outcome("secrets")[0] == "pass"
