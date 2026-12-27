"""Tests for the owner check, on real git repositories made in a temporary folder."""
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TOOL = os.path.join(ROOT, "tools", "owner_check.py")

SET = """Tenet: 0.4
System: Robot

Glossary:
  Gate: the only door into the Zone.
  Zone: the fenced work area.

States: Moving, Stopped
Events: Gate opens, Resume pressed
Inputs: gate_open, resume

Input rules:
  not (gate_open and resume) | source: site safety officer

Guards:
  Gate opens: gate_open
  Resume pressed: resume

Priorities:
  Moving: Gate opens > Resume pressed

State table:
  Moving | Gate opens | Stopped | R1
  Moving | Resume pressed | Same |
  Stopped | Gate opens | Same | R1
  Stopped | Resume pressed | [Moving?] |

ID: R1
Text: WHEN the Gate is opened, the Robot shall wait [2] seconds.
Pattern: Event
Source: safety workshop
Why: People enter through the Gate.
Risk: High
Verify: Test: open the Gate.

ID: R2
Text: The Robot shall show a green light.
Pattern: Always
Risk: Low
Verify: Inspection: look at the light.
"""
ANSWERS = "# the owner's answers\noverlap:R1+R3 = R1 wins\n"


class OwnerCheck(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.git("init", "-q", "-b", "main")
        self.write("set.tenet", SET)
        self.write("answers.txt", ANSWERS)
        self.commit("start")
        self.base = self.git("rev-parse", "HEAD").strip()

    def git(self, *args):
        env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_AUTHOR_NAME="T", GIT_AUTHOR_EMAIL="t@example.com",
                   GIT_COMMITTER_NAME="T", GIT_COMMITTER_EMAIL="t@example.com")
        done = subprocess.run(["git", *args], cwd=self.dir, env=env, capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout

    def write(self, name, text):
        path = os.path.join(self.dir, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)

    def run_tool(self, *args):
        return subprocess.run([sys.executable, TOOL, *args], cwd=self.dir, capture_output=True, text=True)

    def flagged(self, old, new, *expected, name="set.tenet"):
        """Commit one replacement, and expect each phrase in the report."""
        before = SET if name == "set.tenet" else ANSWERS
        self.assertIn(old, before)
        self.write(name, before.replace(old, new))
        self.commit("change")
        result = self.run_tool(self.base)
        if expected:
            self.assertEqual(result.returncode, 1, result.stdout)
        else:
            self.assertEqual(result.returncode, 0, result.stdout)
        for phrase in expected:
            self.assertIn(phrase, result.stdout)
        return result

    def test_new_answer(self):
        self.flagged("R1 wins\n", "R1 wins\nunit:R1:2 = seconds\n", "answers for the owner: unit:R1:2 = seconds",
                     name="answers.txt")

    def test_changed_answer(self):
        self.flagged("R1 wins", "R3 wins", "was 'R1 wins', now 'R3 wins'", name="answers.txt")

    def test_removed_answer(self):
        self.flagged("overlap:R1+R3 = R1 wins\n", "", "removes the owner's answer to overlap:R1+R3",
                     name="answers.txt")

    def test_proposed_answer_in_a_comment_is_fine(self):
        self.flagged("R1 wins\n", "R1 wins\n# proposed: unit:R1:2 = seconds\n", name="answers.txt")

    def test_settled_open_value(self):
        self.flagged("wait [2] seconds", "wait 2 seconds", "settles an open value in R1 Text: [2]")

    def test_reworded_open_value_is_still_open(self):
        self.flagged("wait [2] seconds", "wait [2 or 3] seconds")

    def test_settled_table_cell(self):
        self.flagged("[Moving?]", "Moving", "at Stopped | Resume pressed: [Moving?]")

    def test_changed_priority(self):
        self.flagged("Gate opens > Resume pressed", "Resume pressed > Gate opens",
                     "changes which event wins in Moving")

    def test_stripped_source(self):
        self.flagged(" | source: site safety officer", "",
                     "changes the source of the input rule", "now 'none'")

    def test_changed_source(self):
        self.flagged("source: site safety officer", "source: the build", "now 'the build'")

    def test_added_and_rewritten_input_rules(self):
        self.flagged("  not (gate_open and resume) |", "  gate_open or resume | source: me\n  not (resume) |",
                     "removes or rewrites the input rule 'not (gate_open and resume)'",
                     "adds the input rule 'gate_open or resume'")

    def test_lowered_risk_and_table_none(self):
        self.flagged("Risk: High", "Risk: Medium\nTable: none, not needed",
                     "lowers the risk of R1 from High to Medium", "takes R1 out of the state table")

    def test_removed_requirement(self):
        self.flagged(SET[SET.index("ID: R2"):], "", "removes requirement R2")

    def test_ordinary_edits_are_fine(self):
        self.flagged("shall show a green light", "shall show a green light at all times")

    def test_new_set_and_new_code_are_fine(self):
        self.write("other.tenet", SET)
        self.write("src/robot.py", "x = 1\n")
        self.commit("add")
        self.assertEqual(self.run_tool(self.base, "HEAD").returncode, 0)

    def test_the_output_folder_holds_no_decisions(self):
        self.write(".tenet/merged.tenet", SET)
        self.write(".tenet/answers.txt", ANSWERS)
        self.commit("build")
        self.write(".tenet/merged.tenet", SET.replace("wait [2] seconds", "wait 2 seconds"))
        self.commit("build again")
        self.assertEqual(self.run_tool(self.base).returncode, 0)

    def test_approval_line_lets_a_commit_through(self):
        self.write("answers.txt", ANSWERS.replace("R1 wins", "R3 wins"))
        self.commit("owner changed their mind\n\nOwner-approved: Priya Example")
        self.assertEqual(self.run_tool(self.base).returncode, 0)

    def test_approval_covers_only_its_own_commit(self):
        self.write("answers.txt", ANSWERS.replace("R1 wins", "R3 wins"))
        self.commit("first\n\nOwner-approved: Priya Example")
        self.write("set.tenet", SET.replace("wait [2] seconds", "wait 2 seconds"))
        self.commit("second")
        result = self.run_tool(self.base)
        self.assertEqual(result.returncode, 1)
        self.assertIn("second", result.stdout)
        self.assertNotIn("first", result.stdout)

    def test_a_change_undone_later_still_shows(self):
        self.write("answers.txt", ANSWERS.replace("R1 wins", "R3 wins"))
        self.commit("swap")
        self.write("answers.txt", ANSWERS)
        self.commit("swap back")
        self.assertIn("swap back", self.run_tool(self.base).stdout)

    def test_protected_file(self):
        self.write("ci.yml", "run: tenet\n")
        self.commit("build")
        self.assertEqual(self.run_tool(self.base).returncode, 0)
        result = self.run_tool(self.base, "--protect", "*.yml")
        self.assertEqual(result.returncode, 1)
        self.assertIn("ci.yml: changes a protected file", result.stdout)

    def test_named_answers_file(self):
        self.write("decisions.txt", "a:b = c\n")
        self.commit("decide")
        self.assertEqual(self.run_tool(self.base).returncode, 0)
        self.assertEqual(self.run_tool(self.base, "--answers", "decisions.txt").returncode, 1)

    def test_staged_and_message(self):
        self.write("answers.txt", ANSWERS.replace("R1 wins", "R3 wins"))
        self.assertEqual(self.run_tool("--staged").returncode, 0)   # nothing staged yet
        self.git("add", "-A")
        self.assertEqual(self.run_tool("--staged").returncode, 1)
        message = os.path.join(self.dir, "MSG")
        for text, code in (("change\n", 1), ("change\n\nOwner-approved: Priya Example\n", 0),
                           ("change\n# Owner-approved: NAME\n", 1), ("change\n\nOwner-approved:\n", 1)):
            with open(message, "w", encoding="utf-8") as f:
                f.write(text)
            self.assertEqual(self.run_tool("--staged", "--message", message).returncode, code, text)

    def test_bad_revision_and_bad_options(self):
        self.assertEqual(self.run_tool("no-such-branch").returncode, 2)
        self.assertEqual(self.run_tool().returncode, 2)
        self.assertEqual(self.run_tool(self.base, "--stagedd").returncode, 2)


if __name__ == "__main__":
    unittest.main()
