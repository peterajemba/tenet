"""Trace requirements to tests, in both directions.

Usage, from the repository root:

    python tools/trace_check.py REQUIREMENTS_FILE TESTS_DIR [--run] [--strict] [--strict-orphans]

REQUIREMENTS_FILE is a Markdown file. Each requirement starts a line with its
ID, written as "R8:", "- R8:", "| R8 |" or "ID: R8". IDs are a capital R and
a number, with an optional letter: R8, R12, R5a.

TESTS_DIR holds unittest files named test_*.py. A test serves a requirement
when its name holds the ID (test_r8_locks or test_R8_locks) or its docstring
has a line "Covers: R8" or "Covers: R8, R9".

With --run, the tests are run and each one's result is shown.

The report lists:
- each requirement with its tests,
- requirements with no test (not verified),
- tests with no requirement (behavior nobody asked for, or a missing requirement).

Exit codes, for use in a build or CI run:
- 0 by default, whatever the report says.
- With --strict: 1 if a requirement has no test, a test names an ID that isn't
  in the requirement file, or (with --run) a test fails.
- With --strict-orphans as well: 1 also if a test serves no requirement.

It can't tell whether a test checks all of a requirement, such as its numbers.
That part of the audit is yours.
"""
import ast
import os
import re
import sys
import unittest

REQ_LINE = re.compile(r"^\s*(?:[-*]\s*|\|\s*|ID:\s*)?(R\d+[a-z]?)\b\s*[:|]?", re.IGNORECASE)
ID_IN_NAME = re.compile(r"(?:^|_)(r\d+[a-z]?)(?=_|$)", re.IGNORECASE)
COVERS = re.compile(r"Covers:\s*([R0-9a-z,\s]+)", re.IGNORECASE)


def norm(req_id):
    return "R" + req_id[1:].lower()


def read_requirements(path):
    ids = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            m = REQ_LINE.match(line)
            if m and norm(m.group(1)) not in ids:
                ids.append(norm(m.group(1)))
    return ids


def read_tests(tests_dir):
    tests = {}
    for name in sorted(os.listdir(tests_dir)):
        if not (name.startswith("test") and name.endswith(".py")):
            continue
        with open(os.path.join(tests_dir, name), encoding="utf-8") as f:
            tree = ast.parse(f.read())
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name.startswith("test"):
                ids = {norm(m) for m in ID_IN_NAME.findall(node.name)}
                doc = ast.get_docstring(node) or ""
                for m in COVERS.findall(doc):
                    ids |= {norm(x.strip()) for x in m.split(",") if re.fullmatch(r"R\d+[a-z]?", x.strip(), re.I)}
                tests[node.name] = sorted(ids)
    return tests


def run_tests(tests_dir):
    suite = unittest.defaultTestLoader.discover(tests_dir, top_level_dir=tests_dir)
    status = {}

    def walk(s):
        for t in s:
            if isinstance(t, unittest.TestSuite):
                walk(t)
            elif hasattr(t, "_testMethodName"):
                status[t._testMethodName] = "pass"

    walk(suite)  # list the tests before running; a run empties the suite
    result = unittest.TestResult()
    suite.run(result)
    for t, _ in result.failures + result.errors:
        if hasattr(t, "_testMethodName"):
            status[t._testMethodName] = "FAIL"
    return status


def main(argv):
    if len(argv) < 3:
        print(__doc__)
        return 2
    req_file, tests_dir = argv[1], argv[2]
    sys.path.insert(0, os.path.abspath(tests_dir))
    reqs = read_requirements(req_file)
    tests = read_tests(tests_dir)
    status = run_tests(tests_dir) if "--run" in argv else {}

    print("Requirement -> tests")
    for r in reqs:
        served = [t for t, ids in tests.items() if r in ids]
        shown = ", ".join(t + (" [" + status.get(t, "?") + "]" if status else "") for t in served)
        print("  {:6} {}".format(r, shown or "-- no test --"))

    untested = [r for r in reqs if not any(r in ids for ids in tests.values())]
    orphans = [t for t, ids in tests.items() if not ids or not set(ids) & set(reqs)]
    unknown = sorted({i for ids in tests.values() for i in ids} - set(reqs))

    print("\nRequirements with no test:", ", ".join(untested) or "none")
    print("Tests with no requirement:", ", ".join(orphans) or "none")
    if unknown:
        print("Tests name IDs that aren't in the requirement file:", ", ".join(unknown))
    failed = [t for t, s in status.items() if s == "FAIL"]
    if status:
        print("Failing tests:", ", ".join(failed) or "none")

    if "--strict" in argv or "--strict-orphans" in argv:
        problems = bool(untested or unknown or failed)
        if "--strict-orphans" in argv:
            problems = problems or bool(orphans)
        print("\nStrict check:", "FAILED" if problems else "passed")
        return 1 if problems else 0
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
