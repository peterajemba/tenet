"""Compile a requirement set in Tenet into acceptance tests.

Usage, from the repository root:

    python compiler/reqcompile.py SET.tenet --out DIR [--force]

This is the compiler's first step. Like a compiler, it checks before it
builds: if the notation checker finds an error, it stops and lists the
errors (--force builds anyway). Then it writes, into DIR:

- test_SET.py: one test per requirement and one per state table cell, as
  plain unittest code. Each test names its requirement IDs in its name and in
  a "Covers:" line, so tools/trace_check.py can trace it.
- Tenet 0.2: one more test for each priority, where two events of one state
  happen on the same step and the event that wins decides the next state.
- steps_SET.py: the steps the tests call, such as when_the_gate_is_opened.
  Steps are where a person, or an agent, connects the words to the system.
  The compiler writes a stub for each new step and never changes a step that
  is already there, so you can compile again after the requirements change.
- SET.feature: the same tests as Given, When and Then scenarios, for teams
  that use other tools.
- SET_trace.md: each requirement with its risk, its tests and its Verify.

The output depends only on the requirement set, so the same set always
compiles to the same files. Each file records the compiler version and a hash
of the set it came from.

A requirement whose text, measures or Verify field still holds an open value
in square brackets compiles to a test that fails and names the open value,
because it can't be verified until someone settles it.

Generating code that passes the tests is not part of this step.
"""
import hashlib
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "notation"))

import reqcheck  # noqa: E402

COMPILER_VERSION = "0.4"
CLAUSE = re.compile(r"^(WHEN|WHILE|IF|WHERE)\s+(.*?),\s+(THEN\s+)?")
KIND = {"WHEN": "when", "IF": "when", "WHILE": "given", "WHERE": "given"}
NUMBER_WITH_UNIT = re.compile(r"(?<![\w.\-])(\d+(?:\.\d+)?)(?=\s*%|\s+[^\s\d])")
SETTLE_FIELDS = ("Text", "Measures", "Verify")
MAX_NAME = 60


# ---------------------------------------------------------------- reading a requirement

def clauses(text):
    """Split a requirement's text into (kind, words) steps: given, when, then."""
    text = re.sub(r"\s+", " ", reqcheck._strip_brackets(text)).strip().rstrip(".")
    steps = []
    while True:
        m = CLAUSE.match(text)
        if not m:
            break
        steps.append((KIND[m.group(1)], m.group(2).strip()))
        text = text[m.end():]
    steps.append(("then", text.strip()))
    return steps


def slug(words, limit=MAX_NAME):
    s = re.sub(r"[^a-z0-9]+", "_", words.lower()).strip("_")
    if len(s) > limit:
        s = s[:limit].rsplit("_", 1)[0]
    return s or "step"


def step_call(kind, words):
    """Turn a clause into a step name and its number arguments.

    Numbers with units become arguments, so 'for 3 seconds' and 'for 5
    seconds' use one step: ..._for_n_seconds(world, 3).
    """
    args = [m.group(1) for m in NUMBER_WITH_UNIT.finditer(words)]
    pattern = NUMBER_WITH_UNIT.sub("N", words)
    name = f"{kind}_{slug(pattern)}"
    return name, args, f"{kind.upper()} {words}"


def open_values(r):
    found = []
    for fname in SETTLE_FIELDS:
        for m in reqcheck.BRACKET.finditer(r.get(fname)):
            found.append(f"[{m.group(1)}] in {fname}")
    return found


def test_name(r):
    rid = re.sub(r"\W", "_", r.id)
    first = clauses(r.get("Text"))[0]
    return f"test_{rid}_{slug(first[1], 40)}"


def _pyrepr(text):
    return repr(text)


def _docstring(lines, indent):
    body = "\n".join((indent + line) if line else "" for line in lines)
    return f'{indent}"""{body.lstrip()}\n{indent}"""'


# ---------------------------------------------------------------- compiling

class Build:
    def __init__(self, rs, source_name, source_text):
        self.rs = rs
        self.stem = re.sub(r"\W", "_", os.path.splitext(os.path.basename(source_name))[0])
        self.source_name = os.path.basename(source_name)
        self.digest = hashlib.sha256(source_text.encode("utf-8")).hexdigest()[:16]
        self.steps = {}          # name -> (params, description, used by)
        self.tests = []          # (class, name, doc lines, body lines, covers)

    def header(self, comment="#"):
        return (f"{comment} Compiled by reqcompile {COMPILER_VERSION} from {self.source_name} "
                f"(notation {self.rs.version or reqcheck.NOTATION_VERSION}, "
                f"source sha256 {self.digest}).")

    def add_step(self, name, nargs, description, rid):
        params = ["world"] + [f"n{i + 1}" if nargs > 1 else "n" for i in range(nargs)]
        if name in self.steps:
            self.steps[name][2].append(rid)
        else:
            self.steps[name] = (params, description, [rid])

    def compile(self):
        for r in self.rs.requirements:
            self.compile_requirement(r)
        self.compile_table()
        self.compile_priorities()
        return self

    def compile_requirement(self, r):
        doc = [r.get("Text"), "", f"Covers: {r.id}", f"Risk: {r.get('Risk') or 'not set'}"]
        if r.get("Verify"):
            doc.append(f"Verify: {r.get('Verify')}")
        body = []
        unsettled = open_values(r)
        if unsettled:
            body.append(f"self.fail({_pyrepr('Not settled: ' + '; '.join(unsettled) + '. Settle it in the requirements and compile again.')})")
        body.append("world = steps.World()")
        for kind, words in clauses(r.get("Text")):
            name, args, description = step_call(kind, words)
            self.add_step(name, len(args), description, r.id)
            body.append(f"steps.{name}({', '.join(['world'] + args)})")
        self.tests.append(("Requirements", test_name(r), doc, body, [r.id]))

    def compile_table(self):
        if not self.rs.table:
            return
        for name, nargs, desc in (("given_state", 1, "GIVEN the system is in a state"),
                                  ("when_event", 1, "WHEN an event in the state table happens"),
                                  ("then_state", 1, "THEN the system is in a state")):
            self.steps.setdefault(name, (["world", "state" if "state" in name else "event"],
                                         desc, ["state table"]))
        for row in self.rs.table:
            if row.next == "n/a":
                continue
            covers = row.refs or []
            doc = [f"State table: {row.state} | {row.event} -> {row.next}"]
            if row.note:
                doc.append(f"Note: {row.note}")
            doc += ["", f"Covers: {', '.join(covers) if covers else 'none'}"]
            body = []
            expected = row.state if row.next == "Same" else row.next
            if reqcheck.BRACKET.search(row.next + row.note):
                body.append(f"self.fail({_pyrepr('Not settled: ' + (row.next if '[' in row.next else row.note) + '. Settle it in the state table and compile again.')})")
            body += ["world = steps.World()",
                     f"steps.given_state(world, {_pyrepr(row.state)})",
                     f"steps.when_event(world, {_pyrepr(row.event)})"]
            if not reqcheck.BRACKET.search(row.next):
                body.append(f"steps.then_state(world, {_pyrepr(expected)})")
            name = f"test_table_{slug(row.state, 20)}_{slug(row.event, 30)}"
            refs = "_".join(re.sub(r"\W", "_", c) for c in covers)
            if refs:
                name = f"test_{refs}_table_{slug(row.state, 20)}_{slug(row.event, 30)}"
            self.tests.append(("StateTable", name, doc, body, covers))

    def priority_pairs(self):
        """(state, winner row, loser row) for each priority that decides a next state:
        both rows exist, they lead to different states, and, where guards are given,
        both events can happen on one step."""
        trees = {}
        for event, (text, _) in self.rs.guards.items():
            try:
                trees[event] = reqcheck.parse_guard(text)
            except ValueError:
                pass
        pairs = []
        for state, (order, _) in self.rs.priorities.items():
            rows = {r.event: r for r in self.rs.table
                    if r.state == state and r.next != "n/a" and not reqcheck.BRACKET.search(r.next)}
            for i, first in enumerate(order):
                for second in order[i + 1:]:
                    a, b = rows.get(first), rows.get(second)
                    if not a or not b:
                        continue
                    target = (lambda r: r.state if r.next == "Same" else r.next)
                    if target(a) == target(b):
                        continue
                    if first in trees and second in trees and \
                            reqcheck._witness(trees[first], trees[second], reqcheck.rule_trees(self.rs)) is None:
                        continue
                    pairs.append((state, a, b))
        return pairs

    def compile_priorities(self):
        pairs = self.priority_pairs()
        if not pairs:
            return
        self.steps.setdefault("given_state", (["world", "state"], "GIVEN the system is in a state",
                                              ["state table"]))
        self.steps.setdefault("then_state", (["world", "state"], "THEN the system is in a state",
                                             ["state table"]))
        self.steps.setdefault("when_events", (["world", "events"],
                                              "WHEN several events in the state table happen on the same step",
                                              ["priorities"]))
        for state, a, b in pairs:
            covers = list(dict.fromkeys(a.refs + b.refs))
            expected = a.state if a.next == "Same" else a.next
            doc = [f"Priority in {state}: {a.event} > {b.event}",
                   f"Both happen on one step; {a.event} wins, so the next state is {expected}.",
                   "", f"Covers: {', '.join(covers) if covers else 'none'}"]
            body = ["world = steps.World()",
                    f"steps.given_state(world, {_pyrepr(state)})",
                    f"steps.when_events(world, {_pyrepr([a.event, b.event])})",
                    f"steps.then_state(world, {_pyrepr(expected)})"]
            refs = "_".join(re.sub(r"\W", "_", c) for c in covers)
            name = f"test_priority_{slug(state, 20)}_{slug(a.event, 20)}_over_{slug(b.event, 20)}"
            if refs:
                name = f"test_{refs}_" + name[len("test_"):]
            self.tests.append(("Priorities", name, doc, body, covers))

    # ------------------------------------------------------------ writers

    def tests_py(self):
        out = [f'"""Acceptance tests compiled from {self.source_name}.', "",
               "Don't edit this file by hand: change the requirements and compile again.",
               f"Write the steps in steps_{self.stem}.py.", '"""',
               self.header(), "import os", "import sys", "import unittest", "",
               "sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))",
               "", f"import steps_{self.stem} as steps  # noqa: E402", ""]
        for cls in ("Requirements", "StateTable", "Priorities"):
            tests = [t for t in self.tests if t[0] == cls]
            if not tests:
                continue
            out += ["", f"class {cls}(unittest.TestCase):", ""]
            for _, name, doc, body, _ in tests:
                out.append(f"    def {name}(self):")
                out.append(_docstring(doc, "        "))
                out += [f"        {line}" for line in body]
                out.append("")
        out += ["", 'if __name__ == "__main__":', "    unittest.main()", ""]
        return "\n".join(out)

    def step_stub(self, name):
        params, description, used = self.steps[name]
        return "\n".join([
            f"def {name}({', '.join(params)}):",
            f'    """{description} (used by {", ".join(sorted(set(used)))})"""',
            f"    raise NotImplementedError({_pyrepr('Write this step: ' + description)})",
            "", "", ""])

    def steps_py(self, existing=""):
        """New steps file, or the stubs to append to an existing one."""
        have = set(re.findall(r"^def (\w+)\(", existing, re.MULTILINE))
        missing = [n for n in sorted(self.steps) if n not in have]
        if existing:
            if not missing:
                return ""
            parts = ["", f"# Steps added by reqcompile {COMPILER_VERSION} for {self.source_name} "
                     f"(source sha256 {self.digest}).", ""]
            return "\n".join(parts) + "\n" + "".join(self.step_stub(n) for n in missing)
        head = [f'"""Steps for the tests compiled from {self.source_name}.', "",
                "This file is yours: write each step so it acts on, or checks, the system.",
                "The compiler adds stubs for new steps and never changes a step that",
                "is already here.", '"""', self.header(), "", "",
                "class World:",
                '    """Holds the system under test for one test. Set it up here."""', "",
                "    def __init__(self):",
                "        self.system = None", "", "", ""]
        return "\n".join(head) + "".join(self.step_stub(n) for n in missing)

    def feature(self):
        out = [f"Feature: {self.source_name}", f"  {self.header('')[1:].strip()}", ""]
        for r in self.rs.requirements:
            tags = f"@{r.id} @{r.get('Risk') or 'no-risk'}"
            out += [f"  {tags}", f"  Scenario: {r.id} {r.get('Text')}"]
            if open_values(r):
                out.append(f"    # Not settled: {'; '.join(open_values(r))}")
            previous = None
            for kind, words in clauses(r.get("Text")):
                keyword = kind.capitalize()
                if keyword == previous:
                    keyword = "And"
                else:
                    previous = keyword
                out.append(f"    {keyword} {words}")
            out.append("")
        rows = [row for row in self.rs.table if row.next != "n/a"]
        if rows:
            out += ["  Scenario Outline: State table", "    Given the system is <state>",
                    "    When <event>", "    Then the system is <next>", "", "    Examples:",
                    "      | state | event | next | covers |"]
            for row in rows:
                nxt = row.state if row.next == "Same" else row.next
                out.append(f"      | {row.state} | {row.event} | {nxt} | {', '.join(row.refs)} |")
            out.append("")
        pairs = self.priority_pairs()
        if pairs:
            out += ["  Scenario Outline: Priorities", "    Given the system is <state>",
                    "    When <first> and <second> happen on the same step",
                    "    Then the system is <next>", "", "    Examples:",
                    "      | state | first | second | next | covers |"]
            for state, a, b in pairs:
                nxt = a.state if a.next == "Same" else a.next
                covers = ", ".join(dict.fromkeys(a.refs + b.refs))
                out.append(f"      | {state} | {a.event} | {b.event} | {nxt} | {covers} |")
            out.append("")
        return "\n".join(out)

    def trace_md(self):
        out = [f"# Trace: {self.source_name}", "", self.header("").strip(), "",
               "| ID | Risk | Tests | Verify |", "|---|---|---|---|"]
        for r in self.rs.requirements:
            names = [t[1] for t in self.tests if r.id in t[4]]
            out.append(f"| {r.id} | {r.get('Risk')} | {', '.join(names)} | {r.get('Verify')} |")
        untraced = [t[1] for t in self.tests if not t[4]]
        if untraced:
            out += ["", "State table cells that no requirement names:", ""]
            out += [f"- {n}" for n in untraced]
        return "\n".join(out) + "\n"


def compile_text(text, source_name):
    return Build(reqcheck.parse(text), source_name, text).compile()


def write(build, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    written = []
    files = {f"test_{build.stem}.py": build.tests_py(),
             f"{build.stem}.feature": build.feature(),
             f"{build.stem}_trace.md": build.trace_md()}
    for name, content in files.items():
        with open(os.path.join(out_dir, name), "w", encoding="utf-8") as f:
            f.write(content)
        written.append(name)
    steps_path = os.path.join(out_dir, f"steps_{build.stem}.py")
    existing = ""
    if os.path.exists(steps_path):
        with open(steps_path, encoding="utf-8") as f:
            existing = f.read()
    addition = build.steps_py(existing)
    if addition:
        with open(steps_path, "a" if existing else "w", encoding="utf-8") as f:
            f.write(addition)
        written.append(f"steps_{build.stem}.py ({'stubs added' if existing else 'new'})")
    return written


def main(argv):
    args = [a for a in argv if not a.startswith("--")]
    out_dir = None
    if "--out" in argv:
        out_dir = argv[argv.index("--out") + 1]
        args.remove(out_dir)
    if len(args) != 1 or not out_dir:
        print(__doc__.strip().splitlines()[2].strip())
        return 2
    path = args[0]
    with open(path, encoding="utf-8") as f:
        text = f.read()
    findings = reqcheck.check_text(text)
    errors = [x for x in findings if x.severity == "error"]
    if errors and "--force" not in argv:
        print(f"Not compiled: {len(errors)} errors. Fix them, or build anyway with --force.")
        for x in errors:
            print(x.as_text(path))
        return 1
    build = compile_text(text, path)
    for name in write(build, out_dir):
        print(f"wrote {os.path.join(out_dir, name)}")
    req_tests = sum(1 for t in build.tests if t[0] == "Requirements")
    priority_tests = sum(1 for t in build.tests if t[0] == "Priorities")
    table_tests = len(build.tests) - req_tests - priority_tests
    unsettled = sum(1 for r in build.rs.requirements if open_values(r))
    extra = f", {priority_tests} priority tests" if priority_tests else ""
    print(f"{req_tests} requirement tests, {table_tests} state table tests{extra}, "
          f"{len(build.steps)} steps, {unsettled} requirements not settled")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
