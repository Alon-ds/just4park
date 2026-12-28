"""Validate JUnit reports; only explicitly named baseline skips may be deferred."""

import argparse
from pathlib import Path
from xml.etree import ElementTree


def verify_report(
    path: Path, minimum_tests: int, *, allowed_skips: frozenset[str] = frozenset()
) -> int:
    """Return passed count; reject missing, unexpected skipped, or failed cases."""
    root = ElementTree.parse(path).getroot()
    cases = root.findall(".//testcase")
    if len(cases) < minimum_tests:
        raise ValueError(f"Expected at least {minimum_tests} tests; collected {len(cases)}")
    seen: set[str] = set()
    deferred: list[str] = []
    problems: list[str] = []
    passed = 0
    for case in cases:
        key = f"{case.attrib.get('classname', '')}::{case.attrib.get('name', '')}"
        if key in seen:
            problems.append(f"{key}: duplicate testcase")
        seen.add(key)
        outcomes = [child.tag for child in case if child.tag in {"skipped", "failure", "error"}]
        if not outcomes:
            passed += 1
        elif outcomes == ["skipped"] and key in allowed_skips:
            deferred.append(key)
        else:
            problems.append(f"{key}: {', '.join(outcomes)}")
    for missing in sorted(allowed_skips - seen):
        problems.append(f"{missing}: expected integration case missing from report")
    if problems:
        raise ValueError("Integration suite is not fully executed:\n" + "\n".join(problems))
    if deferred:
        print("DEFERRED (not passed; require separate integration evidence):")
        for key in sorted(deferred):
            print(f"  {key}")
    return passed


def main() -> None:
    """Command-line entry: check a JUnit report. It needs at least the given number of tests, no
    failure, and no skipped test other than the explicitly allowed ones.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--minimum-tests", type=int, required=True)
    parser.add_argument("--allow-skip", action="append", default=[])
    args = parser.parse_args()
    if args.minimum_tests < 1:
        parser.error("--minimum-tests must be positive")
    passed = verify_report(
        args.report, args.minimum_tests, allowed_skips=frozenset(args.allow_skip)
    )
    print(f"Verified {passed} passed tests; deferred cases do not count as passes")


if __name__ == "__main__":
    main()
