"""Example RepoDoctor plugin: require a CODEOWNERS file with at least one rule."""

from collections.abc import Iterator

from repodoctor.plugins import CheckContext, Finding, Plugin

LOCATIONS = (".github/CODEOWNERS", "CODEOWNERS", "docs/CODEOWNERS")


def check(context: CheckContext) -> Iterator[Finding]:
    severity = "error" if context.settings.get("severity") == "error" else "warning"
    for location in LOCATIONS:
        text = context.read_text(location)
        if text is None:
            continue
        rules = [
            line
            for line in text.splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        ]
        if not rules:
            yield Finding(
                severity,
                "empty-codeowners",
                "CODEOWNERS has no ownership rules",
                location,
                recommendation="Add at least one pattern followed by an owner, such as '* @org/team'.",
            )
        return
    yield Finding(
        severity,
        "missing-codeowners",
        "No CODEOWNERS file found",
        ".",
        recommendation="Add .github/CODEOWNERS so reviews reach the right owners.",
    )


plugin = Plugin(title="Code owners", check=check)
