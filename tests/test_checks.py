import pytest
from conftest import png

from launch_anything.github import GitHubInfo


def test_a_complete_repo_passes_every_check(project):
    results = project.results()
    assert len(results) == 9
    assert {name: r.message for name, r in results.items() if r.status != "pass"} == {}


def test_a_bare_repo_fails_with_a_reason_for_each_check(project):
    for name in ("README.md", "LICENSE", "docs/social-preview.png"):
        project.remove(name)
    results = project.results(GitHubInfo("", "someone/tidy", [], False))
    failed = {name for name, r in results.items() if r.status == "fail"}
    assert failed == set(results) - {"secrets"}
    assert all(results[name].fix for name in failed)


PROMISE = "Sort a messy folder into dated subfolders."


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("", "no sentence between the title and the first section"),
        ("TODO: say what this does", "the opening line is a placeholder"),
        ("Sort " + "very " * 40 + "well.", "the opening sentence is 210 characters, over 160"),
    ],
)
def test_promise_fails(project, text, message):
    project.replace(PROMISE, text)
    assert project.outcome("promise") == ("fail", message)


@pytest.mark.parametrize(
    "text",
    [
        "> **Sort** a [messy folder](docs/guide.md) into dated subfolders.",
        '<p align="center">Sort a messy folder into dated subfolders.</p>',
        "### Sort a messy folder into dated subfolders.",
        PROMISE + " It also has a second sentence, which can be as long as it likes. " + "x " * 99,
    ],
)
def test_promise_is_found_in_common_layouts(project, text):
    project.replace(PROMISE, text)
    assert project.outcome("promise") == ("pass", f'"{PROMISE}"')


@pytest.mark.parametrize("title", ["Tidy\n====", '<h1 align="center">Tidy</h1>'])
def test_promise_is_found_under_other_title_styles(project, title):
    project.replace("# Tidy\n", title + "\n")
    assert project.outcome("promise") == ("pass", f'"{PROMISE}"')


INSTALL = "pipx install tidy-folders"


@pytest.mark.parametrize(
    ("command", "message"),
    [
        ("tidy --help", "no install command in a code block"),
        (
            "pip install tidy",
            "the README installs 'tidy' but the package is named 'tidy-folders'",
        ),
        (
            "git clone https://github.com/<your-username>/tidy",
            "the install command still has a placeholder: "
            "git clone https://github.com/<your-username>/tidy",
        ),
    ],
)
def test_install_fails(project, command, message):
    project.replace(INSTALL, command)
    assert project.outcome("install") == ("fail", message)


@pytest.mark.parametrize(
    "command",
    [
        "$ pip install Tidy_Folders",
        'pip install "tidy-folders[all]>=1.0"',
        "pip install pillow tidy-folders",
        "pip install -r requirements.txt",
        "pipx install git+https://github.com/someone/tidy",
        "brew install tidy",
    ],
)
def test_install_accepts(project, command):
    project.replace(INSTALL, command)
    assert project.outcome("install")[0] == "pass"


DEMO = "![Before and after](docs/demo.gif)"


@pytest.mark.parametrize(
    ("image", "message"),
    [
        ("", "no demo image or GIF in the README"),
        ("![logo](docs/logo.png)", "the only images are a logo or banner"),
        ("![x](docs/gone.gif)", "the README shows docs/gone.gif, which is not in the repo"),
        ("`![x](docs/demo.gif)`", "no demo image or GIF in the README"),
        ("<!-- ![x](docs/demo.gif) -->", "no demo image or GIF in the README"),
    ],
)
def test_demo_fails(project, image, message):
    project.replace(DEMO, image)
    assert project.outcome("demo") == ("fail", message)


@pytest.mark.parametrize(
    "image",
    [
        '<img width="400" src="docs/demo.gif">',
        "![shot][demo]\n\n[demo]: docs/demo.gif",
        "https://github.com/user-attachments/assets/1e695536",
        "[![asciicast](https://asciinema.org/a/1.svg)](https://asciinema.org/a/1)",
    ],
)
def test_demo_accepts(project, image):
    project.replace(DEMO, image)
    assert project.outcome("demo")[0] == "pass"


EXAMPLE = "```bash\ntidy ~/Downloads\n```"


@pytest.mark.parametrize(
    ("block", "message"),
    [
        ("", "no usage example in a code block"),
        ("```\nls -la\n```", "no code block uses 'tidy'"),
        ("```text\ntidy ~/Downloads\n```", "no usage example in a code block"),
        ("```\ntidy: 3 files moved\n```", "no code block uses 'tidy'"),
        ("```\ntidy/\n```", "no code block uses 'tidy'"),
        ("```\npython app.py\n```", "the README runs app.py, which is not in the repo"),
    ],
)
def test_example_fails(project, block, message):
    project.replace(EXAMPLE, block)
    assert project.outcome("example") == ("fail", message)


def test_example_accepts_a_script_in_a_subfolder(project):
    project.write("server/app.py", "")
    project.replace(EXAMPLE, "```\ncd server\npython app.py\n```")
    assert project.outcome("example") == ("pass", "found: python app.py")


def test_example_accepts_any_command_without_a_manifest(project):
    project.remove("pyproject.toml")
    project.replace(EXAMPLE, "```\nmake run\n```")
    assert project.outcome("example") == ("pass", "found: make run")


def test_example_accepts_an_npm_script_that_exists(project):
    project.write("package.json", '{"scripts": {"dev": "vite"}}')
    project.replace(EXAMPLE, "```\nnpm run dev  # opens the app\n```")
    assert project.outcome("example")[0] == "pass"


def test_example_names_an_npm_script_that_does_not_exist(project):
    project.write("package.json", '{"scripts": {"dev": "vite"}}')
    project.replace(EXAMPLE, "```\nnpm run serve\n```")
    message = "the README runs npm script 'serve', which is not in the repo"
    assert project.outcome("example") == ("fail", message)


def test_links_names_missing_files(project):
    project.replace("docs/guide.md#start", "docs/nope.md")
    assert project.outcome("links") == ("fail", "not in the repo: docs/nope.md")


def test_links_catches_wrong_letter_case(project):
    project.replace("docs/guide.md#start", "docs/Guide.md")
    message = "not in the repo: docs/Guide.md (the file is docs/guide.md)"
    assert project.outcome("links") == ("fail", message)


def test_links_catches_a_file_git_ignores(project):
    project.git_init()
    project.write(".gitignore", "docs/guide.md\n")
    assert project.outcome("links") == ("fail", "not in the repo: docs/guide.md")


@pytest.mark.parametrize(
    "link", ["#start", "mailto:a@example.org", "docs/", "./docs/guide.md", "<docs/my file.md>"]
)
def test_links_accepts(project, link):
    project.write("docs/my file.md", "")
    project.replace("docs/guide.md#start", link)
    assert project.outcome("links")[0] == "pass"


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("", "LICENSE is empty"),
        ("Copyright (c) [year] [fullname]", "LICENSE still has [year] or [fullname] in it"),
    ],
)
def test_licence_fails(project, text, message):
    project.write("LICENSE", text)
    assert project.outcome("licence") == ("fail", message)


SOCIAL = "docs/social-preview.png"


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (png(1200, 675), f"{SOCIAL} is 1200x675, not 1280x640"),
        (b"not an image", f"{SOCIAL} is not a readable PNG or JPEG"),
        (png(1280, 640) + b"0" * 1_000_000, f"{SOCIAL} is over GitHub's 1 MB limit"),
    ],
)
def test_social_preview_fails(project, content, message):
    project.write(SOCIAL, content)
    assert project.outcome("social-preview") == ("fail", message)


def test_social_preview_reads_a_jpeg(project):
    project.remove(SOCIAL)
    app0 = b"\xff\xe0\x00\x04ab"
    frame = b"\xff\xc0\x00\x11\x08" + (640).to_bytes(2, "big") + (1280).to_bytes(2, "big")
    project.write("social.jpg", b"\xff\xd8" + app0 + frame)
    assert project.outcome("social-preview") == ("pass", "social.jpg is 1280x640")


def test_social_preview_says_when_the_upload_is_missing(project):
    status, message = project.outcome("social-preview", GitHubInfo("", "a/b", ["cli"], False))
    assert status == "pass" and message.endswith("not uploaded in the GitHub settings yet")


def test_topics_are_skipped_when_github_cannot_be_read(project):
    assert project.outcome("topics", GitHubInfo("no gh")) == ("skip", "no gh")
