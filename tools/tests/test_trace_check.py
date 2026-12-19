import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TOOL = os.path.join(ROOT, "tools", "trace_check.py")

REQS = "ID: R1\nText: x\n\nID: R2\nText: y\n"
TESTS = '''import unittest


class T(unittest.TestCase):
    def test_R1_works(self):
        pass

    def test_extra(self):
        pass
'''


def run(tmp, reqs, *flags):
    req_file = os.path.join(tmp, "set.tenet")
    with open(req_file, "w") as f:
        f.write(reqs)
    return subprocess.run([sys.executable, TOOL, req_file, tmp, *flags],
                          capture_output=True, text=True)


class TraceCheck(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        with open(os.path.join(self.tmp, "test_set.py"), "w") as f:
            f.write(TESTS)

    def test_default_exit_is_zero_with_gaps(self):
        result = run(self.tmp, REQS)
        self.assertEqual(result.returncode, 0)
        self.assertIn("Requirements with no test: R2", result.stdout)

    def test_strict_fails_on_untested_requirement(self):
        self.assertEqual(run(self.tmp, REQS, "--strict").returncode, 1)

    def test_strict_passes_when_every_requirement_has_a_test(self):
        self.assertEqual(run(self.tmp, "ID: R1\nText: x\n", "--strict").returncode, 0)

    def test_strict_orphans_fails_on_test_with_no_requirement(self):
        self.assertEqual(run(self.tmp, "ID: R1\nText: x\n", "--strict-orphans").returncode, 1)

    def test_strict_fails_on_failing_test(self):
        with open(os.path.join(self.tmp, "test_set.py"), "w") as f:
            f.write(TESTS.replace("def test_R1_works(self):\n        pass",
                                  "def test_R1_works(self):\n        self.fail()"))
        self.assertEqual(run(self.tmp, "ID: R1\nText: x\n", "--run", "--strict").returncode, 1)


if __name__ == "__main__":
    unittest.main()
