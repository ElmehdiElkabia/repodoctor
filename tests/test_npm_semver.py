"""npm semver range matching agrees with node-semver.

Expected verdicts were recorded from node-semver 7.8.6 (``semver.satisfies``
without options). Each string has one digit per entry of VERSIONS; None means
node-semver rejects the range, which RepoDoctor must also leave uncompared.
"""

from __future__ import annotations

import itertools

import pytest

from repodoctor.npm_semver import parse_range, parse_version, satisfies

VERSIONS = [
    "0.0.3",
    "0.0.4",
    "0.2.5",
    "0.3.0",
    "1.2.2",
    "1.2.3",
    "1.2.4-beta.1",
    "1.2.3-beta.3",
    "1.3.0",
    "1.9.9",
    "2.0.0",
    "2.0.0-alpha",
    "2.3.4",
    "2.4.0",
    "3.0.0",
]

CASES = [
    ("^1.2.3", "000001001100000"),
    ("^0.2.3", "001000000000000"),
    ("^0.0.3", "100000000000000"),
    ("^1.2.3-beta.2", "000001011100000"),
    ("^1.x", "000011001100000"),
    ("^0.x", "111100000000000"),
    ("~1.2.3", "000001000000000"),
    ("~1.2", "000011000000000"),
    ("~1", "000011001100000"),
    ("~>1.2", "000011000000000"),
    ("~1.2.3-beta.2", "000001010000000"),
    ("1.2.x", "000011000000000"),
    ("1.x", "000011001100000"),
    ("*", "111111001110111"),
    ("", "111111001110111"),
    ("x", "111111001110111"),
    (">=1.2.3", "000001001110111"),
    (">1.2.3", "000000001110111"),
    ("<2", "111111001100000"),
    ("<=1.2", "111111000000000"),
    (">1", "000000000010111"),
    (">=1.2 <1.3", "000011000000000"),
    ("1.2.3 - 2.3.4", "000001001110100"),
    ("1.2 - 2.3", "000011001110100"),
    ("1.2.3 - 2", "000001001110110"),
    ("^1.2.3 || ^2.0.0", "000001001110110"),
    (">= 1.2.3 < 2", "000001001100000"),
    ("=1.2.3", "000001000000000"),
    ("v1.2.3", "000001000000000"),
    ("1.2.3+build.5", "000001000000000"),
    (">=0.1.0-beta.2 || *", "111111001110111"),
    ("0 - 0.0.0-beta.2", "000000000000000"),
    ("latest", None),
    ("github:a/b", None),
    ("file:../x", None),
    ("npm:a@1", None),
    ("1.2.3beta", None),
    ("01.2.3", None),
]


@pytest.mark.parametrize(("range_text", "expected"), CASES)
def test_matches_node_semver(range_text: str, expected: str | None) -> None:
    if expected is None:
        assert parse_range(range_text) is None
        return
    actual = "".join(
        "1" if satisfies(version, range_text) else "0" for version in VERSIONS
    )
    assert actual == expected


def test_wildcard_followed_by_number_is_left_uncompared() -> None:
    # node-semver accepts these after ^ or ~ but rejects them alone.
    for text in ("1.x.2", ">1.x.2", "^1.x.2", "1.x.2 - 2", "1.x.2-beta"):
        assert parse_range(text) is None


def test_versions_parse_strictly() -> None:
    assert parse_version("1.2.3-rc.1+build") is not None
    for text in ("1.2", "01.2.3", "1.2.3-01", "1.2.3.4", "", "9" * 40 + ".0.0"):
        assert parse_version(text) is None
    assert satisfies("not-a-version", "^1.0.0") is None


def test_prerelease_ordering() -> None:
    order = [
        "1.0.0-alpha",
        "1.0.0-alpha.1",
        "1.0.0-alpha.beta",
        "1.0.0-beta",
        "1.0.0-beta.2",
        "1.0.0-beta.11",
        "1.0.0-rc.1",
        "1.0.0",
    ]
    parsed = [parse_version(text) for text in order]
    assert all(version is not None for version in parsed)
    for left, right in itertools.pairwise(parsed):
        assert left is not None and right is not None
        assert left.compare(right) < 0 and right.compare(left) > 0


def test_long_ranges_are_refused() -> None:
    assert parse_range("^1.0.0 " * 60) is None
