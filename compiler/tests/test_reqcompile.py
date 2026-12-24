"""Tests for the compiler's first step: requirements to acceptance tests.

Run from the repository root:

    python -m unittest discover -s compiler/tests -v
"""
import io
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
COMPILER = os.path.dirname(HERE)
ROOT = os.path.dirname(COMPILER)
EXAMPLES = os.path.join(COMPILER, "examples")
GATE = os.path.join(EXAMPLES, "gate_robot.tenet")
sys.path.insert(0, COMPILER)

import reqcompile  # noqa: E402


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def run_tests(directory):
    return subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", directory,
                           "-p", "test_*.py"], capture_output=True, text=True)


class ReadingRequirements(unittest.TestCase):

    def test_event(self):
        self.assertEqual(reqcompile.clauses("WHEN the Gate is opened, the Robot shall Stop."),
                         [("when", "the Gate is opened"), ("then", "the Robot shall Stop")])

    def test_unwanted_drops_then(self):
        self.assertEqual(reqcompile.clauses("IF the Gate jams, THEN the Robot shall Stop."),
                         [("when", "the Gate jams"), ("then", "the Robot shall Stop")])

    def test_state_and_optional_are_givens(self):
        steps = reqcompile.clauses("WHILE the Gate is open, WHERE a Horn is fitted, "
                                   "WHEN a person enters, the Robot shall sound the Horn.")
        self.assertEqual([k for k, _ in steps], ["given", "given", "when", "then"])

    def test_always(self):
        self.assertEqual(reqcompile.clauses("The Robot shall carry one Shelf."),
                         [("then", "The Robot shall carry one Shelf")])

    def test_numbers_become_arguments_so_steps_are_shared(self):
        a = reqcompile.step_call("when", "no Heartbeat for 3 seconds")
        b = reqcompile.step_call("when", "no Heartbeat for 5 seconds")
        self.assertEqual(a[0], b[0])
        self.assertEqual((a[1], b[1]), (["3"], ["5"]))

    def test_open_value_in_text_keeps_its_number(self):
        name, args, _ = reqcompile.step_call("then", "the Robot shall beep within 1 second")
        self.assertEqual((name, args), ("then_the_robot_shall_beep_within_n_second", ["1"]))


class Compiling(unittest.TestCase):

    def setUp(self):
        self.build = reqcompile.compile_text(read(GATE), GATE)

    def test_counts(self):
        req = [t for t in self.build.tests if t[0] == "Requirements"]
        table = [t for t in self.build.tests if t[0] == "StateTable"]
        self.assertEqual((len(req), len(table), len(self.build.steps)), (5, 6, 11))

    def test_every_test_names_its_requirements(self):
        code = self.build.tests_py()
        for rid in ("R1", "R8", "R12", "R14", "R20"):
            self.assertIn(f"def test_{rid}_", code)
            self.assertIn(f"Covers: {rid}", code)

    def test_generated_code_is_valid_python(self):
        compile(self.build.tests_py(), "test_gate_robot.py", "exec")
        compile(self.build.steps_py(), "steps_gate_robot.py", "exec")

    def test_same_input_same_output(self):
        again = reqcompile.compile_text(read(GATE), GATE)
        self.assertEqual(self.build.tests_py(), again.tests_py())
        self.assertEqual(self.build.feature(), again.feature())

    def test_header_records_the_source_hash(self):
        changed = reqcompile.compile_text(read(GATE).replace("1.5 metres", "1.2 metres"), GATE)
        self.assertNotEqual(self.build.digest, changed.digest)
        self.assertIn(self.build.digest, self.build.tests_py())

    def test_feature_has_scenarios_and_the_state_table(self):
        feature = self.build.feature()
        self.assertIn("Scenario: R12 WHEN the Gate is opened", feature)
        self.assertIn("    Given the Gate is open", feature)
        self.assertEqual(feature.count("      | Moving |") + feature.count("      | Stopped |"), 6)

    def test_trace_lists_cells_no_requirement_names(self):
        self.assertIn("- test_table_moving_resume_pressed", self.build.trace_md())

    def test_open_values_compile_to_failing_tests(self):
        robot = os.path.join(ROOT, "notation", "examples", "robot.tenet")
        code = reqcompile.compile_text(read(robot), robot).tests_py()
        self.assertIn("Not settled: [1] in Text", code)
        self.assertIn("Not settled: [stop or don't stop] in Measures", code)


class Writing(unittest.TestCase):

    def test_fresh_build_fails_until_steps_are_written(self):
        with tempfile.TemporaryDirectory() as tmp:
            reqcompile.write(reqcompile.compile_text(read(GATE), GATE), tmp)
            result = run_tests(tmp)
        self.assertIn("Ran 11 tests", result.stderr)
        self.assertIn("NotImplementedError", result.stderr)

    def test_steps_file_is_never_rewritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            steps = os.path.join(tmp, "steps_gate_robot.py")
            mine = 'class World:\n    pass\n\n\ndef when_the_gate_is_opened(world):\n    return "mine"\n'
            with open(steps, "w", encoding="utf-8") as f:
                f.write(mine)
            reqcompile.write(reqcompile.compile_text(read(GATE), GATE), tmp)
            after = read(steps)
            reqcompile.write(reqcompile.compile_text(read(GATE), GATE), tmp)
            twice = read(steps)
        self.assertTrue(after.startswith(mine))
        self.assertEqual(after.count("def when_the_gate_is_opened"), 1)
        self.assertIn("def then_the_robot_shall_stop", after)
        self.assertEqual(after, twice)

    def test_refuses_a_set_with_errors_unless_forced(self):
        flawed = os.path.join(ROOT, "notation", "examples", "robot_flawed.tenet")
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "build")
            with redirect_stdout(io.StringIO()) as printed:
                code = reqcompile.main([flawed, "--out", out])
            self.assertEqual(code, 1)
            self.assertIn("Not compiled", printed.getvalue())
            self.assertFalse(os.path.exists(out))
            with redirect_stdout(io.StringIO()):
                forced = reqcompile.main([flawed, "--out", out, "--force"])
            self.assertEqual(forced, 0)
            self.assertTrue(os.path.exists(os.path.join(out, "test_robot_flawed.py")))


class EndToEnd(unittest.TestCase):

    def test_example_build_passes_against_the_invented_robot(self):
        result = run_tests(os.path.join(EXAMPLES, "build"))
        self.assertIn("Ran 11 tests", result.stderr)
        self.assertIn("OK", result.stderr)

    def test_example_build_is_current(self):
        build = reqcompile.compile_text(read(GATE), GATE)
        self.assertEqual(read(os.path.join(EXAMPLES, "build", "test_gate_robot.py")), build.tests_py())

    def test_trace_tool_finds_a_test_for_every_requirement(self):
        result = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "trace_check.py"),
                                 GATE, os.path.join(EXAMPLES, "build"), "--run"],
                                capture_output=True, text=True)
        self.assertIn("Requirements with no test: none", result.stdout)
        self.assertNotIn("[FAIL]", result.stdout)


# ---------------------------------------------------------------- 0.2 priorities

GUARDS = os.path.join(ROOT, "notation", "examples", "robot_guards_settled.tenet")


class Priorities(unittest.TestCase):

    def build(self, text=None):
        return reqcompile.compile_text(text if text is not None else read(GUARDS), GUARDS)

    def test_each_deciding_priority_becomes_a_test(self):
        names = [t[1] for t in self.build().tests if t[0] == "Priorities"]
        self.assertEqual(names, ["test_R12_R20_priority_moving_gate_opens_over_battery_low",
                                 "test_R12_R20_priority_docking_gate_opens_over_battery_low"])

    def test_priority_test_sets_both_events_and_checks_the_winner(self):
        code = self.build().tests_py()
        self.assertIn("steps.when_events(world, ['Gate opens', 'Battery low'])", code)
        self.assertIn("steps.then_state(world, 'Stopped')", code)
        self.assertIn("class Priorities(unittest.TestCase):", code)
        compile(code, "test_robot_guards_settled.py", "exec")

    def test_priority_needs_a_step_and_shows_in_the_feature(self):
        build = self.build()
        self.assertIn("when_events", build.steps)
        self.assertIn("Scenario Outline: Priorities", build.feature())
        self.assertIn("| Moving | Gate opens | Battery low | Stopped | R12, R20 |", build.feature())

    def test_priority_tests_trace_to_both_requirements(self):
        trace = self.build().trace_md()
        self.assertIn("test_R12_R20_priority_moving_gate_opens_over_battery_low", trace)

    def test_priority_that_decides_nothing_is_skipped(self):
        text = read(GUARDS).replace("  Moving | Battery low | Docking | R20", "  Moving | Battery low | Stopped | R20")
        names = [t[1] for t in self.build(text).tests if t[0] == "Priorities"]
        self.assertNotIn("test_R12_R20_priority_moving_gate_opens_over_battery_low", names)

    def test_events_that_cannot_happen_together_are_skipped(self):
        text = read(GUARDS).replace("  Battery low: battery_low\n", "  Battery low: battery_low and not gate_open\n")
        self.assertEqual([t for t in self.build(text).tests if t[0] == "Priorities"], [])

    def test_events_an_input_rule_keeps_apart_are_skipped(self):
        text = read(GUARDS).replace("\nGuards:", "\nInput rules:\n  not (gate_open and battery_low)\n\nGuards:")
        self.assertEqual([t for t in self.build(text).tests if t[0] == "Priorities"], [])

    def test_a_set_without_priorities_compiles_as_before(self):
        self.assertEqual([t for t in reqcompile.compile_text(read(GATE), GATE).tests
                          if t[0] == "Priorities"], [])

    def test_a_clash_without_a_priority_is_not_compiled(self):
        raw = os.path.join(ROOT, "notation", "examples", "robot_guards.tenet")
        with tempfile.TemporaryDirectory() as tmp:
            result = subprocess.run([sys.executable, os.path.join(COMPILER, "reqcompile.py"), raw,
                                     "--out", tmp], capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        self.assertIn("N17 error", result.stdout)


if __name__ == "__main__":
    unittest.main()
