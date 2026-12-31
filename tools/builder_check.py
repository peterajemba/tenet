"""Check how reliably a model builds what settled requirements say.

Usage, from the repository root:

    python tools/builder_check.py BACKEND MODEL [options]

The model that writes code from a set plays the part of a compiler. This check
has it build a suite of settled sets, each several times, and reports:

- correctness: the share of builds that are right in every situation;
- conformance: the share of builds that do only what their set allows;
- disagreement: the share of pairs of builds of one set that differ somewhere.

BACKEND is where the model runs, and MODEL is its name there:
- ollama: models on your own computer.
- openai: any server with the OpenAI chat API (OPENAI_BASE_URL, OPENAI_API_KEY).
- gemini and anthropic: the makers' own servers (GEMINI_API_KEY,
  ANTHROPIC_API_KEY). Calls to a hosted model cost money.

The sets, the calls to the model, the sandbox and the scorer are all in the
Tenet Builder Suite, a separate project, and this check needs a copy of it:

    https://github.com/peterajemba/tenet-builder-suite

Options:
    --suite DIR              the copy of the suite. The TENET_BUILDER_SUITE
                             variable can name it instead.
    --builds N               builds of each set (the suite's default is 10)
    --sets ID,ID             only these sets
    --out DIR                where the run is kept (default: a folder for the
                             model in .tenet/builder). The same command goes
                             on with a run that was stopped.
    --min-correctness PERCENT
                             exit with code 1 unless the low end of the 95%
                             interval for correctness reaches this
Passed to the suite as they are:
    --temperature T, --max-tokens N, --context N, --seed N, --limit-name NAME,
    --sets-dir DIR           (the suite's own guide describes them)

Builds are untrusted code. They run only in the suite's sandbox, which has to
prove itself before the model is called. There is no option to go on without it.

Exit codes:
- 0 when the run is complete, whatever the scores say.
- 1 when correctness is below --min-correctness.
- 2 when there is no complete result: no suite, no sandbox, a wrong option, or
  calls that got no answer. A build with no answer is left out, not counted as
  wrong. A build whose answer has no usable code counts as wrong.
"""
import json
import math
import os
import subprocess
import sys
import tempfile

SUITE_URL = "https://github.com/peterajemba/tenet-builder-suite"
SUITE_VARIABLE = "TENET_BUILDER_SUITE"
REPORT_FORMAT = 1  # the suite's number for what the fields of its report.json mean
OURS = ("--suite", "--out", "--min-correctness")
SUITES = ("--builds", "--sets", "--temperature", "--max-tokens", "--context", "--seed", "--limit-name", "--sets-dir")


class CannotCheck(Exception):
    """There is no complete result, and the message says why."""


def read_args(argv):
    """(backend, model, {option: value}) from the words after the command."""
    words, options, i = [], {}, 0
    while i < len(argv):
        word = argv[i]
        name, equals, value = word.partition("=")
        if not word.startswith("-"):
            words.append(word)
        elif name not in OURS + SUITES:
            raise CannotCheck(f"Unknown option {name}")
        else:
            if not equals:
                i += 1
                if i == len(argv):
                    raise CannotCheck(f"{name} needs a value.")
                value = argv[i]
            options[name] = value
        i += 1
    if len(words) != 2:
        raise CannotCheck("Name one backend and one model, such as: ollama MODEL")
    if "--min-correctness" in options:
        try:
            limit = float(options["--min-correctness"].rstrip("%"))
        except ValueError:
            limit = math.nan
        if not 0 <= limit <= 100:
            raise CannotCheck("--min-correctness takes a percentage from 0 to 100.")
        options["--min-correctness"] = limit
    return words[0], words[1], options


def find_suite(options):
    """The folder of the suite. Only ever one that the user named: its code gets run."""
    folder = options.get("--suite") or os.environ.get(SUITE_VARIABLE)
    if not folder:
        raise CannotCheck("This check needs a copy of the Tenet Builder Suite, which doesn't come with Tenet.\n"
                          f"Get one from {SUITE_URL}\n"
                          f"and name its folder with --suite DIR, or in the {SUITE_VARIABLE} variable.")
    folder = os.path.abspath(os.path.expanduser(folder))
    if not os.path.isfile(os.path.join(folder, "suite.py")):
        raise CannotCheck(f"{folder} isn't a copy of the Tenet Builder Suite: it has no suite.py.")
    return folder


def run_suite(suite, args, show=False):
    """Run one of the suite's commands. Returns (exit code, output, errors)."""
    # -I keeps this folder and the user's Python settings out of the suite's imports.
    command = [sys.executable, "-I", "-u", os.path.join(suite, "suite.py"), *args]
    lines = []
    with tempfile.TemporaryFile() as errors:
        with subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=errors,
                              encoding="utf-8", errors="replace") as p:
            try:
                for line in p.stdout:
                    lines.append(line)
                    # The suite's next step is one that this check takes itself.
                    if show and not line.startswith("Next:"):
                        print(line, end="", flush=True)
            except KeyboardInterrupt:
                p.terminate()
                raise
        errors.seek(0)
        return p.returncode, "".join(lines), errors.read().decode("utf-8", "replace").strip()


def reason(errors):
    """What went wrong, without the stack of calls when the suite itself broke off."""
    return errors.splitlines()[-1] if errors.startswith("Traceback") else errors


def model_folder(backend, model):
    name = "".join(c if c.isalnum() or c in ".-" else "_" for c in f"{backend}-{model}")
    return os.path.join(".tenet", "builder", name)


def percent(x):
    return f"{100 * x:.0f}%"


def between(pair):
    return f"95% interval {percent(pair[0])} to {percent(pair[1])}"


def summary(report):
    """What the report says, in a few lines."""
    run, s = report["run"], report["summary"]
    facts = run.get("identity") or {}
    share = f"{percent(s['correctness'])} ({between(s['interval_these_sets'])})"
    out = [f"Builder check of {run['model']}, on {run['backend']}", "",
           f"  Correctness   {share}",
           f"  Conformance   {share}"]
    if s.get("disagreement") is not None:
        out.append(f"  Disagreement  {percent(s['disagreement'])} ({between(s['disagreement_interval'])})")
    else:
        out.append("  Disagreement  not known: it takes two builds of a set or more")
    out += ["", f"{s['correct']} of {s['builds']} builds are right in every situation. Every set counts the same in the",
            "shares. The sets are settled, so each allows one behavior, and a build conforms",
            "only when it is correct."]
    failed = {}
    for one in report["sets"]:
        for outcome, n in one["outcomes"].items():
            if n and outcome != "correct":
                failed[outcome] = failed.get(outcome, 0) + n
    if failed:
        out.append("The others: " + ", ".join(f"{n} {o.replace('_', ' ')}" for o, n in
                                              sorted(failed.items(), key=lambda x: (-x[1], x[0]))) + ".")
    out.append("")
    if facts.get("weights_digest"):
        out.append(f"Weights: {facts['weights_digest']}")
    if report.get("model_versions"):
        out.append(f"Version the server named: {', '.join(report['model_versions'])}")
    out.append(f"Suite: version {run['suite_version']}, {len(run['sets'])} of its {run['sets_available']} sets, "
               f"digest {run['sets_digest'][:16]}")
    if run.get("fresh"):
        out.append("These are fresh sets, made from the released ones with new answers.")
    elif not run["released"]:
        out.append("Not a released suite: a set differs from the release's own list, or isn't on it.")
    if any(one["builds"] > 1 and one["different_programs"] == 1 for one in report["sets"]):
        out.append("Every build of at least one set was the same program, letter for letter. Repeating it\n"
                   "added nothing, so the intervals are narrower than they should be.")
    return "\n".join(out)


def verdict(report, limit):
    """(line, exit code) for --min-correctness."""
    low = 100 * report["summary"]["interval_these_sets"][0]
    # Rounded down, so that the line never shows a figure that seems to reach the limit.
    shown = f"The low end of the interval for correctness is {math.floor(10 * low) / 10:.1f}%, and the limit is {limit:g}%"
    return (f"{shown}: passed", 0) if low >= limit else (f"{shown}: FAILED", 1)


def check(argv):
    backend, model, options = read_args(argv)
    suite = find_suite(options)
    folder = options.get("--out") or model_folder(backend, model)
    out, page = os.path.abspath(folder), os.path.join(folder, "report.md")

    code, _, errors = run_suite(suite, ["sandbox"])
    if code:
        raise CannotCheck(f"The suite's sandbox can't hold a build here, so the model wasn't called.\n{reason(errors)}\n"
                          "This check has no option to go on without the sandbox.")

    passed_on = [f"{name}={options[name]}" for name in SUITES if name in options]
    code, _, errors = run_suite(suite, ["run", *passed_on, f"--name={out}", backend, model], show=True)
    # The suite's exit code is 1 both when it stops and when some calls got no answer.
    # Only a stop says why on standard error.
    if code and (errors or code != 1):
        raise CannotCheck("The suite stopped before the builds were made.\n"
                          + reason(errors).replace("another --name", "another --out"))
    unanswered = bool(code)

    print("Scoring the builds in the sandbox.", flush=True)
    sets_dir = [f"--sets-dir={options['--sets-dir']}"] if "--sets-dir" in options else []
    code, _, errors = run_suite(suite, ["score", *sets_dir, out])
    if code:
        raise CannotCheck(f"The suite couldn't score the builds.\n{reason(errors)}")
    with open(os.path.join(out, "report.json"), encoding="utf-8") as f:
        report = json.load(f)
    if report.get("format") != REPORT_FORMAT:
        raise CannotCheck(f"This version of Tenet can't read this suite's figures (format {report.get('format')}, "
                          f"not {REPORT_FORMAT}). The suite's own report is {page}")
    s = report["summary"]
    if not s["builds"]:
        raise CannotCheck("The model gave no answer to any call, so there is nothing to score.")

    print(f"\n{summary(report)}\nReport: {page}")
    limit = options.get("--min-correctness")
    if s["builds"] < s["planned"]:
        missing = f"Not complete: {s['planned'] - s['builds']} of {s['planned']} builds "
        if unanswered:
            raise CannotCheck(missing + "got no answer and are left out of the figures.\n"
                              "Run the same command again to fill them in.")
        raise CannotCheck(missing + f"aren't made yet: this run was started with --builds {report['run']['builds_per_set']}.")
    if limit is None:
        return 0
    line, code = verdict(report, limit)
    print(line)
    return code


def main(argv):
    try:
        return check(argv)
    except CannotCheck as e:
        print(e, file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("\nStopped. The same command goes on from there.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] in ("--help", "-h"):
        print(__doc__)
        sys.exit(0 if len(sys.argv) > 1 else 2)
    sys.exit(main(sys.argv[1:]))
