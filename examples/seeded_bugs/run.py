"""Plant each bug in bugs.json in the settled billing set, and show what the tools find.

Usage, from the repository root:

    python examples/seeded_bugs/run.py [--markdown]

Each bug is one or more edits to examples/billing/billing.tenet, which has no
findings of its own, so whatever the tools report comes from the bug. The bug
names the findings to expect. An empty list means that the tools miss it, and
"why" says why. --markdown prints the tables in README.md.

Exit code: 1 if any bug gives other findings than bugs.json expects.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "reconciler"))

import reconcile  # noqa: E402
import reqcheck  # noqa: E402  (put on the path by reconcile)


def load():
    with open(os.path.join(HERE, "bugs.json"), encoding="utf-8") as f:
        corpus = json.load(f)
    with open(os.path.join(HERE, corpus["base"]), encoding="utf-8") as f:
        base = f.read()
    aliases = reconcile.read_glossary(os.path.join(HERE, corpus["glossary"]))
    return corpus["bugs"], base, aliases


def plant(base, bug):
    text = base
    for old, new in bug["edits"]:
        if text.count(old) != 1:
            raise ValueError(f"'{bug['bug']}': the text to replace is there {text.count(old)} times, "
                             f"not once: {old[:60]!r}")
        text = text.replace(old, new)
    return text


def find(text, bug, aliases):
    """What the tools report, each kind once: 'N17 error', or a question's key."""
    if bug.get("tool") == "reconcile":
        result = reconcile.reconcile([("billing.tenet", reqcheck.parse(text))], {},
                                     aliases if bug.get("glossary") else None)
        # The settled set was made by saying that R5a and R5b both hold.
        return sorted(q.key for q in result.questions if q.key != "overlap:R5a+R5b")
    return sorted({f"{f.rule} {f.severity}" for f in reqcheck.check_text(text)})


def markdown(bugs):
    caught = ["| Bug | What the tools say |", "|---|---|"]
    missed = ["| Bug | Why the tools can't see it |", "|---|---|"]
    for bug in bugs:
        if bug["expect"]:
            says = ", ".join(bug["expect"])
            if bug.get("tool") == "reconcile":
                says = f"The reconciler asks `{says}`"
            caught.append(f"| {bug['bug']} | {says}{'. ' + bug['why'] if 'why' in bug else ''} |")
        else:
            missed.append(f"| {bug['bug']} | {bug['why']} |")
    return "## Caught\n\n" + "\n".join(caught) + "\n\n## Missed, on purpose\n\n" + "\n".join(missed) + "\n"


def main(argv):
    bugs, base, aliases = load()
    if "--markdown" in argv:
        sys.stdout.write(markdown(bugs))
        return 0
    wrong = 0
    for bug in bugs:
        found = find(plant(base, bug), bug, aliases)
        ok = found == sorted(bug["expect"])
        wrong += not ok
        print(f"{'as expected' if ok else 'DIFFERENT  '}  {bug['bug']}: {', '.join(found) or 'missed'}"
              + ("" if ok else f" (expected {', '.join(bug['expect']) or 'a miss'})"))
    print(f"\n{len(bugs)} bugs: {sum(1 for b in bugs if b['expect'])} caught, "
          f"{sum(1 for b in bugs if not b['expect'])} missed on purpose, {wrong} not as expected")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
