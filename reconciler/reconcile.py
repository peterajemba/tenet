"""Reconcile requirement sets written in Tenet.

Usage, from the repository root:

    python reconciler/reconcile.py FILE.tenet [FILE.tenet ...]
        [--answers ANSWERS.txt] [--ask] [--out MERGED.tenet]
        [--questions BUILDER_QUESTIONS.txt ...] [--glossary GLOSSARY.txt]
        [--render report|questions|notation|text|diagram|scores]
        [--max-ambiguity BITS] [--require-exact] [--strict]

The reconciler:

1. reads one or more sets, even small ones with a few requirements each,
2. merges them into one model, and turns every clash between them into a
   question (two meanings for a term, two texts for an ID, two answers for
   the same state table cell, two requirements that give different
   responses under the same condition),
3. runs the notation checker on the model and turns what only the owner can
   settle into more questions (open values, undefined terms, missing fields,
   numbers with no unit, vague words, empty state table cells),
4. folds in the answers from an answers file, and goes round again until
   nothing more can be settled,
5. renders the model at any time as notation, as full requirements text, or
   as a state diagram, with scores from the checker's fixed rules.

The answers file holds one answer per line, "KEY = answer". Every question
shows its KEY. With --ask, the reconciler asks each open question in turn and
writes your answers to the answers file, then goes round again.

Everything is fixed rules. No AI model takes part, so the same files and
answers always give the same result.

A builder, a person or an agent writing code from a set, can write down the
decisions it had to make in a questions file, in the same "KEY = answer" form,
with an optional indented "why:" line under an entry. With --questions, the
reconciler shows each one beside the question it answers, flags builder answers
that differ from the owner's, and lists decisions the set doesn't ask about
(keys that start "ask:"). It never applies a builder's answer: the owner does.

Two teams often name one thing two ways. With --glossary, the reconciler reads
a file of "canonical: alias1, alias2" lines and compares requirements as if
every alias were its canonical phrase, so "WHEN the door opens" and "WHEN the
Gate is opened" can meet in one overlap question. The words are looked up, never
guessed, and nothing is rewritten: questions and merged sets keep each
requirement's own wording.

Exit code: 0, whatever the report says. With --require-exact, 1 when the merged
set has a state, a row or input rules with more than 16 inputs, so that part of
the check wasn't done on every step. With --max-ambiguity BITS, 1 when the merged
state table leaves more than BITS bits open, or the score can't be given. With
--strict, 1 for either of these with a limit of 0 bits, and also when a question
is still open or the checker finds an error in the merged set.

The reconciler can tell you that a set is well formed and where it needs the
owner. It can't tell you that it is right.
"""
import os
import re
import sys
from dataclasses import dataclass, field

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "notation"))

import reqcheck  # noqa: E402
from reqcheck import Requirement, RequirementSet, TableRow  # noqa: E402

FIELD_ORDER = ("ID", "Text", "Pattern", "Terms", "Measures", "Source", "Why",
               "Risk", "Table", "Verify")
MAX_ROUNDS = 20


@dataclass
class Question:
    key: str
    kind: str
    prompt: str
    options: list = field(default_factory=list)

    def as_text(self):
        lines = [f"[{self.key}]", f"  {self.prompt}"]
        for n, option in enumerate(self.options, start=1):
            lines.append(f"  {n}. {option}")
        return "\n".join(lines)


@dataclass
class Result:
    model: RequirementSet
    questions: list
    changes: list
    used: set
    unused: list
    findings: list
    waiting: list = field(default_factory=list)   # answers read but not applied, and why


# ---------------------------------------------------------------- answers file

def read_answers(path):
    answers = {}
    if not path or not os.path.exists(path):
        return answers
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if not line.strip() or line.lstrip().startswith("#") or " = " not in line:
                continue
            key, answer = line.split(" = ", 1)
            answers[key.strip()] = answer.strip()
    return answers


# Questions about a pair (overlap, duplicate, guard-overlap) name the pair in
# the order the sets were read, so the same question can come out as A+B or
# B+A. An answer written under either order counts.
PAIR_KINDS = ("overlap", "duplicate", "guard-overlap")


def _swapped_key(key):
    kind, _, rest = key.partition(":")
    if kind not in PAIR_KINDS:
        return None
    head, bar, pair = rest.rpartition("|")
    a, plus, b = pair.partition("+")
    if not plus:
        return None
    return f"{kind}:{head}{bar}{b}+{a}"


def _swap_names(text, a, b):
    """Exchange the two names in an option, such as 'R4 wins' and 'R12 wins'."""
    if text == a:
        return b
    if text == b:
        return a
    if text.startswith(a + " "):
        return b + text[len(a):]
    if text.startswith(b + " "):
        return a + text[len(b):]
    return text


def find_answer(answers, q):
    """Return (the key the answer was written under, the answer), or (None, None).

    An answer given as an option's number under the other order of a pair is
    turned into that option's text, so it keeps the meaning its writer saw."""
    if q.key in answers:
        return q.key, answers[q.key]
    other = _swapped_key(q.key)
    if other is None or other not in answers:
        return None, None
    answer = answers[other].strip()
    if answer.isdigit() and q.options:
        pair = q.key.partition(":")[2].rpartition("|")[2]
        a, _, b = pair.partition("+")
        seen_by_writer = [_swap_names(o, a, b) for o in q.options]
        n = int(answer)
        if 1 <= n <= len(seen_by_writer):
            answer = seen_by_writer[n - 1]
    return other, answer


def append_answer(path, key, answer):
    with open(path, "a", encoding="utf-8") as f:
        f.write(f"{key} = {answer}\n")


def _choice(answer, options):
    """An answer may be an option's number or its text. Returns the option, or None."""
    a = answer.strip()
    if a.isdigit() and 1 <= int(a) <= len(options):
        return options[int(a) - 1]
    for option in options:
        if a.lower() == option.lower():
            return option
    return None


def _skipped(answer):
    return not answer.strip() or answer.strip().lower() == "skip"


def _rule_line(condition, fields):
    """An input rule line from its condition and fields, source first."""
    parts = [condition] + [f"{k}: {fields[k]}" for k in ("source", "why") if fields.get(k)]
    parts += [f"{k}: {v}" for k, v in fields.items() if k not in ("source", "why") and v]
    return " | ".join(parts)


# ---------------------------------------------------------------- builder questions (0.4)

@dataclass
class BuilderNote:
    key: str
    assumed: str
    why: str
    source: str
    line: int
    status: str = "new"      # open, answered, agreed or new, set by match_builder_notes
    owner: str = ""          # the owner's answer, when the question was answered


def read_questions(path):
    """Read a builder's questions file: 'KEY = what the builder assumed', each
    optionally followed by an indented 'why: ...' line."""
    notes = []
    with open(path, encoding="utf-8") as f:
        for number, raw in enumerate(f, start=1):
            line = raw.rstrip("\n")
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            if raw[:1] in (" ", "\t"):
                body = line.strip()
                if notes and body.lower().startswith("why:"):
                    extra = body[4:].strip()
                    notes[-1].why = (notes[-1].why + " " + extra).strip()
                continue
            if " = " not in line:
                continue
            key, assumed = line.split(" = ", 1)
            notes.append(BuilderNote(key.strip(), assumed.strip(), "", os.path.basename(path), number))
    return notes


def match_builder_notes(result, answers, notes):
    """Mark each note: open (it answers an open question), answered (the owner answered
    that question another way), agreed (the owner gave the same answer), or new (the
    reconciler asks no such question). Returns the notes."""
    open_keys = {}
    for q in result.questions:
        open_keys[q.key] = q
        other = _swapped_key(q.key)
        if other:
            open_keys[other] = q
    for n in notes:
        if n.key in open_keys:
            n.status = "open"
            continue
        written = n.key if n.key in result.used else _swapped_key(n.key)
        if written and written in result.used:
            n.owner = answers.get(written, "")
            n.status = "agreed" if _norm(n.owner) == _norm(n.assumed) else "answered"
    return notes


def render_builder_notes(notes):
    if not notes:
        return []
    out = ["", "From builders (shown, never applied; the owner decides):"]

    def line(n):
        why = f" Why: {n.why}" if n.why else ""
        return f"  [{n.key}] assumed: {n.assumed}.{why} ({n.source}, line {n.line})"

    groups = (("open", "Open questions a builder answered:"),
              ("answered", "Builder answers that differ from the owner's:"),
              ("new", "Decisions the set doesn't ask about:"))
    for status, title in groups:
        chosen = [n for n in notes if n.status == status]
        if chosen:
            out += ["", title]
            for n in chosen:
                out.append(line(n) if status != "answered" else
                           line(n) + f" The owner's answer: {n.owner}.")
    agreed = sum(1 for n in notes if n.status == "agreed")
    if agreed:
        out += ["", f"Builder answers that match the owner's: {agreed}"]
    return out


# ---------------------------------------------------------------- glossary of aliases

ARTICLE = re.compile(r"\b(the|a|an|every|each|all)\b\s*", re.IGNORECASE)


def _norm_phrase(text):
    """A phrase as the reconciler compares it: no articles, lower case, single spaces."""
    return re.sub(r"\s+", " ", ARTICLE.sub("", text)).lower().strip()


def parse_glossary(text, name="glossary"):
    """Read 'canonical: alias1, alias2' lines into {alias: canonical}, both normalized.

    Every canonical phrase maps to itself, so a longer canonical phrase is matched
    before an alias inside it. Raises ValueError, naming the line, for a line that
    can't be read and for a phrase that would stand for two things."""
    aliases, lines = {}, {}
    entries = []
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        canonical, colon, rest = line.partition(":")
        canonical = _norm_phrase(canonical)
        names = [_norm_phrase(a) for a in rest.split(",") if a.strip()]
        if not colon or not canonical or not names or not all(names):
            raise ValueError(f"{name}, line {number}: write 'canonical: alias1, alias2'.")
        entries.append((number, canonical, names))
    for number, canonical, _ in entries:
        aliases[canonical] = canonical
        lines.setdefault(canonical, number)
    for number, canonical, names in entries:
        for alias in names:
            known = aliases.get(alias)
            if known == canonical:
                continue
            if known == alias:
                raise ValueError(f"{name}, line {number}: '{alias}' is given as an alias of "
                                 f"'{canonical}', but line {lines[alias]} makes it a canonical "
                                 "phrase of its own.")
            if known is not None:
                raise ValueError(f"{name}, line {number}: '{alias}' is given as an alias of "
                                 f"'{canonical}', but line {lines[alias]} makes it an alias of "
                                 f"'{known}'.")
            aliases[alias] = canonical
            lines[alias] = number
    return aliases


def read_glossary(path):
    with open(path, encoding="utf-8") as f:
        return parse_glossary(f.read(), os.path.basename(path))


def _alias_pattern(aliases):
    """One pattern for every phrase, longest first, or None when there are none."""
    if not aliases:
        return None
    phrases = sorted(aliases, key=lambda p: (-len(p), p))
    return re.compile(r"(?<![\w-])(?:" + "|".join(re.escape(p) for p in phrases) + r")(?![\w-])")


def _canonical(phrase, aliases):
    """A normalized phrase with every alias replaced, in one pass, by its canonical
    phrase. Used to compare, never to write."""
    pattern = _alias_pattern(aliases)
    return pattern.sub(lambda m: aliases[m.group(0)], phrase) if pattern else phrase


# ---------------------------------------------------------------- merging

def _norm(text):
    return re.sub(r"\s+", " ", text.strip().rstrip(".")).lower()


def _copy_req(r, rid=None):
    new = Requirement(id=rid or r.id, line=r.line)
    new.fields = dict(r.fields)
    new.field_lines = dict(r.field_lines)
    if rid:
        new.fields["ID"] = rid
    return new


def merge(sets, answers, used):
    """Merge parsed sets into one model. Clashes become questions unless answered."""
    model = RequirementSet(version=reqcheck.NOTATION_VERSION)
    questions, changes = [], []

    def ask(q):
        written, answer = find_answer(answers, q)
        pick_one = q.kind in ("same-id", "duplicate")
        if written is None or _skipped(answer) or (pick_one and not _choice(answer, q.options)):
            questions.append(q)
            return None
        used.add(written)
        return answer

    for name, rs in sets:
        model.problems.extend(rs.problems)
        for s in rs.systems:
            if s not in model.systems:
                model.systems.append(s)
        for target, items in ((model.units, rs.units), (model.states, rs.states),
                              (model.events, rs.events), (model.inputs, rs.inputs)):
            for item in items:
                if item not in target:
                    target.append(item)
        for text, line in rs.input_rules:   # 0.4: every set's input rules hold
            # The same condition from two sets is kept once, with every source named.
            cond, fields, _ = reqcheck.split_rule(text)
            for i, (t, ln) in enumerate(model.input_rules):
                c2, f2, _ = reqcheck.split_rule(t)
                if _norm(c2) == _norm(cond):
                    if fields.get("source") and _norm(fields["source"]) not in _norm(f2.get("source", "")):
                        f2["source"] = ", ".join(x for x in (f2.get("source"), fields["source"]) if x)
                        if fields.get("why") and not f2.get("why"):
                            f2["why"] = fields["why"]
                        model.input_rules[i] = (_rule_line(c2, f2), ln)
                    break
            else:
                model.input_rules.append((text, line))

    # glossary: the same term with two meanings
    meanings = {}
    for name, rs in sets:
        for term, meaning in rs.glossary.items():
            meanings.setdefault(term, [])
            if all(_norm(meaning) != _norm(m) for m, _ in meanings[term]):
                meanings[term].append((meaning, name))
    for term, found in meanings.items():
        model.glossary[term] = found[0][0]
        if len(found) > 1:
            options = [m for m, _ in found]
            sources = ", ".join(n for _, n in found)
            answer = ask(Question(f"glossary:{term}", "glossary",
                                  f"'{term}' has {len(found)} meanings ({sources}). Which is right? "
                                  "Pick one, or write a new meaning.", options))
            if answer:
                chosen = _choice(answer, options) or answer
                model.glossary[term] = chosen
                changes.append(f"Glossary: '{term}' now means: {chosen}")

    # guards and priorities (0.2): the same event or state given two ways
    for attr, kind, ask_text in (
            ("guards", "guard-clash", "'{k}' has {n} guards ({src}). Which is right? Pick one, or write a new guard."),
            ("priorities", "priority-clash", "State {k} has {n} priority orders ({src}). Which is right?")):
        found = {}
        for name, rs in sets:
            for k, (value, line) in getattr(rs, attr).items():
                text = value if attr == "guards" else " > ".join(value)
                found.setdefault(k, [])
                if all(_norm(text) != _norm(t) for t, _, _ in found[k]):
                    found[k].append((text, line, name))
        for k, options in found.items():
            chosen = options[0][0]
            if len(options) > 1:
                texts = [t for t, _, _ in options]
                answer = ask(Question(f"{kind}:{k}", kind, ask_text.format(
                    k=k, n=len(options), src=", ".join(n for _, _, n in options)), texts))
                if answer:
                    chosen = _choice(answer, texts) or answer
                    changes.append(f"{attr.capitalize()[:-1] if attr == 'guards' else 'Priority'}: {k} is now {chosen}")
            if attr == "guards":
                model.guards[k] = (chosen, options[0][1])
            else:
                model.priorities[k] = ([e.strip() for e in chosen.split(">") if e.strip()], options[0][1])

    # state table: the same cell filled two ways
    cells = {}
    for name, rs in sets:
        for row in rs.table:
            cells.setdefault((row.state, row.event), []).append((row, name))
    for (state, event), rows in cells.items():
        first = rows[0][0]
        merged = TableRow(state, event, first.next, list(first.refs), first.note, first.line)
        nexts = []
        for row, name in rows:
            for ref in row.refs:
                if ref not in merged.refs:
                    merged.refs.append(ref)
            if row.note and not merged.note:
                merged.note = row.note
            if row.next not in nexts:
                nexts.append(row.next)
        if len(nexts) > 1:
            answer = ask(Question(f"cell-conflict:{state}|{event}", "cell-conflict",
                                  f"In state {state}, when '{event}' happens, the sets disagree "
                                  "on the next state. Which is right?", nexts))
            if answer:
                merged.next = _choice(answer, nexts) or answer
                changes.append(f"State table: {state} | {event} now goes to {merged.next}")
        model.table.append(merged)

    # requirements: the same ID with two texts, and the same text under two IDs
    by_id = {}
    for name, rs in sets:
        for r in rs.requirements:
            by_id.setdefault(r.id, []).append((r, name))
    for rid, found in by_id.items():
        base = _copy_req(found[0][0])
        model.requirements.append(base)
        extra = []
        for r, name in found[1:]:
            if _norm(r.get("Text")) == _norm(base.get("Text")):
                for fname, value in r.fields.items():
                    if fname not in base.fields or not base.get(fname):
                        base.fields[fname] = value
                continue
            extra.append((r, name))
        for n, (r, name) in enumerate(extra, start=2):
            options = ["first", "second", "both"]
            answer = ask(Question(f"same-id:{rid}:{n}", "same-id",
                                  f"{rid} has two texts. First ({found[0][1]}): "
                                  f"\"{base.get('Text')}\" Second ({name}): \"{r.get('Text')}\" "
                                  "Keep the first, the second, or both (the second gets a new ID)?",
                                  options))
            choice = _choice(answer, options) if answer else None
            if choice == "first":
                changes.append(f"{rid}: kept the first text")
            elif choice == "second":
                at = model.requirements.index(base)
                base = _copy_req(r)
                model.requirements[at] = base
                changes.append(f"{rid}: kept the second text")
            else:
                model.requirements.append(_copy_req(r, f"{rid}-{n}"))
                if choice == "both":
                    changes.append(f"{rid}: kept both; the second is now {rid}-{n}")

    _duplicates(model, ask, changes)
    return model, questions, changes


def _duplicates(model, ask, changes):
    seen = {}
    for r in list(model.requirements):
        key = _norm(r.get("Text"))
        if not key:
            continue
        if key in seen:
            first = seen[key]
            options = [first.id, r.id, "both"]
            answer = ask(Question(f"duplicate:{first.id}+{r.id}", "duplicate",
                                  f"{first.id} and {r.id} say the same thing. Which ID stays?",
                                  options))
            choice = _choice(answer, options) if answer else None
            if choice in (first.id, r.id):
                drop = r if choice == first.id else first
                model.requirements.remove(drop)
                changes.append(f"{drop.id} removed: same text as {choice}")
                if drop is first:
                    seen[key] = r
        else:
            seen[key] = r


# ---------------------------------------------------------------- questions from the model

CONDITION = re.compile(r"^(WHEN|WHILE|IF|WHERE)\s+(.*?),\s+(?:THEN\s+)?(.*)$")


def _condition(text, aliases=None):
    """(keyword, condition, response), normalized for comparison, or None."""
    m = CONDITION.match(re.sub(r"\s+", " ", text.strip()))
    if not m:
        return None
    clause = _norm_phrase(m.group(2))
    response = _norm_phrase(m.group(3)).rstrip(".")
    return m.group(1), _canonical(clause, aliases), _canonical(response, aliases)


def overlaps(model, aliases=None):
    """Pairs of requirements that give different responses under the same condition."""
    groups = {}
    for r in model.requirements:
        c = _condition(r.get("Text"), aliases)
        if c:
            groups.setdefault((c[0], c[1]), []).append((r, c[2]))
    pairs = []
    for items in groups.values():
        for i in range(len(items)):
            for j in range(i + 1, len(items)):
                if items[i][1] != items[j][1]:
                    pairs.append((items[i][0], items[j][0]))
    return pairs


def model_questions(model, findings, aliases=None):
    qs = []
    reqs = {r.id: r for r in model.requirements}

    for a, b in overlaps(model, aliases):
        # Say so when only the glossary file makes the two conditions the same.
        by_alias = "" if _condition(a.get("Text"))[1] == _condition(b.get("Text"))[1] else \
            "The glossary file says their conditions mean the same. "
        qs.append(Question(f"overlap:{a.id}+{b.id}", "overlap",
                           f"{a.id} and {b.id} give different responses under the same condition. {by_alias}"
                           f"{a.id}: \"{a.get('Text')}\" {b.id}: \"{b.get('Text')}\" "
                           "Can both hold, or does one win?",
                           ["both hold", f"{a.id} wins", f"{b.id} wins"]))

    for r in model.requirements:
        risk = r.get("Risk")
        if risk not in reqcheck.RISKS:
            qs.append(Question(f"field:{r.id}:Risk", "field",
                               f"What is the risk of {r.id}?", list(reqcheck.RISKS)))
            continue
        for fname in reqcheck.REQUIRED_FIELDS[risk]:
            if not r.get(fname):
                qs.append(Question(f"field:{r.id}:{fname}", "field",
                                   f"{r.id} is {risk} risk and needs {fname}. What is it?"))
        if risk == "High" and r.id not in {ref for row in model.table for ref in row.refs} \
                and not r.get("Table").lower().startswith("none"):
            qs.append(Question(f"table:{r.id}", "table",
                               f"{r.id} is high risk but in no state table row. Which cell does it "
                               "govern ('State | Event'), or why does it need none ('none, because ...')?"))

    seen_terms = set()
    for f in findings:
        r = reqs.get(f.where)
        if f.rule == "N07":
            term = re.match(r"'(.+)' is capitalized", f.message).group(1)
            if term not in seen_terms:
                seen_terms.add(term)
                qs.append(Question(f"define:{term}", "define",
                                   f"'{term}' is used in {f.where} but isn't in the glossary. "
                                   "What does it mean? (Or answer 'not a term' to write it in lower case.)"))
        elif f.rule == "N08" and r:
            number = re.search(r"number (\S+) has", f.message).group(1)
            qs.append(Question(f"unit:{r.id}:{number}", "unit",
                               f"In {r.id}, what unit goes with {number}?"))
        elif f.rule in ("N05", "N06") and r:
            word = re.search(r"'([^']+)'", f.message).group(1)
            what = "a number or a definition" if f.rule == "N05" else "the thing it stands for"
            qs.append(Question(f"wording:{r.id}:{word}", "wording",
                               f"In {r.id}, what should replace '{word}'? Give {what}."))
        elif f.rule == "N01" and r:
            qs.append(Question(f"split:{r.id}", "split",
                               f"{r.id} says more than one thing: \"{r.get('Text')}\" "
                               "Write each requirement, separated by ' || '."))
        elif f.rule in ("N02", "N03") and f.severity == "error" and r:
            qs.append(Question(f"text:{r.id}", "text",
                               f"{r.id} doesn't fit a pattern ({f.message}) Rewrite its text."))
        elif f.rule == "N17" and " + " in f.where:
            state, pair = f.where.split(" | ", 1)
            a, b = pair.split(" + ", 1)
            qs.append(Question(f"guard-overlap:{state}|{a}+{b}", "guard-overlap",
                               f"In state {state}, {f.message.split(' Say which wins')[0]} Which wins? "
                               "(Or narrow a guard by hand and run again.)",
                               [f"{a} wins", f"{b} wins"]))
        elif f.rule == "N17" and "has no guard" in f.message:
            qs.append(Question(f"guard:{f.where}", "guard",
                               f"What condition makes '{f.where}' happen? Write it over the Inputs "
                               f"({', '.join(model.inputs)}) with and, or, not."))
        elif f.rule == "N13":
            state, event = f.where.split(" | ", 1)
            qs.append(Question(f"cell:{state}|{event}", "cell",
                               f"In state {state}, what happens when '{event}' happens? "
                               "Answer 'next state | requirement IDs | note' (Same and n/a allowed)."))
        elif f.rule == "N14":
            qs.append(Question(f"way-out:{f.where}", "way-out",
                               f"Nothing leads out of state {f.where}. Which event does, and to "
                               "which state? Answer 'event | next state'."))
        elif f.rule == "N15":
            value = re.search(r"\[(.*)\]$", f.message).group(1)
            if r:
                fname = re.search(r"open value in (\w+):", f.message).group(1)
                qs.append(Question(f"open:{r.id}:{fname}:{value}", "open",
                                   f"{r.id} {fname} has an open value: [{value}]. What is it?"))
            elif f.where == "Input rules":
                qs.append(Question(f"open:input-rule:{value}", "open",
                                   f"An input rule has an open value: [{value}]. What is it?"))
            else:
                qs.append(Question(f"open:table:{f.where}:{value}", "open",
                                   f"The state table cell {f.where} has an open value: [{value}]. "
                                   "What is it?"))
    unique, keys = [], set()
    for q in qs:
        if q.key not in keys:
            keys.add(q.key)
            unique.append(q)
    return unique


# ---------------------------------------------------------------- applying answers

def _req(model, rid):
    for r in model.requirements:
        if r.id == rid:
            return r
    return None


def _row(model, state, event):
    for row in model.table:
        if row.state == state and row.event == event:
            return row
    return None


def apply_answer(model, q, answer):
    """Apply one answer. Returns a line describing the change, or None if nothing changed."""
    a = answer.strip()
    if _skipped(a):
        return None
    parts = q.key.split(":")
    kind = parts[0]

    if kind == "overlap":
        choice = _choice(a, q.options)
        a_id, b_id = parts[1].split("+")
        if choice and choice.endswith(" wins"):
            loser = b_id if choice.startswith(a_id) else a_id
            r = _req(model, loser)
            if r:
                model.requirements.remove(r)
                for row in model.table:
                    row.refs = [ref for ref in row.refs if ref != loser]
                return f"{loser} removed: {choice}"
        if choice == "both hold":
            for rid, other in ((a_id, b_id), (b_id, a_id)):
                r = _req(model, rid)
                if r:
                    r.fields["Agreed"] = (r.get("Agreed") + f"; holds with {other}").strip("; ")
            return f"{a_id} and {b_id} both hold"
        return None

    if kind == "guard":
        event = q.key.split(":", 1)[1]
        model.guards[event] = (a, 0)
        return f"Guards: '{event}' is {a}"

    if kind == "field":
        r = _req(model, parts[1])
        if r:
            value = _choice(a, q.options) if q.options else None
            r.fields[parts[2]] = value or a
            return f"{r.id} {parts[2]}: {value or a}"
    if kind == "table":
        r = _req(model, parts[1])
        if not r:
            return None
        if a.lower().startswith("none"):
            r.fields["Table"] = a
            return f"{r.id} Table: {a}"
        if " | " in a:
            state, event = [p.strip() for p in a.split(" | ", 1)]
            row = _row(model, state, event)
            if row and r.id not in row.refs:
                row.refs.append(r.id)
                return f"State table: {state} | {event} now names {r.id}"
        return None
    if kind == "define":
        term = q.key.split(":", 1)[1]
        if a.lower() == "not a term":
            for r in model.requirements:
                r.fields["Text"] = re.sub(rf"(?<![\w-]){re.escape(term)}(?![\w-])",
                                          term.lower(), r.get("Text"))
            return f"'{term}' written in lower case"
        model.glossary[term] = a
        return f"Glossary: added '{term}'"
    if kind == "unit":
        r = _req(model, parts[1])
        number = parts[2]
        if r:
            pattern = re.compile(rf"(?<![\w.\-])(\[?{re.escape(number)}\]?)(?!\w|\.\d)")
            text, n = pattern.subn(lambda m: f"{m.group(1)} {a}", r.get("Text"), count=1)
            if n:
                r.fields["Text"] = text
                return f"{r.id}: {number} {a}"
        return None
    if kind == "wording":
        r = _req(model, parts[1])
        word = q.key.split(":", 2)[2]
        if r:
            text, n = re.subn(rf"(?<![\w-]){re.escape(word)}(?![\w-])", a, r.get("Text"),
                              count=1, flags=re.IGNORECASE)
            if n:
                r.fields["Text"] = re.sub(r"\s+", " ", text)
                return f"{r.id}: '{word}' replaced with '{a}'"
        return None
    if kind == "split":
        r = _req(model, parts[1])
        texts = [t.strip() for t in a.split("||") if t.strip()]
        if r and len(texts) > 1:
            at = model.requirements.index(r)
            model.requirements.remove(r)
            for n, text in enumerate(texts):
                new = _copy_req(r, f"{r.id}{'abcdefghij'[n]}")
                new.fields["Text"] = text
                new.fields["Pattern"] = reqcheck.detected_pattern(text)
                model.requirements.insert(at + n, new)
            for row in model.table:
                if r.id in row.refs:
                    row.refs = [ref for ref in row.refs if ref != r.id] + \
                        [f"{r.id}{'abcdefghij'[n]}" for n in range(len(texts))]
            return f"{r.id} split into {len(texts)} requirements"
        return None
    if kind == "text":
        r = _req(model, parts[1])
        if r:
            r.fields["Text"] = a
            return f"{r.id}: text rewritten"
    if kind in ("cell", "way-out"):
        if kind == "cell":
            state, event = q.key.split(":", 1)[1].split("|", 1)
            cells = [c.strip() for c in a.split("|")]
        else:
            state = q.key.split(":", 1)[1]
            cells = [c.strip() for c in a.split("|")]
            if len(cells) < 2:
                return None
            event, cells = cells[0], cells[1:]
        cells += [""] * (3 - len(cells))
        row = _row(model, state, event)
        refs = reqcheck._split_list(cells[1])
        if row:
            row.next, row.refs, row.note = cells[0], refs or row.refs, cells[2] or row.note
        else:
            model.table.append(TableRow(state, event, cells[0], refs, cells[2], 0))
        return f"State table: {state} | {event} goes to {cells[0]}"
    if kind == "open" and parts[1] == "input-rule":
        value = q.key.split(":", 2)[2]
        for n, (text, line) in enumerate(model.input_rules):
            if f"[{value}]" in text:
                model.input_rules[n] = (text.replace(f"[{value}]", a, 1), line)
                return f"Input rules: [{value}] is now {a}"
        return None
    if kind == "open":
        value = q.key.split(":", 3)[3] if parts[1] != "table" else q.key.split(":", 3)[3]
        if parts[1] == "table":
            state, event = parts[2].split(" | ", 1)
            row = _row(model, state, event)
            if row:
                for attr in ("next", "note"):
                    old = getattr(row, attr)
                    if f"[{value}]" in old:
                        setattr(row, attr, old.replace(f"[{value}]", a, 1))
                        return f"State table: {state} | {event}: [{value}] is now {a}"
            return None
        r = _req(model, parts[1])
        fname = parts[2]
        if r and f"[{value}]" in r.get(fname):
            r.fields[fname] = r.get(fname).replace(f"[{value}]", a, 1)
            return f"{r.id} {fname}: [{value}] is now {a}"
        return None
    return None


def auto_fixes(model):
    """Mechanical fixes that need no owner: keyword capitals and the Pattern field."""
    changes = []
    for r in model.requirements:
        text = r.get("Text")
        first = text.split()[0] if text.split() else ""
        if first.upper() in reqcheck.KEYWORD_PATTERN and first != first.upper():
            r.fields["Text"] = first.upper() + text[len(first):]
            changes.append(f"{r.id}: keyword written in capitals")
        pattern = r.get("Pattern")
        found = reqcheck.detected_pattern(reqcheck._strip_brackets(r.get("Text")))
        if r.get("Text") and pattern != found and (pattern in reqcheck.PATTERNS or not pattern):
            r.fields["Pattern"] = found
            changes.append(f"{r.id}: Pattern set to {found}")
    return changes


# ---------------------------------------------------------------- priorities

def _state_pairs(questions, answers):
    """The guard-overlap questions of each state: {state: [(question, key the answer was
    written under or None, winner or None, loser or None)]}."""
    states = {}
    for q in questions:
        if q.kind != "guard-overlap":
            continue
        state, pair = q.key.split(":", 1)[1].split("|", 1)
        a, b = pair.split("+", 1)
        written, answer = find_answer(answers, q)
        choice = _choice(answer, q.options) if written is not None else None
        winner, loser = (None, None) if not choice else (a, b) if choice == q.options[0] else (b, a)
        states.setdefault(state, []).append((q, written, winner, loser))
    return states


def _order_events(order, wins, clashes):
    """Add the events of `wins`, (winner, loser) pairs, to a state's priority line.

    The line orders every event it names, so placing one event can decide a pair nobody
    was asked about. An event is placed only when each clash it has with an event already
    in the line follows from the line and the answers. No pair already in the line ever
    changes places. Returns (the new line, the events whose answers contradict each
    other or the line)."""
    beats = {(a, b) for i, a in enumerate(order) for b in order[i + 1:]} | set(wins)
    while True:
        more = {(a, d) for a, b in beats for c, d in beats if b == c} - beats
        if not more:
            break
        beats |= more
    waiting = [e for e in dict.fromkeys(e for pair in wins for e in pair) if e not in order]
    circular = {e for e in waiting if (e, e) in beats}
    placed, progress = list(order), True
    while progress:
        progress = False
        for e in waiting:
            if e in placed or e in circular or any(
                    frozenset((e, p)) in clashes and (e, p) not in beats and (p, e) not in beats
                    for p in placed):
                continue
            beaten = [i for i, p in enumerate(placed) if (e, p) in beats]
            placed.insert(min(beaten) if beaten else len(placed), e)
            progress = True
    in_line = [e for e in placed if e in order or any(
        e in pair and pair[0] in placed and pair[1] in placed for pair in wins)]
    return in_line, circular


def settle_priorities(model, questions, answers, used, changes):
    """Apply every answered guard-overlap question, one state at a time. Returns whether a
    priority line changed, and a line for each answer that can't be applied yet."""
    changed, waiting = False, []
    for state, asked in _state_pairs(questions, answers).items():
        wins = [(w, l) for _, _, w, l in asked if w]
        order, line = model.priorities.get(state, ([], 0))
        clashes = {frozenset(q.key.split("|", 1)[1].split("+", 1)) for q, _, _, _ in asked}
        new, circular = _order_events(order, wins, clashes)
        if new != order:
            model.priorities[state] = (new, line)
            changes.append(f"Priorities: in {state}, {' > '.join(new)}")
            changed = True
        for q, written, winner, loser in asked:
            if not winner:
                continue
            if winner in circular or loser in circular:
                waiting.append(f"{written}: the answers for {state} go round in a circle, or against "
                               "its priority line, so they can't all hold")
                continue
            used.add(written)
            if winner not in new or loser not in new:
                waiting.append(f"{written}: a priority line would also decide a clash in {state} "
                               "that nobody has answered; answer the open ones first")
    return changed, waiting


# ---------------------------------------------------------------- the loop

def reconcile(sets, answers, aliases=None):
    used, not_applied = set(), set()
    model, merge_questions, changes = merge(sets, answers, used)
    for _ in range(MAX_ROUNDS):
        changes += auto_fixes(model)
        findings = reqcheck.check(model)
        questions = model_questions(model, findings, aliases)
        progressed, _ = settle_priorities(model, questions, answers, used, changes)
        for q in questions if not progressed else ():
            written, answer = find_answer(answers, q)
            if written is not None and written not in used and q.kind != "guard-overlap":
                change = apply_answer(model, q, answer)
                used.add(written)
                if change:
                    changes.append(change)
                    progressed = True
                    break  # the model changed: look again
                not_applied.add(written)
        if not progressed:
            break
    findings = reqcheck.check(model)
    questions = model_questions(model, findings, aliases)
    _, waiting = settle_priorities(model, questions, answers, used, changes)
    # An answer that changed nothing doesn't settle its question: it stays open.
    questions = merge_questions + [q for q in questions
                                   if find_answer(answers, q)[0] not in used - not_applied]
    held = {w.split(": ", 1)[0] for w in waiting}
    for q in questions:
        written, answer = find_answer(answers, q)
        if written is not None and written not in held:
            held.add(written)
            waiting.append(f"{written}: " + ("skipped" if _skipped(answer) else
                                             f"'{answer}' isn't an answer to this question"))
    unused = [k for k in answers if (k not in used or k in not_applied) and k not in held]
    return Result(model, questions, changes, used, unused, findings, waiting)


def load(paths):
    sets = []
    for path in paths:
        with open(path, encoding="utf-8") as f:
            sets.append((os.path.basename(path), reqcheck.parse(f.read())))
    return sets


# ---------------------------------------------------------------- scores

def scores(result):
    """Three measures of form, each 0 to 100, from the checker's fixed rules."""
    model, findings = result.model, result.findings
    reqs = model.requirements
    if not reqs:
        return {"well formed": 0, "complete": 0, "testable": 0, "open questions": len(result.questions)}
    by_req = {}
    for f in findings:
        by_req.setdefault(f.where, set()).add(f.rule)

    form_rules = {"N01", "N02", "N03", "N07", "N08", "N10"}
    well_formed = sum(1 for r in reqs if not (by_req.get(r.id, set()) & form_rules))

    needed = filled = 0
    for r in reqs:
        for fname in reqcheck.REQUIRED_FIELDS.get(r.get("Risk"), reqcheck.REQUIRED_FIELDS["High"]):
            needed += 1
            value = r.get(fname)
            if value and "[" not in value:
                filled += 1
    if model.states and model.events:
        cells = {(row.state, row.event): row for row in model.table}
        for s in model.states:
            for e in model.events:
                needed += 1
                row = cells.get((s, e))
                if row and "[" not in row.next + row.note:
                    filled += 1
    undefined = sum(1 for f in findings if f.rule == "N07")
    needed += undefined

    testable = 0
    for r in reqs:
        rules = by_req.get(r.id, set())
        has_check = bool(r.get("Verify")) and "[" not in r.get("Verify")
        if has_check and not (rules & {"N05", "N06", "N08"}):
            testable += 1

    pct = lambda n, d: round(100 * n / d) if d else 100  # noqa: E731
    return {"well formed": pct(well_formed, len(reqs)), "complete": pct(filled, needed),
            "testable": pct(testable, len(reqs)), "open questions": len(result.questions)}


# ---------------------------------------------------------------- renders

def render_notation(model):
    out = [f"Tenet: {reqcheck.NOTATION_VERSION}", f"System: {', '.join(model.systems)}", ""]
    if model.glossary:
        out.append("Glossary:")
        out += [f"  {t}: {m}" for t, m in model.glossary.items()]
        out.append("")
    if model.units:
        out += [f"Units: {', '.join(model.units)}", ""]
    if model.states:
        out.append(f"States: {', '.join(model.states)}")
    if model.events:
        out.append(f"Events: {', '.join(model.events)}")
    if model.inputs:
        out += ["", f"Inputs: {', '.join(model.inputs)}"]
    if model.input_rules:
        out += ["", "Input rules:"]
        out += [f"  {text}" for text, _ in model.input_rules]
    if model.guards:
        out += ["", "Guards:"]
        out += [f"  {e}: {g}" for e, (g, _) in model.guards.items()]
    if model.priorities:
        out += ["", "Priorities:"]
        out += [f"  {st}: {' > '.join(order)}" for st, (order, _) in model.priorities.items()]
    if model.table:
        out += ["", "State table:"]
        for row in sorted(model.table, key=lambda r: (
                model.states.index(r.state) if r.state in model.states else 99,
                model.events.index(r.event) if r.event in model.events else 99)):
            cells = [row.state, row.event, row.next, ", ".join(row.refs)]
            if row.note:
                cells.append(row.note)
            out.append("  " + " | ".join(cells).rstrip())
    for r in model.requirements:
        out.append("")
        names = [f for f in FIELD_ORDER if r.get(f)] + \
            [f for f in r.fields if f not in FIELD_ORDER and r.get(f)]
        for fname in names:
            out.append(f"{fname}: {r.get(fname)}")
    return "\n".join(out) + "\n"


def render_text(result, title="Requirements"):
    model = result.model
    out = [f"# {title}", "", f"Systems: {', '.join(model.systems)}.", ""]
    s = scores(result)
    out.append(f"Well formed {s['well formed']}%, complete {s['complete']}%, "
               f"testable {s['testable']}%, {s['open questions']} open questions.")
    out += ["", "## Glossary", ""]
    out += [f"- **{t}:** {m}" for t, m in model.glossary.items()]
    for risk in ("High", "Medium", "Low"):
        group = [r for r in model.requirements if r.get("Risk") == risk]
        if not group:
            continue
        out += ["", f"## {risk} risk", ""]
        for r in group:
            out.append(f"**{r.id}.** {r.get('Text')}")
            for fname in ("Why", "Source", "Verify"):
                if r.get(fname):
                    out.append(f"- {fname}: {r.get(fname)}")
            out.append("")
    other = [r for r in model.requirements if r.get("Risk") not in reqcheck.RISKS]
    if other:
        out += ["## Risk not yet set", ""]
        out += [f"**{r.id}.** {r.get('Text')}" for r in other]
    if model.table:
        out += ["", "## State table", "", "| State | " + " | ".join(model.events) + " |",
                "|---" * (len(model.events) + 1) + "|"]
        cells = {(row.state, row.event): row for row in model.table}
        for state in model.states:
            row_cells = []
            for event in model.events:
                row = cells.get((state, event))
                row_cells.append(row.next if row else "(empty)")
            out.append(f"| {state} | " + " | ".join(row_cells) + " |")
    if result.questions:
        out += ["", "## Open questions", ""]
        out += [f"{n}. {q.prompt}" for n, q in enumerate(result.questions, start=1)]
    return "\n".join(out).rstrip() + "\n"


def render_diagram(model):
    """A Mermaid state diagram of the state table."""
    out = ["stateDiagram-v2"]
    ids = {s: re.sub(r"\W", "_", s) for s in model.states}
    for s in model.states:
        out.append(f"    state \"{s}\" as {ids[s]}")
    for row in model.table:
        if row.next in model.states and row.next != row.state and row.state in ids:
            label = row.event + (f" ({', '.join(row.refs)})" if row.refs else "")
            out.append(f"    {ids[row.state]} --> {ids[row.next]} : {label}")
    open_rows = [r for r in model.table if "[" in r.next]
    for row in open_rows:
        out.append(f"    %% open: {row.state} | {row.event} -> {row.next}")
    return "\n".join(out) + "\n"


def render_report(result, notes=()):
    out = []
    s = scores(result)
    out.append(f"Scores: well formed {s['well formed']}%, complete {s['complete']}%, "
               f"testable {s['testable']}%")
    out.append(f"{len(result.model.requirements)} requirements, "
               f"{len(result.questions)} open questions")
    if result.changes:
        out += ["", "Changes made:"] + [f"  - {c}" for c in result.changes]
    if result.questions:
        out += ["", "Open questions (answer as 'KEY = answer'):", ""]
        out += [q.as_text() for q in result.questions]
    if result.waiting:
        out += ["", "Answers not applied yet:"] + [f"  - {w}" for w in result.waiting]
    if result.unused:
        out += ["", "Answers not used (the question no longer arises):"]
        out += [f"  - {k}" for k in result.unused]
    out += render_builder_notes(list(notes))
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------- command line

def ask_loop(paths, answers_path, read=input, write=print, aliases=None):
    """Ask each open question, save the answer, and go round again."""
    while True:
        result = reconcile(load(paths), read_answers(answers_path), aliases)
        asked = False
        for q in result.questions:
            written, answer = find_answer(read_answers(answers_path), q)
            if written is not None and _skipped(answer):
                continue
            write(q.as_text())
            if written is not None:
                write(f"  '{answer}' isn't an answer to this question.")
            answer = read("  Answer (Enter to skip): ").strip()
            if answer:
                append_answer(answers_path, q.key, answer)
                asked = True
                break  # one answer can change the other questions
        if not asked:
            return result


def main(argv):
    paths, answers_path, out_path, render, ask = [], None, None, "report", False
    question_paths, glossary_path = [], None
    require_exact, strict, limit = False, False, None
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--answers":
            answers_path, i = argv[i + 1], i + 2
        elif arg == "--out":
            out_path, i = argv[i + 1], i + 2
        elif arg == "--render":
            render, i = argv[i + 1], i + 2
        elif arg == "--questions":
            question_paths.append(argv[i + 1])
            i += 2
        elif arg == "--glossary":
            glossary_path, i = argv[i + 1], i + 2
        elif arg == "--require-exact":
            require_exact, i = True, i + 1
        elif arg == "--strict":
            strict, i = True, i + 1
        elif arg == "--max-ambiguity":
            try:
                limit = reqcheck.read_bits(argv[i + 1] if i + 1 < len(argv) else None)
            except ValueError as e:
                print(e, file=sys.stderr)
                return 2
            i += 2
        elif arg == "--ask":
            ask, i = True, i + 1
        else:
            paths.append(arg)
            i += 1
    if not paths:
        print(__doc__.strip().splitlines()[2].strip())
        return 2
    aliases = None
    if glossary_path:
        try:
            aliases = read_glossary(glossary_path)
        except ValueError as e:
            print(e, file=sys.stderr)
            return 2
    if ask:
        if not answers_path:
            print("--ask needs --answers FILE to save your answers in.")
            return 2
        result = ask_loop(paths, answers_path, aliases=aliases)
    else:
        result = reconcile(load(paths), read_answers(answers_path), aliases)
    notes = []
    for qpath in question_paths:
        notes += read_questions(qpath)
    match_builder_notes(result, read_answers(answers_path), notes)
    if out_path:
        os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(render_notation(result.model))
    renders = {
        "report": lambda: render_report(result, notes),
        "questions": lambda: "\n".join([q.as_text() for q in result.questions]
                                       + render_builder_notes(notes)) + "\n",
        "notation": lambda: render_notation(result.model),
        "text": lambda: render_text(result),
        "diagram": lambda: render_diagram(result.model),
        "scores": lambda: "\n".join(f"{k}: {v}" for k, v in scores(result).items()) + "\n",
    }
    if render not in renders:
        print(f"Unknown render '{render}'. Use one of: {', '.join(renders)}.")
        return 2
    sys.stdout.write(renders[render]())
    if strict and limit is None:
        limit = 0
    failed = reqcheck.gate(result.model, result.findings, strict or require_exact, limit)
    if strict:
        errors = sum(1 for f in result.findings if f.severity == "error")
        if result.questions:
            failed.append(f"Not settled: {len(result.questions)} open question"
                          f"{'s' if len(result.questions) > 1 else ''}, listed by --render questions.")
        if errors:
            failed.append(f"Not well formed: the checker finds {errors} error"
                          f"{'s' if errors > 1 else ''} in the merged set.")
    for line in failed:     # on stderr, so a rendered set can still be piped
        print(line, file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
