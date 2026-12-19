"""Check a requirement set written in the workbook notation.

Usage, from the repository root:

    python notation/reqcheck.py FILE.tenet [--json]

The notation and every rule below are described in the open spec,
"Requirements notation: open spec, version 0.1". The rules are fixed: the
checker uses no AI model, so the same file always gets the same findings.

Exit code: 1 if there is at least one error, otherwise 0.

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

NOTATION_VERSION = "0.1"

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


# ---------------------------------------------------------------- parsing

HEADER_LISTS = ("Glossary", "Units", "States", "Events", "State table")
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
            elif section in ("Units", "States", "Events"):
                target = {"Units": rs.units, "States": rs.states, "Events": rs.events}[section]
                target.extend(_split_list(body))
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
            if value and name in ("Units", "States", "Events"):
                {"Units": rs.units, "States": rs.states, "Events": rs.events}[name].extend(_split_list(value))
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


def report(path, findings):
    lines = [f.as_text(path) for f in findings]
    counts = {s: sum(1 for f in findings if f.severity == s) for s in SEVERITIES}
    lines.append(f"{counts['error']} errors, {counts['warning']} warnings, "
                 f"{counts['info']} open values")
    return "\n".join(lines)


def main(argv):
    args = [a for a in argv if not a.startswith("--")]
    if len(args) != 1:
        print(__doc__.strip().splitlines()[2].strip())
        return 2
    path = args[0]
    with open(path, encoding="utf-8") as f:
        findings = check_text(f.read())
    if "--json" in argv:
        print(json.dumps([f.__dict__ for f in findings], indent=2))
    else:
        print(report(path, findings))
    return 1 if any(f.severity == "error" for f in findings) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
