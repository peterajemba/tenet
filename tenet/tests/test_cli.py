"""Tests for the tenet command.

Run from the repository root:

    python -m unittest discover -s tenet/tests -v
"""
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from tenet import __version__, cli  # noqa: E402

EXAMPLES = os.path.join(ROOT, "reconciler", "examples")
SETS = [os.path.join(EXAMPLES, n) for n in ("safety_workshop.tenet", "product_workshop.tenet")]
ANSWERS = os.path.join(EXAMPLES, "answers.txt")


def tenet(*args, cwd=ROOT):
    env = dict(os.environ, PYTHONPATH=ROOT)
    return subprocess.run([sys.executable, "-m", "tenet", *args], cwd=cwd, env=env,
                          capture_output=True, text=True)


def script(path, *args):
    return subprocess.run([sys.executable, os.path.join(ROOT, path), *args], cwd=ROOT,
                          capture_output=True, text=True)


class Commands(unittest.TestCase):

    def same(self, command, path, *args):
        a, b = tenet(*command.split(), *args), script(path, *args)
        self.assertEqual((a.returncode, a.stdout, a.stderr), (b.returncode, b.stdout, b.stderr))
        return a

    def test_req_check_is_the_script(self):
        flawed = os.path.join("notation", "examples", "robot_flawed.tenet")
        self.assertEqual(self.same("req check", "notation/reqcheck.py", flawed).returncode, 1)
        self.same("req check", "notation/reqcheck.py", flawed, "--json")

    def test_reconcile_is_the_script(self):
        self.same("reconcile", "reconciler/reconcile.py", *SETS)
        self.assertEqual(self.same("reconcile", "reconciler/reconcile.py", *SETS, "--strict").returncode, 1)

    def test_the_whole_way_from_another_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            for args in (("reconcile", *SETS, "--answers", ANSWERS, "--out", "merged.tenet"),
                         ("req", "check", "merged.tenet"),
                         ("compile", "merged.tenet", "--out", "build"),
                         ("trace", "check", "merged.tenet", "build")):
                done = tenet(*args, cwd=tmp)
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            with open(os.path.join(tmp, "merged.tenet"), "a", encoding="utf-8") as f:
                f.write("\nID: R99\nText: The Robot shall wait.\n")
            done = tenet("trace", "check", "merged.tenet", "build", cwd=tmp)
            self.assertEqual(done.returncode, 1)
            self.assertIn("Requirements with no test: R99", done.stdout)
            self.assertEqual(tenet("trace", "check", "merged.tenet", "build", "--no-strict", cwd=tmp).returncode, 0)

    def test_owner_check_runs(self):
        with tempfile.TemporaryDirectory() as tmp:
            done = tenet("owner", "check", "HEAD", cwd=tmp)
            self.assertEqual(done.returncode, 2)
            self.assertIn("git", done.stderr)


class Help(unittest.TestCase):

    def test_overview_names_every_command(self):
        for args in ((), ("help",), ("--help",)):
            done = tenet(*args)
            self.assertEqual(done.returncode, 0)
            for command in cli.COMMANDS:
                self.assertIn(command.name, done.stdout)

    def test_each_command_has_help_in_its_own_words(self):
        for command in cli.COMMANDS:
            text = tenet("help", *command.words).stdout
            self.assertIn(f"tenet {command.name}", text)
            self.assertNotIn(f"python {command.script}", text)
            self.assertEqual(tenet(*command.words, "--help").stdout, text)

    def test_options_that_take_a_value_are_the_ones_in_the_notes(self):
        import re
        for command in cli.COMMANDS:
            usage = command.help()
            noted = set(re.findall(r"(--[a-z-]+) (?:[A-Z]|report\|)", usage))
            self.assertLessEqual(set(cli.TAKES_VALUE[command.name]), set(re.findall(r"--[a-z-]+", usage)))
            self.assertLessEqual(noted - {"--ask"}, set(cli.TAKES_VALUE[command.name]) | {"--answers"}, command.name)

    def test_help_sends_agents_to_their_instructions(self):
        self.assertIn("Coding agents: run tenet agents before you touch a .tenet file.", tenet("help").stdout)
        with tempfile.TemporaryDirectory() as tmp:
            page = tenet("agents", cwd=tmp)
        self.assertEqual(page.returncode, 0)
        with open(os.path.join(ROOT, "AGENTS.md"), encoding="utf-8") as f:
            self.assertEqual(page.stdout, f.read(), "copy AGENTS.md to tenet/AGENTS.md after changing it")

    def test_agents_page_names_real_commands(self):
        import re
        named = set(re.findall(r"`tenet ([a-z]+(?: check)?)", cli.agents()))
        self.assertLessEqual(named, {c.name for c in cli.COMMANDS} | {"agents"})

    def test_version(self):
        self.assertRegex(tenet("--version").stdout, r"^tenet \d+(\.\d+)+ \(Tenet Spec \d+\.\d+\)\n$")
        self.assertIn(f"tenet {__version__} ", tenet("--version").stdout)


class Mistakes(unittest.TestCase):

    def expect(self, phrase, *args):
        done = tenet(*args)
        self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
        self.assertIn(phrase, done.stderr)
        self.assertNotIn("Traceback", done.stderr)

    def test_they_say_what_to_do(self):
        self.expect("there is no command 'chekc'", "chekc")
        self.expect("Did you mean tenet req check?", "req", "chekc")
        self.expect("there is no command 'nothing'", "help", "nothing")
        self.expect("something is missing", "req", "check")
        self.expect("something is missing", "trace", "check", "set.tenet")
        self.expect("--answers needs a value", "reconcile", SETS[0], "--answers")
        self.expect("no-such-file.tenet", "req", "check", "no-such-file.tenet")
        self.expect("Unknown option --strct", "req", "check", SETS[0], "--strct")


if __name__ == "__main__":
    unittest.main()
