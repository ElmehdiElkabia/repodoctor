"""Strict npm semver range matching, as node-semver does it without options.

Used by the lockfile sync experiment to decide whether a locked version
satisfies a package.json range. Anything that does not parse as a strict
range (dist-tags, URLs, aliases, loose versions) returns ``None`` so callers
can report it as not compared instead of guessing.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_NUMBER = r"0|[1-9]\d*"
_IDENTIFIER = r"(?:0|[1-9]\d*|\d*[A-Za-z-][0-9A-Za-z-]*)"
_PRERELEASE = rf"(?:-({_IDENTIFIER}(?:\.{_IDENTIFIER})*))?"
_BUILD = r"(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?"
_VERSION = re.compile(rf"v?({_NUMBER})\.({_NUMBER})\.({_NUMBER}){_PRERELEASE}{_BUILD}")
_PART = rf"{_NUMBER}|[xX*]"
_PARTIAL = re.compile(
    rf"v?({_PART})(?:\.({_PART})(?:\.({_PART}){_PRERELEASE}{_BUILD})?)?"
)
_COMPARATOR = re.compile(r"(<=|>=|<|>|=|~>|~|\^)?(.*)")
_HYPHEN = re.compile(r"^(\S+)\s+-\s+(\S+)$")
_MAX = 2**53 - 1


@dataclass(frozen=True, order=False)
class Version:
    major: int
    minor: int
    patch: int
    prerelease: tuple[int | str, ...] = ()

    def _key(self) -> tuple[int, int, int]:
        return (self.major, self.minor, self.patch)

    def compare(self, other: Version) -> int:
        if self._key() != other._key():
            return -1 if self._key() < other._key() else 1
        if not self.prerelease or not other.prerelease:
            return (not self.prerelease) - (not other.prerelease)
        for left, right in zip(self.prerelease, other.prerelease, strict=False):
            if left == right:
                continue
            if isinstance(left, int) and isinstance(right, int):
                return -1 if left < right else 1
            if isinstance(left, int):
                return -1
            if isinstance(right, int):
                return 1
            return -1 if left < right else 1
        return (len(self.prerelease) > len(other.prerelease)) - (
            len(self.prerelease) < len(other.prerelease)
        )


def _identifiers(text: str | None) -> tuple[int | str, ...]:
    if not text:
        return ()
    return tuple(int(part) if part.isdigit() else part for part in text.split("."))


def parse_version(text: str) -> Version | None:
    match = _VERSION.fullmatch(text.strip())
    if match is None:
        return None
    major, minor, patch = (int(match.group(index)) for index in (1, 2, 3))
    if max(major, minor, patch) > _MAX:
        return None
    return Version(major, minor, patch, _identifiers(match.group(4)))


# A comparator is (operator, version); operator "" means any version.
Comparator = tuple[str, Version]
_ANY: Comparator = ("", Version(0, 0, 0))
_NONE: Comparator = ("<", Version(0, 0, 0, (0,)))


def _wild(part: str | None) -> bool:
    return part is None or part in ("x", "X", "*")


def _partial(text: str) -> re.Match[str] | None:
    """Match a partial version, refusing numbers or prereleases after a wildcard.

    node-semver accepts some of those forms only after ^, ~, or in hyphen
    ranges, and rejects them elsewhere. Real manifests do not use them, so
    they are left uncompared rather than matched inconsistently.
    """
    match = _PARTIAL.fullmatch(text)
    if match is None:
        return None
    major, minor, patch, pre = match.groups()
    parts = (major, minor, patch)
    for index, part in enumerate(parts):
        if _wild(part) and any(not _wild(later) for later in parts[index + 1 :]):
            return None
    if pre is not None and any(_wild(part) for part in parts):
        return None
    return match


def _expand(operator: str, text: str) -> list[Comparator] | None:
    """Desugar one comparator into primitive ones, following node-semver."""
    if text in ("", "*", "x", "X"):
        return [_NONE] if operator in ("<", ">") else [_ANY]
    match = _partial(text)
    if match is None:
        return None
    raw_major, raw_minor, raw_patch, raw_pre = match.groups()
    if any(
        not _wild(part) and int(part) > _MAX
        for part in (raw_major, raw_minor, raw_patch)
    ):
        return None
    pre = _identifiers(raw_pre)
    if _wild(raw_major):
        return [_NONE] if operator in ("<", ">") else [_ANY]
    major = int(raw_major)
    minor = 0 if _wild(raw_minor) else int(str(raw_minor))
    patch = 0 if _wild(raw_patch) else int(str(raw_patch))
    floor = Version(major, minor, patch, pre)

    def below(major: int, minor: int, patch: int) -> Comparator:
        return ("<", Version(major, minor, patch, (0,)))

    if operator == "^":
        if _wild(raw_minor):
            return [(">=", floor), below(major + 1, 0, 0)]
        if _wild(raw_patch):
            ceiling = (
                below(major, minor + 1, 0) if major == 0 else below(major + 1, 0, 0)
            )
            return [(">=", floor), ceiling]
        if major == 0:
            if minor == 0:
                return [(">=", floor), below(0, 0, patch + 1)]
            return [(">=", floor), below(0, minor + 1, 0)]
        return [(">=", floor), below(major + 1, 0, 0)]
    if operator in ("~", "~>"):
        if _wild(raw_minor):
            return [(">=", floor), below(major + 1, 0, 0)]
        return [(">=", floor), below(major, minor + 1, 0)]
    if operator == "=":
        operator = ""
    if _wild(raw_minor) or _wild(raw_patch):
        if operator in ("", "="):
            if _wild(raw_minor):
                return [(">=", floor), below(major + 1, 0, 0)]
            return [(">=", floor), below(major, minor + 1, 0)]
        if operator == ">":
            operator = ">="
            if _wild(raw_minor):
                major, minor, patch = major + 1, 0, 0
            else:
                minor, patch = minor + 1, 0
        elif operator == "<=":
            operator = "<"
            if _wild(raw_minor):
                major += 1
            else:
                minor += 1
        return [
            (operator, Version(major, minor, patch, (0,) if operator == "<" else ()))
        ]
    return [(operator or "=", floor)]


def _hyphen(low: str, high: str) -> list[Comparator] | None:
    start = _partial(low)
    end = _partial(high)
    if start is None or end is None:
        return None
    result: list[Comparator] = []
    if not _wild(start.group(1)):
        major = int(start.group(1))
        minor = 0 if _wild(start.group(2)) else int(start.group(2))
        patch = 0 if _wild(start.group(3)) else int(start.group(3))
        result.append(
            (">=", Version(major, minor, patch, _identifiers(start.group(4))))
        )
    if _wild(end.group(1)):
        return result or [_ANY]
    major = int(end.group(1))
    if _wild(end.group(2)):
        result.append(("<", Version(major + 1, 0, 0, (0,))))
    elif _wild(end.group(3)):
        result.append(("<", Version(major, int(end.group(2)) + 1, 0, (0,))))
    else:
        result.append(
            (
                "<=",
                Version(
                    major,
                    int(end.group(2)),
                    int(end.group(3)),
                    _identifiers(end.group(4)),
                ),
            )
        )
    return result


def parse_range(text: str) -> list[list[Comparator]] | None:
    """Parse a range into alternative comparator sets, or None if invalid."""
    if len(text) > 256:
        return None
    sets: list[list[Comparator]] = []
    for alternative in re.split(r"\s*\|\|\s*", text.strip()):
        alternative = alternative.strip()
        hyphen = _HYPHEN.match(alternative)
        if hyphen:
            parsed = _hyphen(*hyphen.groups())
            if parsed is None:
                return None
            sets.append(parsed)
            continue
        alternative = re.sub(r"(<=|>=|<|>|=|~>|~|\^)\s+", r"\1", alternative)
        comparators: list[Comparator] = []
        for token in alternative.split() or ["*"]:
            match = _COMPARATOR.fullmatch(token)
            assert match is not None
            expanded = _expand(match.group(1) or "", match.group(2))
            if expanded is None:
                return None
            comparators.extend(expanded)
        sets.append(comparators)
    # node-semver treats a primitive >=0.0.0 as "any", drops impossible
    # alternatives, and collapses the range to "*" when one alternative is "*".
    sets = [
        [
            _ANY if comparator == (">=", Version(0, 0, 0)) else comparator
            for comparator in group
        ]
        for group in sets
    ]
    if len(sets) > 1:
        possible = [group for group in sets if group[0] != _NONE]
        sets = possible or sets[:1]
        if len(sets) > 1 and any(group == [_ANY] for group in sets):
            sets = [[_ANY]]
    return sets


def _test(version: Version, comparator: Comparator) -> bool:
    operator, bound = comparator
    if comparator == _ANY:
        return True
    order = version.compare(bound)
    return {
        "=": order == 0,
        ">": order > 0,
        ">=": order >= 0,
        "<": order < 0,
        "<=": order <= 0,
    }[operator]


def satisfies(version_text: str, range_text: str) -> bool | None:
    """Whether a version satisfies a range; None when either does not parse."""
    version = parse_version(version_text)
    sets = parse_range(range_text)
    if version is None or sets is None:
        return None
    for comparators in sets:
        if not all(_test(version, comparator) for comparator in comparators):
            continue
        if not version.prerelease:
            return True
        # A prerelease only matches a set naming a prerelease of the same version.
        if any(
            comparator != _ANY
            and comparator[1].prerelease
            and comparator[1]._key() == version._key()
            for comparator in comparators
        ):
            return True
    return False
