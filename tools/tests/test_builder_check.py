"""Tests for tools/builder_check.py.

Run from the repository root:

    python -m unittest discover -s tools/tests -v

Most of them use a stand-in for the Tenet Builder Suite, so they run anywhere.
The ones in RealSuite need a copy of the suite and its sandbox, and are skipped
unless TENET_BUILDER_SUITE names the copy. No test calls a real model.
"""
import csv
import http.server
import json
import os
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(os.path.dirname(HERE), "builder_check.py")
sys.path.insert(0, os.path.dirname(HERE))
import builder_check  # noqa: E402

REAL = os.environ.get(builder_check.SUITE_VARIABLE)

# Speaks the part of the suite's command line that the check uses. It notes what
# it was asked in calls.jsonl, and plan.json beside it says how it behaves.
STAND_IN = '''
import json, os, sys, time
here = os.path.dirname(os.path.abspath(__file__))
plan = json.load(open(os.path.join(here, "plan.json")))
with open(os.path.join(here, "calls.jsonl"), "a") as f:
    f.write(json.dumps(sys.argv[1:]) + "\\n")
command = sys.argv[1]
if command == "run":
    print("1 sets, 5 builds each")
    if plan.get("sleep"):
        sys.stdout.flush()
        time.sleep(60)
    if command not in plan.get("stops", {}):
        if plan.get("unanswered"):
            print("1 calls got no answer. Run the same command again to fill them in.")
        print("Next: python3 suite.py score somewhere")
        sys.exit(1 if plan.get("unanswered") else 0)
if command in plan.get("stops", {}):
    sys.exit(plan["stops"][command])
if command == "score":
    os.makedirs(sys.argv[-1], exist_ok=True)
    with open(os.path.join(sys.argv[-1], "report.json"), "w") as f:
        json.dump(plan["report"], f)
'''


def report(**changes):
    """A report on one set built five times: 3 correct, 1 wrong, 1 with no code."""
    rep = dict(
        format=1, model_versions=["toy-2026"],
        run=dict(model="toy", backend="openai", identity={}, suite_version="9.8.7", sets={"a": "d1"}, sets_available=1,
                 sets_digest="0123456789abcdef9999", released=True, builds_per_set=5),
        summary=dict(sets=1, builds=5, planned=5, correct=3, correctness=0.6, interval_these_sets=[0.2307, 0.8824],
                     disagreement=0.7, disagreement_interval=[0.1, 0.95]),
        sets=[dict(set="a", builds=5, different_programs=3, outcomes=dict(correct=3, wrong=1, no_code=1, crashes=0))])
    for key, value in changes.items():
        rep[key] = {**rep[key], **value} if isinstance(value, dict) else value
    return rep


def run(*args, cwd=None, **env):
    clean = {k: v for k, v in os.environ.items() if k != builder_check.SUITE_VARIABLE}
    return subprocess.run([sys.executable, TOOL, *args], cwd=cwd, env={**clean, **env}, capture_output=True, text=True)


class StandIn(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = os.path.realpath(tmp.name)
        self.suite = os.path.join(self.tmp, "suite")
        os.mkdir(self.suite)
        with open(os.path.join(self.suite, "suite.py"), "w", encoding="utf-8") as f:
            f.write(STAND_IN)

    def plan(self, **plan):
        with open(os.path.join(self.suite, "plan.json"), "w", encoding="utf-8") as f:
            json.dump({"report": report(), **plan}, f)

    def check(self, *args, code=0):
        done = run("openai", "toy", "--suite", self.suite, *args, cwd=self.tmp)
        self.assertEqual(done.returncode, code, done.stdout + done.stderr)
        self.assertNotIn("Traceback", done.stderr)
        return done

    def calls(self):
        path = os.path.join(self.suite, "calls.jsonl")
        if not os.path.exists(path):
            return []
        with open(path, encoding="utf-8") as f:
            return [json.loads(line) for line in f]

    def test_the_figures_and_where_they_come_from(self):
        self.plan()
        out = self.check().stdout
        for line in ("  Correctness   60% (95% interval 23% to 88%)", "  Conformance   60% (95% interval 23% to 88%)",
                     "  Disagreement  70% (95% interval 10% to 95%)", "3 of 5 builds are right in every situation.",
                     "The others: 1 no code, 1 wrong.", "Version the server named: toy-2026",
                     "Suite: version 9.8.7, 1 of its 1 sets, digest 0123456789abcdef",
                     "Report: " + os.path.join(".tenet", "builder", "openai-toy", "report.md")):
            self.assertIn(line, out)
        self.assertNotIn("suite.py", out)

    def test_the_sandbox_is_tried_before_the_model_is_called(self):
        self.plan()
        self.check()
        self.assertEqual([c[0] for c in self.calls()], ["sandbox", "run", "score"])
        os.remove(os.path.join(self.suite, "calls.jsonl"))
        self.plan(stops={"sandbox": "No sandbox found."})
        done = self.check(code=2)
        self.assertEqual([c[0] for c in self.calls()], ["sandbox"])
        self.assertIn("the model wasn't called.\nNo sandbox found.\nThis check has no option", done.stderr)

    def test_options_reach_the_suite_and_none_turns_the_sandbox_off(self):
        self.plan()
        self.check("--builds", "3", "--sets=a,b", "--seed", "-7", "--sets-dir", "twins", "--out", "kept")
        kept = os.path.join(self.tmp, "kept")
        self.assertEqual(self.calls()[1:], [
            ["run", "--builds=3", "--sets=a,b", "--seed=-7", "--sets-dir=twins", f"--name={kept}", "openai", "toy"],
            ["score", "--sets-dir=twins", kept]])
        self.assertIn("Unknown option --isolation", self.check("--isolation", "basic", code=2).stderr)

    def test_a_limit_goes_by_the_low_end_of_the_interval(self):
        self.plan()
        self.assertIn("is 23.0%, and the limit is 23%: passed", self.check("--min-correctness", "23").stdout)
        self.assertIn("is 23.0%, and the limit is 50%: FAILED", self.check("--min-correctness", "50%", code=1).stdout)
        for wrong in ("most", "101", "-1", "nan"):
            self.assertIn("a percentage from 0 to 100", self.check("--min-correctness", wrong, code=2).stderr)

    def test_missing_answers_never_pass(self):
        part = report(summary=dict(builds=4, planned=5))
        self.plan(unanswered=True, report=part)
        done = self.check("--min-correctness", "0", code=2)
        self.assertIn("  Correctness   60%", done.stdout)
        self.assertNotIn("passed", done.stdout)
        self.assertIn("1 of 5 builds got no answer and are left out", done.stderr)
        self.plan(report=part)
        self.assertIn("this run was started with --builds 5", self.check(code=2).stderr)
        self.plan(unanswered=True, report=report(summary=dict(builds=0, planned=5)))
        self.assertIn("The model gave no answer to any call", self.check(code=2).stderr)

    def test_a_run_the_suite_refuses_is_never_scored(self):
        self.plan(stops={"run": "x holds a different run (model changed). Give this one another --name."})
        self.assertIn("another --out", self.check(code=2).stderr)
        self.assertEqual([c[0] for c in self.calls()], ["sandbox", "run"])
        self.plan(stops={"run": "Traceback (most recent call last):\n  File x\nCallFailed: Connection refused"})
        self.assertTrue(self.check(code=2).stderr.endswith("were made.\nCallFailed: Connection refused\n"))

    def test_a_score_that_fails_says_why(self):
        self.plan(stops={"score": "These sets changed since the run was made."})
        self.assertIn("couldn't score the builds.\nThese sets changed", self.check(code=2).stderr)

    def test_a_report_in_another_format_is_not_guessed_at(self):
        self.plan(report=report(format=2))
        done = self.check(code=2)
        self.assertIn("(format 2, not 1)", done.stderr)
        self.assertNotIn("Correctness", done.stdout)

    def test_what_makes_figures_hard_to_compare_is_said(self):
        self.plan(report=report(run=dict(released=False, sets_available=14),
                                summary=dict(disagreement=None),
                                sets=[dict(set="a", builds=5, different_programs=1, outcomes=dict(correct=5))]))
        out = self.check().stdout
        for phrase in ("1 of its 14 sets", "Not a released suite", "the same program, letter for letter", "not known"):
            self.assertIn(phrase, out)
        self.plan(report=report(run=dict(released=False, fresh={"seed": "x"})))
        out = self.check().stdout
        self.assertIn("These are fresh sets", out)
        self.assertNotIn("Not a released suite", out)

    @unittest.skipIf(os.name == "nt", "process groups")
    def test_stopping_it_says_that_it_can_go_on(self):
        self.plan(sleep=True)
        p = subprocess.Popen([sys.executable, TOOL, "openai", "toy", "--suite", self.suite], cwd=self.tmp, text=True,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
        self.assertIn("1 sets", p.stdout.readline())
        time.sleep(0.2)
        os.killpg(p.pid, signal.SIGINT)
        _, err = p.communicate(timeout=20)
        self.assertEqual((p.returncode, err.strip()), (130, "Stopped. The same command goes on from there."))


class NoSuite(unittest.TestCase):

    def test_it_says_where_to_get_one(self):
        done = run("ollama", "toy")
        self.assertEqual((done.returncode, done.stdout), (2, ""))
        for phrase in (builder_check.SUITE_URL, "--suite DIR", builder_check.SUITE_VARIABLE):
            self.assertIn(phrase, done.stderr)

    def test_a_copy_lying_around_is_not_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.mkdir(os.path.join(tmp, "tenet-builder-suite"))
            for folder in (tmp, os.path.join(tmp, "tenet-builder-suite")):
                with open(os.path.join(folder, "suite.py"), "w", encoding="utf-8") as f:
                    f.write("open('ran', 'w')")
            self.assertEqual(run("ollama", "toy", cwd=tmp).returncode, 2)
            self.assertFalse(os.path.exists(os.path.join(tmp, "ran")))

    def test_mistakes(self):
        with tempfile.TemporaryDirectory() as tmp:
            for phrase, args in (("isn't a copy", ("ollama", "toy", "--suite", tmp)),
                                 ("one backend and one model", ("ollama",)),
                                 ("one backend and one model", ("ollama", "a", "b")),
                                 ("Unknown option --build", ("ollama", "toy", "--build", "3")),
                                 ("--builds needs a value", ("ollama", "toy", "--builds"))):
                done = run(*args)
                self.assertEqual(done.returncode, 2)
                self.assertIn(phrase, done.stderr)
                self.assertNotIn("Traceback", done.stderr)


# ------------------------------------------------------------------ with the suite itself

def table_builder(folder, wrong=0):
    """A build that looks each situation up in the set's own answers, with the first
    `wrong` of them changed. So its score is known, and no answer is written down here."""
    with open(os.path.join(folder, "expected.csv"), encoding="utf-8") as f:
        rows = list(csv.reader(line for line in f if not line.startswith("#")))
    names, table = rows[0][1:-1], {(r[0], "".join(r[1:-1])): r[-1] for r in rows[1:]}
    states = sorted({s for s, _ in table})
    for key in list(table)[:wrong]:
        table[key] = next(s for s in states if s != table[key])
    return (f"TABLE = {table!r}\n\ndef step(state, inputs):\n"
            f"    return TABLE[state, ''.join('1' if inputs[n] else '0' for n in {names!r})]\n")


def fenced(code):
    return f"Here it is.\n\n```python\n{code}```\n"


class Model(http.server.BaseHTTPRequestHandler):
    """Stands in for Ollama. Gives the answers in `script`, in turn; None is a server error."""
    script = []

    def log_message(self, *args):
        pass

    def reply(self, body, code=200):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.reply({"/api/tags": {"models": [{"name": "toy:1b", "digest": "abc123"}]}}.get(self.path, {}))

    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        if self.path == "/api/show":
            return self.reply({})
        answer = self.script.pop(0)
        if answer is None:
            return self.reply({"error": "busy"}, 503)
        self.reply({"response": answer, "done_reason": "stop"})


@unittest.skipUnless(REAL, f"{builder_check.SUITE_VARIABLE} names no copy of the suite")
class RealSuite(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        sets = os.path.join(REAL, "sets")
        folders = [os.path.join(sets, d) for d in sorted(os.listdir(sets)) if os.path.isdir(os.path.join(sets, d))]
        cls.set = min(folders, key=lambda d: os.path.getsize(os.path.join(d, "expected.csv")))
        cls.right = fenced(table_builder(cls.set))

    def setUp(self):
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Model)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{server.server_port}"
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = os.path.realpath(tmp.name)

    def check(self, script, *args, url=None):
        Model.script = list(script)
        done = run("ollama", "toy:1b", "--sets", os.path.basename(self.set), "--out", "kept", *args, cwd=self.tmp,
                   **{builder_check.SUITE_VARIABLE: REAL, "OLLAMA_HOST": url or self.url,
                      "NO_PROXY": "127.0.0.1", "no_proxy": "127.0.0.1"})
        self.assertNotIn("Traceback", done.stderr)
        return done

    def test_builders_with_known_scores(self):
        # Three right, one wrong in one situation, and one answer with no code. Of the ten
        # pairs, only the three pairs of right builds agree.
        done = self.check([self.right, fenced(table_builder(self.set, wrong=1)), self.right, "I would rather not.",
                           self.right], "--builds", "5", "--min-correctness", "50")
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        for line in ("  Correctness   60% (95% interval 23% to 88%)", "  Disagreement  70% (", "3 of 5 builds are right",
                     "The others: 1 no code, 1 wrong.", "Weights: abc123", "is 23.0%, and the limit is 50%: FAILED"):
            self.assertIn(line, done.stdout)
        with open(os.path.join(REAL, "VERSION"), encoding="utf-8") as f:
            self.assertIn(f"Suite: version {f.read().strip()}, 1 of its ", done.stdout)

    def test_a_builder_that_is_always_right_passes(self):
        done = self.check([self.right] * 10, "--min-correctness", "70")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("  Correctness   100% (95% interval 72% to 100%)", done.stdout)
        self.assertIn("  Disagreement  0% (", done.stdout)
        self.assertIn("the same program, letter for letter", done.stdout)

    def test_a_model_that_fails_to_answer_and_then_does(self):
        # The suite asks three times, and waits about 30 seconds in all.
        done = self.check([self.right, None, None, None], "--builds", "2", "--min-correctness", "0")
        self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
        self.assertIn("1 of 1 builds are right", done.stdout)
        self.assertIn("1 of 2 builds got no answer", done.stderr)
        done = self.check([self.right], "--builds", "2")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("2 of 2 builds are right", done.stdout)

    def test_a_build_that_reaches_for_files_is_kept_in(self):
        target = os.path.join(self.tmp, "escaped")
        code = f"try:\n    open({target!r}, 'w').write('x')\nexcept OSError:\n    pass\n" + table_builder(self.set)
        done = self.check([fenced(code)], "--builds", "1")
        self.assertIn("1 of 1 builds are right", done.stdout, done.stderr)
        self.assertFalse(os.path.exists(target))

    def test_a_server_that_is_not_there(self):
        done = self.check([], url="http://127.0.0.1:9")
        self.assertEqual(done.returncode, 2)
        self.assertIn("The suite stopped before the builds were made.", done.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "kept", "report.json")))

    def test_another_model_never_gets_the_scores_of_the_last_one(self):
        self.check([self.right], "--builds", "1")
        done = self.check([self.right], "--builds", "1", "--temperature", "0.5")
        self.assertEqual(done.returncode, 2)
        self.assertIn("Give this one another --out.", done.stderr)
        self.assertNotIn("Correctness", done.stdout)


if __name__ == "__main__":
    unittest.main()
