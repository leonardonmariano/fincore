"""Fail when a pytest JUnit report has skipped tests or no browser tests.

The browser tests skip themselves when Playwright is missing. In CI that
would hide an incomplete environment, so any skip fails the build.

Usage: python .github/scripts/check_no_skipped.py pytest-report.xml
"""

import sys
import xml.etree.ElementTree as ElementTree

from pathlib import Path


BROWSER_MODULE = "test_interface_browser"


def problems(report: Path) -> list[str]:
    if not report.is_file():
        return [f"JUnit report not found: {report}"]

    found = []
    browser_tests = 0

    for case in ElementTree.parse(report).getroot().iter("testcase"):
        name = f"{case.get('classname')}::{case.get('name')}"

        for child in case:
            if child.tag == "skipped":
                found.append(f"skipped: {name} ({child.get('message')})")

        if BROWSER_MODULE in (case.get("classname") or "") and not any(
            child.tag == "skipped" for child in case
        ):
            browser_tests += 1

    if browser_tests == 0:
        found.append(f"no test from {BROWSER_MODULE} ran")

    return found


def main(arguments: list[str]) -> int:
    if len(arguments) != 1:
        print(__doc__)
        return 2

    found = problems(Path(arguments[0]))

    for problem in found:
        print(problem)

    if not found:
        print("No skipped tests; browser tests ran.")

    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
