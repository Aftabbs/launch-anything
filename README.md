# Launch Anything

Point it at a repo and get a list of what is missing before you launch.

![Terminal recording: a repo passes 5 of 9 checks, gets a social preview image drawn, then passes 6 of 9](docs/demo.gif)

The recording is a real run on [one of my own repos](https://github.com/Aftabbs/Book-Writing-AI-Agent),
made with the `gif` command from [docs/demo.txt](docs/demo.txt).

## Install

Not on PyPI yet, so install it from GitHub:

    pipx install git+https://github.com/Aftabbs/launch-anything

Python 3.10 or newer. The one runtime dependency on 3.11 and up is Pillow, for the images.

## Use

    launch-anything check path/to/repo

You get one line per check, and `launch-anything.report.md` with a fix for each failure.

| Option | What it does |
|---|---|
| `--out DIR` | Write the report here (default: current folder) |
| `--json` | Print JSON for scripts and agents |
| `--strict` | Exit 1 if any check fails |
| `--offline` | Do not ask GitHub for topics and the social preview setting |

Exit codes: `0` done, `1` a check failed (only with `--strict`), `2` bad arguments or no such folder.

## Social preview

    launch-anything preview path/to/repo

Draws `docs/social-preview.png` (1280x640) from the README: the title, the first sentence and the
install command. It does not invent text. If the README has no opening sentence, it stops and asks
for `--tagline`. `--screenshot FILE` puts an image on the right. GitHub has no API for the social
preview, so you upload the file yourself in the repo settings.

## Terminal GIF

    launch-anything gif demo.txt path/to/repo

`demo.txt` holds one command per line. The commands **really run**, in the repo folder, so only use
a script you wrote or have read. Their output is drawn as a terminal session and saved to
`docs/demo.gif`. It is not a screen capture: colours and progress animations are dropped. Your home
folder path is shown as `~`, and no GIF is written if the output holds a known API key format.

Neither command replaces an existing file unless you pass `--force`.

## What it checks

| Check | It fails when |
|---|---|
| `promise` | no short sentence under the title says what the project does |
| `install` | no code block has an install command, the command has a placeholder in it, or it installs a package with another name than your manifest |
| `demo` | the README has no screenshot, GIF or recording, or the file is not in the repo |
| `example` | no code block uses the project, or it runs a script or npm script that is not in the repo |
| `links` | a relative link or image does not match a file, letter case included |
| `licence` | the file is missing, empty, or still says `[year]` |
| `social-preview` | there is no 1280x640 image under 1 MB |
| `topics` | the GitHub repo has none |
| `secrets` | a file holds a string in the format of a known API key, or a `.env` file is not ignored |

In a git repo it looks only at files that are, or would be, committed. An image that works on
your machine but is ignored by git fails, because it will be broken on GitHub.

Topics are read through the [GitHub CLI](https://cli.github.com). Without it, that check is skipped.

## Limits

- It checks that the install command is there and names the right package. It does not run it.
- Images and videos hosted elsewhere are accepted without opening them.
- The secret scan knows 12 key formats and reads current files, not git history. For history use
  [gitleaks](https://github.com/gitleaks/gitleaks).
- It reads `README.md`. Other formats, such as reStructuredText, count as missing.
- The images use a system font without complex text shaping. `preview` refuses letters the font
  lacks and leaves out such emoji; `gif` draws them as `?`.
- The GIF secret scan cannot know your other private data. Watch the GIF before you publish it.
- Passing means nothing on this list is missing. It does not mean the project is good.

## Develop

    pip install -e ".[dev]"
    pytest

## Licence

MIT
