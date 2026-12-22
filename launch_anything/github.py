"""Ask GitHub, through the user's own `gh`, for the settings that are not in the files."""

import json
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

GH_TIMEOUT_SECONDS = 20


@dataclass
class GitHubInfo:
    """`problem` says why the settings could not be read. It is empty when they were."""

    problem: str = ""
    name: str = ""
    topics: list[str] = field(default_factory=list)
    has_social_preview: bool = False


def fetch(root: Path) -> GitHubInfo:
    fields = "nameWithOwner,repositoryTopics,usesCustomOpenGraphImage"
    command = ["gh", "repo", "view", "--json", fields]
    try:
        done = subprocess.run(command, cwd=root, capture_output=True, timeout=GH_TIMEOUT_SECONDS)
    except FileNotFoundError:
        return GitHubInfo(problem="the GitHub CLI (gh) is not installed")
    except subprocess.TimeoutExpired:
        return GitHubInfo(problem="GitHub did not answer in time")
    if done.returncode != 0:
        return GitHubInfo(problem="gh could not find this repo on GitHub, or is not signed in")
    data = json.loads(done.stdout)
    topics = [topic["name"] for topic in data["repositoryTopics"] or []]
    return GitHubInfo("", data["nameWithOwner"], topics, data["usesCustomOpenGraphImage"])
