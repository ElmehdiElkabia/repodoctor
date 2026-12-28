"""RepoDoctor Labs: opt-in experimental checks (Feature 15).

Rules every experiment follows:

- It runs only when a project names it in ``labs = [...]``.
- Its results go to ``Report.labs``, never to ``Report.findings`` or
  ``Report.checks``, so it cannot change exit codes or any feature built on
  findings. Its finding codes carry no stability promise.
- It reads files like the stable checks do: bounded, without following
  symlinks, and without running project code or tools.
- A failure inside an experiment marks it skipped without error details and
  never stops the scan.

An experiment graduates by moving into ``repodoctor/checks/`` with stable
codes, a changelog entry, and documentation.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field

from .lab_models import ExperimentResult, LabsReport, LabStatus
from .models import Finding
from .npm_semver import satisfies
from .project import Project, read_file

MAX_FINDINGS = 100


@dataclass(frozen=True)
class Outcome:
    findings: tuple[Finding, ...] = ()
    notes: tuple[str, ...] = ()
    applicable: bool = True


@dataclass(frozen=True)
class Experiment:
    id: str
    title: str
    description: str
    run: Callable[[Project], Outcome] = field(repr=False)


# Lockfile sync --------------------------------------------------------------

_LOCK_LIMIT = 64 * 1024 * 1024
_SECTIONS = (
    "dependencies",
    "devDependencies",
    "optionalDependencies",
    "peerDependencies",
)
_OTHER_LOCKFILES = {
    "yarn.lock": "Yarn",
    "pnpm-lock.yaml": "pnpm",
    "bun.lock": "Bun",
    "bun.lockb": "Bun",
}
_SYNC_ACTION = (
    "Run npm install in a trusted checkout and commit the updated lockfile, "
    "or restore the package.json entry the lockfile expects."
)


def _declared(manifest: object, section: str) -> dict[str, str]:
    if not isinstance(manifest, dict):
        return {}
    entries = manifest.get(section)
    if not isinstance(entries, dict):
        return {}
    return {
        name: spec
        for name, spec in entries.items()
        if isinstance(name, str) and isinstance(spec, str)
    }


def check_lockfile_sync(project: Project) -> Outcome:
    """Compare package.json with the npm lockfile's root package.

    ``npm ci`` refuses to install when they disagree. Only package names are
    reported: version specifiers can embed URLs with credentials.
    """
    if not project.has_file("package.json"):
        return Outcome(
            notes=("No package.json in the scanned directory.",), applicable=False
        )
    lockfile = next(
        (
            name
            for name in ("npm-shrinkwrap.json", "package-lock.json")
            if project.has_entry(name)
        ),
        None,
    )
    others = [name for name in _OTHER_LOCKFILES if project.has_entry(name)]
    findings: list[Finding] = []
    if lockfile and others or len({_OTHER_LOCKFILES[name] for name in others}) > 1:
        present = ([lockfile] if lockfile else []) + others
        findings.append(
            Finding(
                "warning",
                "multiple-lockfiles",
                "Lockfiles for more than one package manager: " + ", ".join(present),
                present[0],
                recommendation=(
                    "Keep the lockfile of the package manager the project documents "
                    "and remove the others, so every contributor installs the same tree."
                ),
            )
        )
    if lockfile is None:
        note = (
            f"Only npm lockfiles are compared so far; {', '.join(others)} was not checked."
            if others
            else "No lockfile found, so installs resolve the newest matching versions."
        )
        return Outcome(tuple(findings), (note,), applicable=bool(findings))
    try:
        lock = json.loads(read_file(project.root / lockfile, limit=_LOCK_LIMIT))
    except FileNotFoundError:
        return Outcome(tuple(findings), (f"{lockfile} disappeared during the scan.",))
    except (OSError, UnicodeError, ValueError, RecursionError):
        findings.append(
            Finding(
                "warning",
                "unreadable-lockfile",
                f"{lockfile} could not be read as JSON",
                lockfile,
                recommendation=(
                    "Use a regular JSON file under 64 MiB. Resolve merge conflict "
                    "markers, then regenerate the lockfile with npm install."
                ),
            )
        )
        return Outcome(tuple(findings))
    version = lock.get("lockfileVersion") if isinstance(lock, dict) else None
    packages = lock.get("packages") if isinstance(lock, dict) else None
    root = packages.get("") if isinstance(packages, dict) else None
    if version not in (2, 3) or not isinstance(root, dict):
        return Outcome(
            tuple(findings),
            (
                (
                    f"{lockfile} uses lockfileVersion {version!r}; only versions 2 and 3 "
                    "(npm 7 and newer) are compared."
                ),
            ),
            applicable=bool(findings),
        )
    # npm ci refuses to install unless every declared dependency has a
    # top-level lockfile entry whose version satisfies the declared range.
    # Optional peers may be absent, and extra entries do not block installs.
    meta = (
        project.node.get("peerDependenciesMeta")
        if isinstance(project.node, dict)
        else None
    )
    optional_peers = {
        name
        for name, options in (meta.items() if isinstance(meta, dict) else ())
        if isinstance(options, dict) and options.get("optional") is True
    }
    declared_names: set[str] = set()
    uncompared = 0
    for section in _SECTIONS:
        for name, spec in sorted(_declared(project.node, section).items()):
            declared_names.add(name)
            if section == "peerDependencies" and name in optional_peers:
                continue
            entry = (
                packages.get(f"node_modules/{name}")
                if isinstance(packages, dict)
                else None
            )
            if not isinstance(entry, dict):
                findings.append(
                    Finding(
                        "error",
                        "not-in-lockfile",
                        f"{name} is in package.json {section} but not in {lockfile}",
                        "package.json",
                        recommendation=_SYNC_ACTION,
                    )
                )
                continue
            version = entry.get("version")
            verdict = (
                satisfies(version, spec)
                if isinstance(version, str) and entry.get("link") is not True
                else None
            )
            if verdict is None:
                uncompared += 1
            elif not verdict:
                findings.append(
                    Finding(
                        "error",
                        "version-not-satisfied",
                        f"{lockfile} locks {name} at {version}, outside its "
                        f"package.json {section} range",
                        "package.json",
                        recommendation=_SYNC_ACTION,
                    )
                )
    stale = {
        name
        for section in _SECTIONS
        for name in _declared(root, section)
        if name not in declared_names
    }
    for name in sorted(stale):
        findings.append(
            Finding(
                "warning",
                "stale-lockfile-entry",
                f"{name} is still listed in {lockfile} but not in package.json",
                lockfile,
                recommendation=(
                    "npm ci still installs, but the lockfile no longer matches the "
                    "manifest. Run npm install in a trusted checkout and commit it."
                ),
            )
        )
    notes = (
        (
            (
                f"{uncompared} declared "
                f"{'dependency uses' if uncompared == 1 else 'dependencies use'} a "
                "dist-tag, alias, link, or non-registry source and "
                f"{'was' if uncompared == 1 else 'were'} not compared."
            ),
        )
        if uncompared
        else ()
    )
    return Outcome(tuple(findings), notes)


EXPERIMENTS: dict[str, Experiment] = {
    experiment.id: experiment
    for experiment in (
        Experiment(
            "lockfile-sync",
            "Lockfile sync",
            "Finds package.json dependencies that disagree with package-lock.json, "
            "which makes npm ci refuse to install, and lockfiles from more than one "
            "package manager.",
            check_lockfile_sync,
        ),
    )
}


def _status(findings: tuple[Finding, ...]) -> LabStatus:
    if any(finding.severity == "error" for finding in findings):
        return "failed"
    return "warning" if findings else "passed"


def run(project: Project) -> LabsReport:
    """Run the experiments a project enables, isolated from the stable report."""
    notices = list(project.lab_notices)
    results: list[ExperimentResult] = []
    for name in project.labs:
        experiment = EXPERIMENTS.get(name)
        if experiment is None:
            notices.append(f"Unknown experiment {name!r} was ignored.")
            continue
        # Experiments must not add to the stable findings, even through
        # Project helpers that record read problems there.
        start = len(project.findings)
        try:
            outcome = experiment.run(project)
        except Exception as error:  # noqa: BLE001 - isolate experimental code
            del project.findings[start:]
            results.append(
                ExperimentResult(
                    experiment.id,
                    experiment.title,
                    "skipped",
                    notes=(
                        (
                            f"The experiment stopped unexpectedly ({type(error).__name__}) "
                            "and was skipped."
                        ),
                    ),
                )
            )
            continue
        stray = tuple(project.findings[start:])
        del project.findings[start:]
        findings = (stray + outcome.findings)[:MAX_FINDINGS]
        notes = outcome.notes
        if len(stray) + len(outcome.findings) > MAX_FINDINGS:
            notes += (f"Only the first {MAX_FINDINGS} results are shown.",)
        status: LabStatus = (
            "skipped" if not outcome.applicable and not findings else _status(findings)
        )
        results.append(
            ExperimentResult(experiment.id, experiment.title, status, findings, notes)
        )
    return LabsReport(project.labs, tuple(results), tuple(notices))
