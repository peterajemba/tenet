"""Check that a commit leaves the owner's decisions to the owner.

Usage, from the root of a git repository:

    python tools/owner_check.py BASE [HEAD]          each commit after BASE, up to HEAD
    python tools/owner_check.py --staged [--message FILE]     what is about to be committed
        [--answers GLOB ...] [--protect GLOB ...]

AGENTS.md asks a builder, a person or an agent, to leave some things to the
person who owns the requirements. This tool turns those lines into a check. It
reads the files before and after a commit, and lists each change that:

- answers for the owner: an answer added, changed or removed in an answers file
  (any *answers*.txt, or the files --answers names). Comment lines are free, so
  a builder can propose one as "# proposed: KEY = answer";
- settles for the owner: an open value in brackets that is gone from a
  requirement or a state table row that is still there, or a changed priority;
- hides a clash: an input rule added, changed or removed, or its source changed
  or stripped;
- silences a rule: a requirement removed, its Risk lowered, or "Table: none"
  added; or any change to a file --protect names, such as a build file or a
  copy of the checker.

When the owner did decide, the commit says so with a line at the end of its
message, and is not checked:

    Owner-approved: NAME

A builder must never write that line on its own. The check can't tell who typed
it, so it is a tripwire and not a lock: it stops a change nobody noticed, and
the line leaves a record in the history. To make it a lock, have the owner
review these files on your code host, for example with a CODEOWNERS file.

Exit code: 1 if a commit changes an owner's decision with no approval, 2 if the
command can't run, otherwise 0. Merge commits are skipped, since each commit
they bring in is checked on its own.
"""
import fnmatch
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "notation"))

import reqcheck  # noqa: E402

ANSWER_FILES = ("*answers*.txt",)
SET_FILES = ("*.tenet", "*.ten")
APPROVED = re.compile(r"^Owner-approved:[ \t]*\S", re.MULTILINE | re.IGNORECASE)


# ---------------------------------------------------------------- what changed in one file

def _norm(text):
    return re.sub(r"\s+", " ", text).strip().lower()


def _answers(text):
    """The answers a file applies: 'KEY = answer' lines that aren't comments, as the
    reconciler reads them."""
    found = {}
    for line in text.splitlines():
        if line.strip() and not line.lstrip().startswith("#") and " = " in line:
            key, answer = line.split(" = ", 1)
            found[key.strip()] = answer.strip()
    return found


def answer_changes(before, after):
    old, new = _answers(before), _answers(after)
    out = [f"answers for the owner: {k} = {new[k]}" for k in new if k not in old]
    out += [f"changes the owner's answer to {k}: was '{old[k]}', now '{new[k]}'"
            for k in new if k in old and old[k] != new[k]]
    out += [f"removes the owner's answer to {k}: was '{old[k]}'" for k in old if k not in new]
    return out


def _open(text):
    return [m.group(1).strip() for m in reqcheck.BRACKET.finditer(text)]


def _settled(before, after):
    """Open values of the first text that are gone from the second."""
    left = _open(after)
    gone = []
    for value in _open(before):
        if value in left:
            left.remove(value)
        else:
            gone.append(value)
    # A reworded open value is still open: count only values with nothing in their place.
    return gone[len(left):]


def _rules(rs):
    rules = {}
    for text, _ in rs.input_rules:
        condition, fields, _ = reqcheck.split_rule(text)
        rules[_norm(condition)] = (condition, fields.get("source", ""))
    return rules


def set_changes(before, after):
    old, new = reqcheck.parse(before), reqcheck.parse(after)
    out = []

    now = {r.id: r for r in new.requirements}
    for r in old.requirements:
        if r.id not in now:
            out.append(f"removes requirement {r.id}")
            continue
        n = now[r.id]
        for name, value in r.fields.items():
            for gone in _settled(value, n.get(name)):
                out.append(f"settles an open value in {r.id} {name}: [{gone}]")
        risks = reqcheck.RISKS
        was, is_now = r.get("Risk"), n.get("Risk")
        if was in risks and (is_now not in risks or risks.index(is_now) < risks.index(was)):
            out.append(f"lowers the risk of {r.id} from {was} to {is_now or 'nothing'}")
        if n.get("Table").lower().startswith("none") and not r.get("Table").lower().startswith("none"):
            out.append(f"takes {r.id} out of the state table with 'Table: none'")

    rows = {(r.state, r.event): r for r in new.table}
    for row in old.table:
        n = rows.get((row.state, row.event))
        if n:
            for gone in _settled(f"{row.next} {row.note}", f"{n.next} {n.note}"):
                out.append(f"settles an open value in the state table at {row.state} | {row.event}: [{gone}]")

    states = list(dict.fromkeys(list(old.priorities) + list(new.priorities)))
    for state in states:
        was = " > ".join(old.priorities.get(state, ([], 0))[0])
        is_now = " > ".join(new.priorities.get(state, ([], 0))[0])
        if was != is_now:
            out.append(f"changes which event wins in {state}: was '{was or 'not set'}', "
                       f"now '{is_now or 'not set'}'")

    old_rules, new_rules = _rules(old), _rules(new)
    for key, (condition, source) in old_rules.items():
        if key not in new_rules:
            out.append(f"removes or rewrites the input rule '{condition}'")
        elif _norm(source) != _norm(new_rules[key][1]):
            out.append(f"changes the source of the input rule '{condition}': was "
                       f"'{source or 'none'}', now '{new_rules[key][1] or 'none'}'")
    out += [f"adds the input rule '{condition}'" for key, (condition, _) in new_rules.items()
            if key not in old_rules]
    return out


def _matches(path, globs):
    return any(fnmatch.fnmatch(path, g) or fnmatch.fnmatch(os.path.basename(path), g) for g in globs)


def file_changes(path, before, after, answers=ANSWER_FILES, protect=()):
    """The owner's decisions that one changed file touches. before and after are the
    file's text, or None when it didn't, or doesn't, exist."""
    if _matches(path, protect):
        return ["changes a protected file"]
    if ".tenet" in path.split("/")[:-1]:
        return []       # the folder for what the tools make: copies, not decisions
    if _matches(path, answers):
        return answer_changes(before or "", after or "")
    # A new set is a draft for the owner to read. It has no earlier decision to change.
    if _matches(path, SET_FILES) and before is not None:
        return ["removes a requirement set"] if after is None else set_changes(before, after)
    return []


# ---------------------------------------------------------------- git

class GitError(Exception):
    pass


def git(*args):
    done = subprocess.run(["git", *args], capture_output=True)
    if done.returncode:
        raise GitError(done.stderr.decode("utf-8", "replace").strip())
    return done.stdout.decode("utf-8", "replace")


def _show(rev, path):
    """A file's text at a revision; an empty rev is the staged copy. None when it isn't there."""
    try:
        return git("show", f"{rev}:{path}")
    except GitError:
        return None


def _compare(before, after, names, answers, protect):
    """names is the output of git diff --name-status -z --no-renames."""
    parts = [p for p in names.split("\0") if p]
    found = []
    for status, path in zip(parts[::2], parts[1::2]):
        old = None if status == "A" or before is None else _show(before, path)
        new = None if status == "D" else _show(after, path)
        found += [f"{path}: {c}" for c in file_changes(path, old, new, answers, protect)]
    return found


def check_range(base, head, answers=ANSWER_FILES, protect=()):
    """[(short commit, subject, [changes])] for each commit that needs an approval."""
    out = []
    for commit in git("rev-list", "--reverse", "--no-merges", f"{base}..{head}").split():
        if APPROVED.search(git("log", "-1", "--format=%B", commit)):
            continue
        names = git("diff-tree", "-r", "--root", "--no-commit-id", "--name-status", "--no-renames",
                    "-z", commit)
        found = _compare(f"{commit}^", commit, names, answers, protect)
        if found:
            out.append((commit[:9], git("log", "-1", "--format=%s", commit).strip(), found))
    return out


def check_staged(message, answers=ANSWER_FILES, protect=()):
    if APPROVED.search("\n".join(x for x in message.splitlines() if not x.startswith("#"))):
        return []
    try:
        git("rev-parse", "--verify", "HEAD")
    except GitError:
        return []       # the first commit has nothing before it
    names = git("diff", "--cached", "--name-status", "--no-renames", "-z")
    found = _compare("HEAD", "", names, answers, protect)
    return [("staged", "this commit", found)] if found else []


def main(argv):
    revs, answers, protect, message, staged = [], [], [], "", False
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg in ("--answers", "--protect", "--message"):
            if i + 1 >= len(argv):
                print(f"{arg} needs a value.", file=sys.stderr)
                return 2
            if arg == "--message":
                with open(argv[i + 1], encoding="utf-8") as f:
                    message = f.read()
            else:
                (answers if arg == "--answers" else protect).append(argv[i + 1])
            i += 2
            continue
        if arg == "--staged":
            staged = True
        elif arg.startswith("--"):
            print(f"Unknown option {arg}.", file=sys.stderr)
            return 2
        else:
            revs.append(arg)
        i += 1
    if staged == bool(revs) or len(revs) > 2:
        print("Usage: python tools/owner_check.py BASE [HEAD] | --staged [--message FILE] "
              "[--answers GLOB ...] [--protect GLOB ...]")
        return 2
    answers = tuple(answers) or ANSWER_FILES
    try:
        os.chdir(git("rev-parse", "--show-toplevel").strip())
        found = check_staged(message, answers, protect) if staged else \
            check_range(revs[0], revs[1] if len(revs) > 1 else "HEAD", answers, protect)
    except GitError as e:
        print(f"git: {e}", file=sys.stderr)
        return 2
    for commit, subject, changes in found:
        print(f"{commit} {subject}")
        for change in changes:
            print(f"  {change}")
    if found:
        print("\nOwner check: FAILED. These are the requirement owner's decisions. Ask the owner; "
              "if they agree, the commit message ends with 'Owner-approved: NAME'.")
        return 1
    print("Owner check: passed")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
