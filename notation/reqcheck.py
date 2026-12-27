"""Check a requirement set written in the workbook notation.

Usage, from the repository root:

    python notation/reqcheck.py FILE.tenet [--json | --ambiguity]
        [--max-ambiguity BITS] [--require-exact] [--strict]

The notation and every rule below are described in the open spec,
"Tenet: open spec, version 0.4". The rules are fixed: the
checker uses no AI model, so the same file always gets the same findings.

Exit code: 1 if there is at least one error, otherwise 0. With --require-exact,
also 1 when a state, a row or the input rules use more than 16 inputs, so that
part of the check wasn't done on every step. With --max-ambiguity BITS, also 1
when the state table leaves more than BITS bits open, or the score can't be
given. --strict is --require-exact and --max-ambiguity 0 together.

The checker reads the file into a small model (RequirementSet, Requirement,
TableRow). Later tools, such as a reconciler, can import parse() and build on
that model instead of reading the text again.

What it can't do: judge whether a requirement is necessary, whether it is what
the owner meant, or find most conflicts and gaps. Those need a person.
"""
import json
import re
import sys
from dataclasses import dataclass, field

NOTATION_VERSION = "0.4"
READS_VERSIONS = ("0.1", "0.2", "0.3", "0.4")
MAX_GUARD_INPUTS = 16   # inputs tried together, in one state or one pair; 2**16 assignments at most

PATTERNS = ("Always", "Event", "State", "Unwanted", "Optional", "Complex")
KEYWORD_PATTERN = {"WHEN": "Event", "WHILE": "State", "IF": "Unwanted", "WHERE": "Optional"}
RISKS = ("Low", "Medium", "High")

REQUIRED_FIELDS = {
    "Low": ("Text", "Pattern", "Risk", "Verify"),
    "Medium": ("Text", "Pattern", "Risk", "Source", "Verify"),
    "High": ("Text", "Pattern", "Risk", "Source", "Verify", "Why"),
}

WATCH_LIST = (
    "fast", "faster", "quick", "quickly", "promptly", "timely", "easy", "easily",
    "user-friendly", "intuitive", "intuitively", "smooth", "smoothly", "seamless",
    "seamlessly", "appropriate", "appropriately", "adequate", "sufficient",
    "reasonable", "efficient", "efficiently", "robust", "flexible", "normally",
    "usually", "typically", "several", "minimal", "as needed", "if needed",
    "where possible", "if possible", "as far as practicable", "as appropriate",
    "real time", "real-time", "and/or", "etc", "and so on",
)

PRONOUNS = ("it", "its", "they", "them", "their", "this", "these", "those")

DEFAULT_UNITS = (
    "ms", "millisecond", "milliseconds", "s", "second", "seconds", "min", "minute",
    "minutes", "h", "hour", "hours", "day", "days", "week", "weeks", "month",
    "months", "year", "years", "mm", "cm", "m", "km", "metre", "metres", "meter",
    "meters", "g", "kg", "percent", "%", "time", "times", "attempt", "attempts",
    "character", "characters", "digit", "digits", "item", "items", "byte", "bytes",
    "KB", "MB", "GB", "degree", "degrees", "°C", "V", "mA", "Hz", "pixel", "pixels",
    "px", "user", "users", "request", "requests",
)

ARTICLES = ("The", "A", "An", "Each", "Every", "All", "No")

SEVERITIES = ("error", "warning", "info")


@dataclass
class Finding:
    rule: str
    severity: str
    line: int
    where: str
    message: str

    def as_text(self, path):
        return f"{path}:{self.line}: {self.rule} {self.severity} {self.where}: {self.message}"


class NotExact(Finding):
    """A warning that part of the check wasn't done on every step, because it would
    need more than MAX_GUARD_INPUTS inputs. --require-exact fails on these."""


@dataclass
class Requirement:
    id: str
    line: int
    fields: dict = field(default_factory=dict)       # name -> value
    field_lines: dict = field(default_factory=dict)  # name -> line number

    def get(self, name):
        return self.fields.get(name, "").strip()


@dataclass
class TableRow:
    state: str
    event: str
    next: str
    refs: list
    note: str
    line: int


@dataclass
class RequirementSet:
    version: str = ""
    systems: list = field(default_factory=list)
    glossary: dict = field(default_factory=dict)
    units: list = field(default_factory=list)
    states: list = field(default_factory=list)
    events: list = field(default_factory=list)
    table: list = field(default_factory=list)
    requirements: list = field(default_factory=list)
    header_lines: dict = field(default_factory=dict)
    problems: list = field(default_factory=list)      # parse findings
    inputs: list = field(default_factory=list)        # 0.2: boolean inputs the guards read
    guards: dict = field(default_factory=dict)        # 0.2: event -> (expression text, line)
    priorities: dict = field(default_factory=dict)    # 0.2: state -> ([events, first wins], line)
    priority_repeats: list = field(default_factory=list)  # 0.3: (state, line, first line) for a second line
    input_rules: list = field(default_factory=list)   # 0.4: (rule line text, line), each true on every step


# ---------------------------------------------------------------- parsing

HEADER_LISTS = ("Glossary", "Units", "States", "Events", "State table", "Inputs", "Guards", "Priorities",
                "Input rules")
FIELD = re.compile(r"^([A-Z][A-Za-z ]*?):\s?(.*)$")


def _split_list(value):
    return [v.strip() for v in value.split(",") if v.strip()]


def parse(text):
    """Read notation text into a RequirementSet."""
    rs = RequirementSet()
    section = None          # current header list section
    req = None              # current requirement
    last_field = None
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.rstrip()
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        indented = raw[:1] in (" ", "\t")
        if indented:
            body = line.strip()
            if req is not None and last_field:
                req.fields[last_field] = (req.fields[last_field] + " " + body).strip()
                continue
            if section == "Glossary":
                if ":" in body:
                    term, meaning = body.split(":", 1)
                    rs.glossary[term.strip()] = meaning.strip()
                else:
                    rs.problems.append(Finding("N00", "error", number, "Glossary",
                                               "a glossary line needs 'Term: meaning'."))
            elif section in ("Units", "States", "Events", "Inputs"):
                target = {"Units": rs.units, "States": rs.states, "Events": rs.events,
                          "Inputs": rs.inputs}[section]
                target.extend(_split_list(body))
            elif section == "Input rules":
                rs.input_rules.append((body, number))
            elif section in ("Guards", "Priorities"):
                if ":" not in body:
                    what = "'Event: condition'" if section == "Guards" else "'State: Event > Event'"
                    kind = "guard" if section == "Guards" else "priority"
                    rs.problems.append(Finding("N00", "error", number, section,
                                               f"a {kind} line needs {what}."))
                    continue
                name, value = [p.strip() for p in body.split(":", 1)]
                if section == "Guards":
                    rs.guards[name] = (value, number)
                elif name in rs.priorities:
                    rs.priority_repeats.append((name, number, rs.priorities[name][1]))
                else:
                    rs.priorities[name] = ([e.strip() for e in value.split(">") if e.strip()], number)
            elif section == "State table":
                cells = [c.strip() for c in body.split("|")]
                if len(cells) < 3:
                    rs.problems.append(Finding("N00", "error", number, "State table",
                                               "a row needs 'state | event | next | refs | note'."))
                    continue
                cells += [""] * (5 - len(cells))
                rs.table.append(TableRow(cells[0], cells[1], cells[2],
                                         _split_list(cells[3]), cells[4], number))
            else:
                rs.problems.append(Finding("N00", "error", number, "file",
                                           "an indented line must follow a field or a header list."))
            continue

        m = FIELD.match(line)
        if not m:
            rs.problems.append(Finding("N00", "error", number, "file",
                                       f"expected 'Name: value', found '{line.strip()[:40]}'."))
            continue
        name, value = m.group(1).strip(), m.group(2).strip()
        if name == "ID":
            req = Requirement(id=value, line=number)
            req.fields["ID"] = value
            req.field_lines["ID"] = number
            rs.requirements.append(req)
            section, last_field = None, "ID"
            continue
        if req is not None:
            req.fields[name] = value
            req.field_lines[name] = number
            last_field = name
            continue
        # header
        rs.header_lines[name] = number
        if name in ("Tenet", "Notation"):
            rs.version = value
            section = None
        elif name == "System":
            rs.systems = _split_list(value)
            section = None
        elif name in HEADER_LISTS:
            section = name
            if value and name == "Input rules":
                rs.input_rules.append((value, number))
            if value and name in ("Units", "States", "Events", "Inputs"):
                {"Units": rs.units, "States": rs.states, "Events": rs.events,
                 "Inputs": rs.inputs}[name].extend(_split_list(value))
        else:
            rs.problems.append(Finding("N00", "error", number, "header",
                                       f"unknown header '{name}'."))
            section = None
    return rs


# ---------------------------------------------------------------- helpers

BRACKET = re.compile(r"\[([^\]]*)\]")
NUMBER = re.compile(r"(?<![\w.\-])(\d+(?:\.\d+)?)(%?)(?!\w|\.\d)")


def _strip_brackets(text):
    """Replace open values: a bracketed number stays a number, anything else becomes a blank."""
    def repl(m):
        inner = m.group(1).strip()
        return inner if re.fullmatch(r"\d+(?:\.\d+)?", inner) else " "
    return BRACKET.sub(repl, text)


def _term_regex(term):
    last = term[-1]
    suffix = rf"(?:s|es|d|ed|ing|{re.escape(last)}ed|{re.escape(last)}ing)?"
    return re.compile(rf"(?<![\w-]){re.escape(term)}{suffix}(?![\w-])")


def _terms(rs):
    terms = list(rs.glossary) + [s for s in rs.systems if s not in rs.glossary]
    return sorted(terms, key=len, reverse=True)


def _remove_terms(text, rs):
    for term in _terms(rs):
        text = _term_regex(term).sub(" ", text)
    return text


def detected_pattern(text):
    found = {KEYWORD_PATTERN[k] for k in KEYWORD_PATTERN if re.search(rf"\b{k}\b", text)}
    if not found:
        return "Always"
    if len(found) == 1:
        return found.pop()
    return "Complex"


# ---------------------------------------------------------------- guards (0.2)

GUARD_TOKEN = re.compile(r"\s*(\(|\)|[A-Za-z_][A-Za-z0-9_]*|\S)")


def parse_guard(text):
    """Read a guard into a small tree: ('var', name), ('const', bool), ('not', x),
    ('and', x, y) or ('or', x, y). Raises ValueError with a message."""
    tokens = [m.group(1) for m in GUARD_TOKEN.finditer(text) if m.group(1)]
    pos = [0]

    def peek():
        return tokens[pos[0]] if pos[0] < len(tokens) else None

    def take():
        tok = peek()
        pos[0] += 1
        return tok

    def or_expr():
        left = and_expr()
        while peek() == "or":
            take()
            left = ("or", left, and_expr())
        return left

    def and_expr():
        left = not_expr()
        while peek() == "and":
            take()
            left = ("and", left, not_expr())
        return left

    def not_expr():
        if peek() == "not":
            take()
            return ("not", not_expr())
        return atom()

    def atom():
        tok = take()
        if tok == "(":
            inner = or_expr()
            if take() != ")":
                raise ValueError("a '(' has no matching ')'")
            return inner
        if tok in ("true", "false"):
            return ("const", tok == "true")
        if tok is None:
            raise ValueError("the condition ends too early")
        if tok in ("and", "or", ")") or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", tok):
            raise ValueError(f"unexpected '{tok}'")
        return ("var", tok)

    if not tokens:
        raise ValueError("the condition is empty")
    tree = or_expr()
    if peek() is not None:
        raise ValueError(f"unexpected '{peek()}'")
    return tree


def guard_names(tree):
    if tree[0] == "var":
        return {tree[1]}
    if tree[0] == "const":
        return set()
    return set().union(*(guard_names(t) for t in tree[1:]))


def eval_guard(tree, values):
    kind = tree[0]
    if kind == "var":
        return values[tree[1]]
    if kind == "const":
        return tree[1]
    if kind == "not":
        return not eval_guard(tree[1], values)
    if kind == "and":
        return eval_guard(tree[1], values) and eval_guard(tree[2], values)
    return eval_guard(tree[1], values) or eval_guard(tree[2], values)


def _with_rules(names, rules):
    """The names, plus every input of the input rules that touch them, directly or
    through another rule; and those rules. A rule that touches none can't change
    which assignments of the names are possible, unless the rules can never hold."""
    names, used = set(names), []
    changed = True
    while changed:
        changed = False
        for tree in rules:
            if tree not in used and guard_names(tree) & names:
                used.append(tree)
                names |= guard_names(tree)
                changed = True
    return sorted(names), used


def _assignments(names, rules=()):
    """Every assignment of the names that the input rules allow, as dicts, or 'too many'
    when the names and the rules that touch them use more than MAX_GUARD_INPUTS inputs."""
    names, used = _with_rules(names, rules)
    if len(names) > MAX_GUARD_INPUTS:
        return "too many"
    out = []
    for n in range(2 ** len(names)):
        values = {name: bool(n >> i & 1) for i, name in enumerate(names)}
        if all(eval_guard(t, values) for t in used):
            out.append(values)
    return out


def split_rule(text):
    """An input rule line, 'condition | source: ... | why: ...', as (condition, fields,
    bad parts). Field names are read in lower case; parts that aren't 'name: value'
    are returned as bad."""
    condition, *parts = [p.strip() for p in text.split("|")]
    fields, bad = {}, []
    for part in parts:
        if ":" not in part:
            bad.append(part)
            continue
        name, value = part.split(":", 1)
        fields[name.strip().lower()] = value.strip()
    return condition, fields, bad


def rule_trees(rs):
    """The input rules that can be read and use only known inputs."""
    trees = []
    for text, _ in rs.input_rules:
        try:
            tree = parse_guard(split_rule(text)[0])
        except ValueError:
            continue
        if not guard_names(tree) - set(rs.inputs):
            trees.append(tree)
    return trees


def _witness(a, b, rules=()):
    """An assignment of the inputs that makes both guards true and keeps the input
    rules, or None. Returns 'too many' when there are more inputs than MAX_GUARD_INPUTS."""
    found = _assignments(guard_names(a) | guard_names(b), rules)
    if found == "too many":
        return "too many"
    for values in found:
        if eval_guard(a, values) and eval_guard(b, values):
            return values
    return None


def _check_guards(rs, add):
    """N00 for unreadable guard and priority lines; N17 for events that can hold
    on the same step from one state and lead to different next states."""
    gline = rs.header_lines.get("Guards", 1)
    if rs.guards and not rs.inputs:
        add(Finding("N00", "error", gline, "Guards", "guards need an Inputs header."))
    trees = {}
    for event, (text, line) in rs.guards.items():
        if rs.events and event not in rs.events:
            add(Finding("N00", "error", line, event, f"the guard names '{event}', which isn't in Events."))
            continue
        try:
            tree = parse_guard(text)
        except ValueError as e:
            add(Finding("N00", "error", line, event, f"the guard can't be read: {e}."))
            continue
        unknown = sorted(guard_names(tree) - set(rs.inputs))
        if unknown:
            add(Finding("N00", "error", line, event,
                        f"the guard uses {', '.join(unknown)}, which isn't in Inputs."))
            continue
        trees[event] = tree
    for state, (order, line) in rs.priorities.items():
        if state not in rs.states:
            add(Finding("N00", "error", line, state, f"Priorities names '{state}', which isn't in States."))
        for event in order:
            if event not in rs.events:
                add(Finding("N00", "error", line, state,
                            f"Priorities names '{event}', which isn't in Events."))
        repeated = sorted({e for e in order if order.count(e) > 1})
        if repeated:
            add(Finding("N19", "warning", line, state,
                        f"the priority line names {', '.join(repeated)} more than once; "
                        "name each event once, in the order it wins."))
    for state, line, first in rs.priority_repeats:
        add(Finding("N19", "warning", line, state,
                    f"a second priority line for {state}; the first, on line {first}, is the one "
                    "that counts. Put the order on one line."))
    rules = _check_input_rules(rs, add)
    if not rs.guards:
        return
    for event in rs.events:
        if event not in rs.guards:
            add(Finding("N17", "warning", gline, event,
                        f"the event '{event}' has no guard, so overlaps with it can't be checked."))

    for row in rs.table:
        if row.next != "n/a" or row.event not in trees:
            continue
        w = _witness(trees[row.event], trees[row.event], rules)
        if w == "too many":
            count = len(_with_rules(guard_names(trees[row.event]), rules)[0])
            add(NotExact("N18", "warning", row.line, f"{row.state} | {row.event}",
                         f"not checked: the row says n/a, but the guard of '{row.event}' and the input "
                         f"rules use {count} inputs, more than the {MAX_GUARD_INPUTS} the checker tries, "
                         "so it can't tell whether the event can happen here."))
        elif w is not None:
            shown = ", ".join(f"{k} {'true' if v else 'false'}" for k, v in w.items()) or "always"
            add(Finding("N18", "warning", row.line, f"{row.state} | {row.event}",
                        f"the row says n/a, but '{row.event}' can happen in {row.state}, for example "
                        f"when {shown}, and then no next state is given. Say what happens, "
                        "or narrow the guard so the event can't happen here."))

    for state in rs.states:
        _check_state_steps(rs, state, trees, add, rules)


def _check_input_rules(rs, add):
    """N00 for input rules that can't be read; N21 when the rules can't all hold.
    Returns the rules that can be read, as trees."""
    if not rs.input_rules:
        return []
    if not rs.inputs:
        add(Finding("N00", "error", rs.header_lines.get("Input rules", 1), "Input rules",
                    "input rules need an Inputs header."))
        return []
    trees = []
    for text, line in rs.input_rules:
        condition, fields, bad = split_rule(text)
        for part in bad:
            add(Finding("N00", "error", line, "Input rules",
                        f"after the condition, write 'source: ...' or 'why: ...', not '{part[:40]}'."))
        if not fields.get("source"):
            add(Finding("N22", "warning", line, "Input rules",
                        f"the input rule '{condition}' has no source. A rule is a claim about the "
                        "world, and a wrong one hides real clashes: say who or what it comes from, "
                        "as in '| source: site safety officer'."))
        for m in BRACKET.finditer(fields.get("source", "") + " " + fields.get("why", "")):
            add(Finding("N15", "info", line, "Input rules", f"open value in an input rule: [{m.group(1)}]"))
        try:
            tree = parse_guard(condition)
        except ValueError as e:
            add(Finding("N00", "error", line, "Input rules", f"the input rule can't be read: {e}."))
            continue
        unknown = sorted(guard_names(tree) - set(rs.inputs))
        if unknown:
            add(Finding("N00", "error", line, "Input rules",
                        f"the input rule uses {', '.join(unknown)}, which isn't in Inputs."))
            continue
        trees.append(tree)
    names = set().union(*[guard_names(t) for t in trees]) if trees else set()
    if len(names) > MAX_GUARD_INPUTS:
        add(NotExact("N21", "warning", rs.header_lines.get("Input rules", 1), "Input rules",
                     f"not checked: the input rules use {len(names)} inputs, more than the "
                     f"{MAX_GUARD_INPUTS} the checker tries, so it can't tell whether they can all "
                     "hold at once."))
    elif trees and _assignments(names, trees) == []:
        add(Finding("N21", "warning", rs.header_lines.get("Input rules", 1), "Input rules",
                    "the input rules can't all hold at once, so no step is possible. "
                    "Check each rule against the others."))
    return trees


def _target(row):
    return row.state if row.next == "Same" else row.next


def _beats(order, a, b):
    """True when event a beats event b in a state whose priority line is `order`."""
    return a in order and b in order and order.index(a) < order.index(b)


def _shown(values):
    return ", ".join(f"{k} {'true' if v else 'false'}" for k, v in values.items()) or "always"


def _clash_finding(state, a, b, values):
    ra = f" ({', '.join(a.refs)})" if a.refs else ""
    rb = f" ({', '.join(b.refs)})" if b.refs else ""
    return Finding("N17", "error", b.line, f"{state} | {a.event} + {b.event}",
                   f"'{a.event}' goes to {a.next}{ra} and '{b.event}' to {b.next}{rb}, "
                   f"and both can hold on one step with no event that beats them, for example "
                   f"when {_shown(values)}. Say which wins under Priorities, or narrow a guard.")


def _check_state_steps(rs, state, trees, add, rules=()):
    """N17 for one state. Version 0.4 checks each step exactly: it tries every
    assignment of the inputs the state's guards use, and reports two rows only when both
    events hold, no holding event beats either, and they lead to different next states.
    A clash that a higher event always settles is not reported. Above MAX_GUARD_INPUTS
    inputs in one state, it checks pairs as version 0.2 did, and says so."""
    rows = [r for r in rs.table if r.state == state and r.event in trees and r.next != "n/a"]
    definite = [r for r in rows if not BRACKET.fullmatch(r.next)]
    order = rs.priorities.get(state, ([], 0))[0]
    names = set().union(*[guard_names(trees[r.event]) for r in rows]) if rows else set()
    pairs = [(a, b) for i, a in enumerate(definite) for b in definite[i + 1:]
             if _target(a) != _target(b) and not _beats(order, a.event, b.event)
             and not _beats(order, b.event, a.event)]
    if not pairs:
        return
    steps = _assignments(names, rules)
    if steps == "too many":
        count = len(_with_rules(names, rules)[0])
        add(NotExact("N17", "warning", rs.header_lines.get("State table", 1), state,
                     f"not checked on every step: the guards in {state} use {count} inputs, more than "
                     f"the {MAX_GUARD_INPUTS} the checker tries together, so it checked one pair of "
                     "events at a time. A pair it couldn't check has its own warning, and a clash "
                     "that a third event always settles may still be reported. Use fewer inputs in "
                     f"{state}, or split the state."))
        _check_state_pairs(state, definite, order, trees, add, rules)
        return
    found = {}
    for values in steps:
        hold = {r.event for r in rows if eval_guard(trees[r.event], values)}
        top = {e for e in hold if not any(_beats(order, o, e) for o in hold)}
        for a, b in pairs:
            if (a.line, b.line) not in found and a.event in top and b.event in top:
                found[(a.line, b.line)] = (a, b, values)
        if len(found) == len(pairs):
            break
    for a, b in pairs:
        if (a.line, b.line) in found:
            add(_clash_finding(state, *found[(a.line, b.line)]))


def _check_state_pairs(state, definite, order, trees, add, rules=()):
    """N17 as version 0.2 checks it: one pair of rows at a time, ignoring third events.
    It finds every clash the exact check would, among the pairs whose own guards use at
    most MAX_GUARD_INPUTS inputs, and it can add clashes that a third event settles."""
    for i, a in enumerate(definite):
        for b in definite[i + 1:]:
            if _target(a) == _target(b):
                continue
            if a.event in order and b.event in order:
                continue
            w = _witness(trees[a.event], trees[b.event], rules)
            if w == "too many":
                add(NotExact("N17", "warning", b.line, f"{state} | {a.event} + {b.event}",
                             f"the two guards use more than {MAX_GUARD_INPUTS} inputs; "
                             "overlap not checked."))
            elif w is not None:
                add(_clash_finding(state, a, b, w))


# ---------------------------------------------------------------- ambiguity score (0.4, proposed)

AMBIGUITY_BUDGET = 2_000_000   # steps tried per state before the score gives up on it


def ambiguity(rs):
    """How many bits of the state table's behaviour the set leaves open.

    A resolution picks a next state for every row whose next state is an open value, and
    an order of the events that keeps the state's priority line; on each step the first
    happening event in that order decides, and a step with no event keeps the state. A
    state's share is log2 of the number of different ways its steps can come out across
    resolutions, over every assignment of the inputs its guards use. The set's score is
    the sum. It is 0 exactly when every resolution gives the same behaviour.

    Returns {"bits": float or None, "states": {state: bits}, "not_computed": {state: why},
    "reason": why the score can't be given at all, or None}.
    """
    import math
    out = {"bits": None, "states": {}, "not_computed": {}, "reason": None}
    if not rs.table:
        out["reason"] = "the set has no state table"
        return out
    if not rs.guards:
        out["reason"] = "the set has no guards"
        return out
    trees = {}
    for event, (text, _) in rs.guards.items():
        try:
            tree = parse_guard(text)
        except ValueError:
            continue
        if not guard_names(tree) - set(rs.inputs):
            trees[event] = tree
    missing = [e for e in rs.events if e not in trees]
    if missing:
        out["reason"] = f"{', '.join(missing)} {'has' if len(missing) == 1 else 'have'} no readable guard"
        return out
    total = 0.0
    rules = rule_trees(rs)
    for state in rs.states:
        n, why = _state_outcomes(rs, state, trees, rules)
        if n is None:
            out["not_computed"][state] = why
            continue
        bits = math.log2(n)
        out["states"][state] = round(bits, 2)
        total += bits
    if not out["not_computed"]:
        out["bits"] = round(total, 2)
    return out


def _state_outcomes(rs, state, trees, rules=()):
    """The number of different behaviours one state's steps can have, or (None, why)."""
    import itertools
    rows = [r for r in rs.table if r.state == state and r.event in trees and r.next != "n/a"]
    if not rows:
        return 1, None
    order = rs.priorities.get(state, ([], 0))[0]
    steps = _assignments(set().union(*[guard_names(trees[r.event]) for r in rows]), rules)
    if steps == "too many":
        return None, f"its guards use more than {MAX_GUARD_INPUTS} inputs"
    by_event = {r.event: r for r in rows}
    tops = []
    for values in steps:
        hold = [r.event for r in rows if eval_guard(trees[r.event], values)]
        tops.append(tuple(e for e in hold if not any(_beats(order, o, e) for o in hold)))
    # Only the order of events that tie at the top of some step matters.
    contested = sorted({e for t in tops if len(t) > 1 for e in t},
                       key=lambda e: [r.event for r in rows].index(e))
    opened = sorted({e for t in tops for e in t if BRACKET.fullmatch(by_event[e].next)},
                    key=lambda e: [r.event for r in rows].index(e))
    orders = [p for p in itertools.permutations(contested)
              if all(not _beats(order, b, a) for i, a in enumerate(p) for b in p[i + 1:])]
    choices = list(itertools.product(rs.states, repeat=len(opened)))
    if len(orders) * len(choices) * len(tops) > AMBIGUITY_BUDGET:
        return None, "it has too many ways to settle to count"
    seen = set()
    for p in orders:
        rank = {e: i for i, e in enumerate(p)}
        winners = tuple(min(t, key=lambda e: rank.get(e, -1)) if t else None for t in tops)
        for combo in choices:
            pick = dict(zip(opened, combo))

            def nxt(e):
                if e is None:
                    return state
                if e in pick:
                    return pick[e]
                return _target(by_event[e])

            seen.add(tuple(nxt(e) for e in winners))
    return len(seen), None


def ambiguity_line(rs):
    """One line for the report, or None when the set has no guards."""
    if not rs.guards:
        return None
    a = ambiguity(rs)
    if a["reason"]:
        return f"Ambiguity: not computed, because {a['reason']}."
    if a["not_computed"]:
        why = "; ".join(f"{s}: {w}" for s, w in a["not_computed"].items())
        return f"Ambiguity: not computed for every state ({why})."
    if not a["bits"]:
        return "Ambiguity: 0 bits left open in the state table."
    shares = ", ".join(f"{s} {b:.2f}" for s, b in a["states"].items() if b)
    return f"Ambiguity: {a['bits']:.2f} bits left open in the state table ({shares})."


# ---------------------------------------------------------------- rules

def check(rs):
    findings = list(rs.problems)
    add = findings.append

    seen = {}
    for r in rs.requirements:
        where = r.id or "(no ID)"
        text = r.get("Text")
        tline = r.field_lines.get("Text", r.line)

        # N10 unique IDs
        if not r.id:
            add(Finding("N10", "error", r.line, where, "the requirement has no ID."))
        elif r.id in seen:
            add(Finding("N10", "error", r.line, where,
                        f"ID used twice; first on line {seen[r.id]}."))
        else:
            seen[r.id] = r.line

        # N09 risk and required fields
        risk = r.get("Risk")
        if risk and risk not in RISKS:
            add(Finding("N09", "error", r.field_lines.get("Risk", r.line), where,
                        f"Risk must be Low, Medium or High, not '{risk}'."))
        needed = REQUIRED_FIELDS.get(risk, REQUIRED_FIELDS["Low"])
        missing = [f for f in needed if not r.get(f)]
        if missing:
            add(Finding("N09", "error", r.line, where,
                        f"missing {', '.join(missing)} (needed at risk {risk or 'unknown'})."))

        if not text:
            continue
        plain = _strip_brackets(text)

        # N01 exactly one "shall"
        shalls = len(re.findall(r"\bshall\b", plain, re.IGNORECASE))
        if shalls != 1:
            hint = "split it into one requirement per 'shall'" if shalls > 1 else \
                "state the response with 'shall'"
            add(Finding("N01", "error", tline, where, f"{shalls} 'shall' found; {hint}."))

        # N02 starts with a pattern keyword or the system's name
        first = plain.split()[0] if plain.split() else ""
        if first.upper() in KEYWORD_PATTERN and first not in KEYWORD_PATTERN:
            add(Finding("N02", "warning", tline, where,
                        f"write the keyword in capitals: '{first.upper()}'."))
        elif first not in KEYWORD_PATTERN:
            rest = plain[len(first):].lstrip() if first in ARTICLES else plain
            if not any(re.match(rf"{re.escape(s)}\b", rest) for s in rs.systems):
                names = ", ".join(rs.systems) or "the System header"
                add(Finding("N02", "error", tline, where,
                            f"start with WHEN, WHILE, IF or WHERE, or with the system's name ({names})."))

        # N03 IF needs THEN, THEN needs IF
        has_if = re.search(r"\bIF\b", plain) is not None
        has_then = re.search(r"\bTHEN\b", plain) is not None
        if has_if and not has_then:
            add(Finding("N03", "error", tline, where, "IF with no THEN."))
        if has_then and not has_if:
            add(Finding("N03", "error", tline, where, "THEN with no IF."))

        # N04 Pattern field is valid and matches the keywords
        pattern = r.get("Pattern")
        pline = r.field_lines.get("Pattern", tline)
        if pattern and pattern not in PATTERNS:
            add(Finding("N04", "error", pline, where,
                        f"Pattern must be one of {', '.join(PATTERNS)}, not '{pattern}'."))
        elif pattern:
            found = detected_pattern(plain)
            if found != pattern:
                add(Finding("N04", "warning", pline, where,
                            f"Pattern says {pattern} but the text reads as {found}."))

        # N05 watch-list words
        lower = plain.lower()
        for word in WATCH_LIST:
            if re.search(rf"(?<![\w-]){re.escape(word)}(?![\w-])", lower):
                add(Finding("N05", "warning", tline, where,
                            f"'{word}' can't be tested; give a number or a definition."))

        # N06 pronouns
        for word in PRONOUNS:
            if re.search(rf"\b{word}\b", lower):
                add(Finding("N06", "warning", tline, where,
                            f"pronoun '{word}'; name the thing again."))

        # N07 capitalized words must be glossary terms
        leftover = _remove_terms(plain, rs)
        keywords = set(KEYWORD_PATTERN) | {"THEN"}
        tokens = leftover.split()
        if tokens and tokens[0] in ARTICLES:
            leftover = leftover.replace(tokens[0], " ", 1)
        reported = set()
        for m in re.finditer(r"(?<![\w-])[A-Z][\w-]*(?:\s+[A-Z][\w-]*)*", leftover):
            words = [w for w in m.group(0).split() if w not in keywords]
            phrase = " ".join(words)
            if phrase and phrase not in reported:
                reported.add(phrase)
                add(Finding("N07", "error", tline, where,
                            f"'{phrase}' is capitalized but isn't in the glossary."))

        # N08 every number has a unit
        units = set(DEFAULT_UNITS) | set(rs.units)
        for m in NUMBER.finditer(plain):
            if m.group(2) == "%":
                continue
            after = plain[m.end():].lstrip()
            token = re.match(r"[^\s,.;:)]+", after)
            if not token or token.group(0) not in units:
                add(Finding("N08", "error", tline, where,
                            f"the number {m.group(1)} has no unit."))

        # N16 Terms field lists glossary terms only
        for term in _split_list(r.get("Terms")):
            if term.lower() == "none":
                continue
            if term not in rs.glossary and term not in rs.systems:
                add(Finding("N16", "warning", r.field_lines.get("Terms", tline), where,
                            f"Terms lists '{term}', which isn't in the glossary."))

    # N11 high-risk requirements appear in the state table
    referenced = {ref for row in rs.table for ref in row.refs}
    for r in rs.requirements:
        if r.get("Risk") != "High":
            continue
        table_field = r.get("Table").lower()
        if r.id in referenced or table_field.startswith("none"):
            continue
        add(Finding("N11", "error", r.line, r.id,
                    "high-risk requirement is in no state table row; add it, "
                    "or write 'Table: none' with the reason."))

    # N12 to N14 state table
    if rs.table or rs.states or rs.events:
        _check_table(rs, add)

    # N00 and N17 guards and priorities (0.2); N21 and N22 input rules (0.4)
    if rs.inputs or rs.guards or rs.priorities or rs.input_rules:
        _check_guards(rs, add)

    # N20 a state table whose clashes can't be checked, because no event has a guard (0.3)
    if rs.table and not rs.guards:
        diverging = _diverging_states(rs)
        if diverging:
            shown = ", ".join(diverging[:3]) + (" and others" if len(diverging) > 3 else "")
            add(Finding("N20", "warning", rs.header_lines.get("State table", 1), "State table",
                        f"the set has no guards, so the checker can't tell whether two events can "
                        f"happen on the same step; in {shown}, events lead to different next states. "
                        "Give each event a guard (section 4.5) so clashes are checked."))

    # N15 open values, listed as questions
    for r in rs.requirements:
        for name, value in r.fields.items():
            for m in BRACKET.finditer(value):
                add(Finding("N15", "info", r.field_lines.get(name, r.line), r.id,
                            f"open value in {name}: [{m.group(1)}]"))
    for row in rs.table:
        for part in (row.next, row.note):
            for m in BRACKET.finditer(part):
                add(Finding("N15", "info", row.line, f"{row.state} | {row.event}",
                            f"open value in the state table: [{m.group(1)}]"))

    known = {r.id for r in rs.requirements}
    for row in rs.table:
        for ref in row.refs:
            if ref not in known:
                add(Finding("N12", "error", row.line, f"{row.state} | {row.event}",
                            f"the row names {ref}, which isn't a requirement in this set."))

    findings.sort(key=lambda f: (f.line, f.rule))
    return findings


def _diverging_states(rs):
    """States with two rows that lead to different next states, n/a and open values left out."""
    found = []
    for state in rs.states:
        targets = {state if r.next == "Same" else r.next for r in rs.table
                   if r.state == state and r.next != "n/a" and not BRACKET.fullmatch(r.next)}
        if len(targets) > 1:
            found.append(state)
    return found


def _check_table(rs, add):
    if not rs.states or not rs.events:
        add(Finding("N12", "error", rs.header_lines.get("State table", 1), "State table",
                    "a state table needs States and Events headers."))
        return
    cells = {}
    for row in rs.table:
        where = f"{row.state} | {row.event}"
        if row.state not in rs.states:
            add(Finding("N12", "error", row.line, where, f"'{row.state}' isn't in States."))
        if row.event not in rs.events:
            add(Finding("N12", "error", row.line, where, f"'{row.event}' isn't in Events."))
        nxt = row.next
        if not (nxt in rs.states or nxt in ("Same", "n/a") or BRACKET.fullmatch(nxt)):
            add(Finding("N12", "error", row.line, where,
                        f"next state '{nxt}' must be a state, Same, n/a or an open value in brackets."))
        key = (row.state, row.event)
        if key in cells:
            add(Finding("N12", "error", row.line, where,
                        f"this cell is already filled on line {cells[key].line}."))
        else:
            cells[key] = row
    table_line = rs.header_lines.get("State table", 1)
    for state in rs.states:
        for event in rs.events:
            if (state, event) not in cells:
                add(Finding("N13", "error", table_line, f"{state} | {event}",
                            "empty cell: say what happens, or write Same, n/a or an open value."))
        exits = [row for row in rs.table
                 if row.state == state and row.next in rs.states and row.next != state]
        if not exits:
            add(Finding("N14", "error", table_line, state,
                        "no event leads out of this state."))


# ---------------------------------------------------------------- report

def check_text(text):
    return check(parse(text))


def report(path, findings, rs=None):
    lines = [f.as_text(path) for f in findings]
    extra = ambiguity_line(rs) if rs is not None else None
    if extra:
        lines.append(extra)
    counts = {s: sum(1 for f in findings if f.severity == s) for s in SEVERITIES}
    lines.append(f"{counts['error']} errors, {counts['warning']} warnings, "
                 f"{counts['info']} open values")
    return "\n".join(lines)


def gate(rs, findings, require_exact=False, max_ambiguity=None):
    """One line for each optional limit the set doesn't meet; an empty list when it meets all.

    A state table whose score can't be given fails max_ambiguity, since nothing shows
    that it is under the limit. A set with no state table has nothing to score."""
    failed = []
    if require_exact:
        gaps = [f for f in findings if isinstance(f, NotExact)]
        if gaps:
            shown = "; ".join(f"{f.rule} {f.where}" for f in gaps)
            failed.append(f"Not exact: {len(gaps)} part{'s' if len(gaps) > 1 else ''} of the check "
                          f"used more than {MAX_GUARD_INPUTS} inputs ({shown}).")
    if max_ambiguity is not None and rs.table:
        score = ambiguity(rs)
        if score["bits"] is None:
            failed.append(f"Too ambiguous: the limit is {max_ambiguity:g} bits, and the score can't be "
                          f"given. {ambiguity_line(rs) or 'Ambiguity: not computed, because ' + score['reason'] + '.'}")
        elif score["bits"] > max_ambiguity:
            shares = ", ".join(f"{s} {b:.2f}" for s, b in score["states"].items() if b)
            failed.append(f"Too ambiguous: {score['bits']:.2f} bits left open, and the limit is "
                          f"{max_ambiguity:g} ({shares}).")
    return failed


def read_bits(value):
    """The limit given to --max-ambiguity, a number of bits from 0 up. Raises ValueError."""
    try:
        bits = float(value)
    except (TypeError, ValueError):
        bits = -1
    if not 0 <= bits < float("inf"):
        raise ValueError(f"--max-ambiguity needs a number of bits, 0 or more, not '{value or ''}'.")
    return bits


USAGE = ("python notation/reqcheck.py FILE.tenet [--json | --ambiguity] "
         "[--max-ambiguity BITS] [--require-exact] [--strict]")
FLAGS = ("--json", "--ambiguity", "--require-exact", "--strict")


def main(argv):
    args, limit, problem = [], None, None
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--max-ambiguity":
            i += 1
            try:
                limit = read_bits(argv[i] if i < len(argv) else None)
            except ValueError as e:
                problem = str(e)
        elif arg.startswith("--") and arg not in FLAGS:
            problem = f"Unknown option {arg}."
        elif not arg.startswith("--"):
            args.append(arg)
        i += 1
    if len(args) != 1 or problem:
        if problem:
            print(problem, file=sys.stderr)
        print(f"Usage: {USAGE}")
        return 2
    strict = "--strict" in argv
    if strict and limit is None:
        limit = 0
    path = args[0]
    with open(path, encoding="utf-8") as f:
        rs = parse(f.read())
    findings = check(rs)
    if "--ambiguity" in argv:
        print(json.dumps(ambiguity(rs), indent=2))
    elif "--json" in argv:
        print(json.dumps([f.__dict__ for f in findings], indent=2))
    else:
        print(report(path, findings, rs))
    failed = gate(rs, findings, strict or "--require-exact" in argv, limit)
    for line in failed:     # on stderr, so --json stays readable by a program
        print(line, file=sys.stderr)
    return 1 if failed or any(f.severity == "error" for f in findings) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
