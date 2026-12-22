"""Turn results into terminal text, Markdown and JSON."""

from launch_anything.model import FAIL, PASS, SKIP, Result


def headline(results: list[Result]) -> str:
    counts = {s: sum(r.status == s for r in results) for s in (PASS, FAIL, SKIP)}
    skipped = f", {counts[SKIP]} skipped" if counts[SKIP] else ""
    return f"{counts[PASS]} of {len(results)} checks passed, {counts[FAIL]} failed{skipped}"


def terminal(name: str, results: list[Result]) -> str:
    width = max(len(r.check) for r in results)
    lines = [f"{r.status.upper()}  {r.check:<{width}}  {r.message}" for r in results]
    return "\n".join([*lines, "", f"{name}: {headline(results)}"])


def markdown(name: str, results: list[Result]) -> str:
    lines = [f"# Launch report: {name}", "", headline(results), ""]
    for status, title in ((FAIL, "To fix"), (SKIP, "Not checked"), (PASS, "Passed")):
        chosen = [r for r in results if r.status == status]
        if not chosen:
            continue
        lines += [f"## {title}", ""]
        for result in chosen:
            lines.append(f"- **{result.check}**: {result.message}")
            if result.fix:
                lines.append(f"  - Fix: {result.fix}")
        lines.append("")
    return "\n".join(lines)


def as_dict(name: str, results: list[Result]) -> dict:
    return {
        "repo": name,
        "passed": sum(r.status == PASS for r in results),
        "failed": sum(r.status == FAIL for r in results),
        "skipped": sum(r.status == SKIP for r in results),
        "checks": [r.as_dict() for r in results],
    }
