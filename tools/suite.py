"""Require the declared test inventory and precise profile-specific coverage."""

import argparse
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


def names(suite):
    for case in suite:
        if isinstance(case, unittest.TestSuite):
            yield from names(case)
        else:
            yield case.id()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", choices=["core", "engineering"])
    args = parser.parse_args()
    suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"))
    inventory = (ROOT / "tools/test-plan.txt").read_text().splitlines()
    expected = {line.split()[1]: line.split()[0] for line in inventory}
    declared = list(names(suite))
    if (
        len(set(declared)) != len(declared)
        or len(inventory) != len(expected)
        or set(expected) != set(declared)
        or set(expected.values()) != {"both", "engineering"}
    ):
        raise SystemExit("Review test inventory " + str(sorted(set(expected) ^ set(declared))))
    outcome = unittest.TextTestRunner(verbosity=2).run(suite)
    skips = {test.id() for test, reason in outcome.skipped}
    allowed = (
        {k for k, v in expected.items() if v == "engineering"} if args.profile == "core" else set()
    )
    if (
        not outcome.wasSuccessful()
        or outcome.expectedFailures
        or outcome.testsRun != len(declared)
        or skips != allowed
        or len(outcome.skipped) != len(allowed)
    ):
        raise SystemExit("Unexpected suite result or skip difference " + str(sorted(skips ^ allowed)))
    print(
        f"{args.profile} verified {outcome.testsRun - len(skips)} passed, {len(skips)} expected skips"
    )


if __name__ == "__main__":
    main()
