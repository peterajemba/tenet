"""The tenet command.

It adds nothing of its own: each command runs one of the scripts in notation/,
reconciler/, compiler/ and tools/, which still work by themselves. The same
rules and the same output come out either way.
"""
import importlib
import os
import sys

from tenet import __version__

HERE = os.path.dirname(os.path.abspath(__file__))
# Installed, the tools' folders sit inside this package. In a copy of the
# repository, they sit beside it.
BASE = HERE if os.path.isdir(os.path.join(HERE, "notation")) else os.path.dirname(HERE)


class Command:
    def __init__(self, words, folder, module, script, summary, needs):
        self.words = words          # what you type after tenet
        self.folder = folder
        self.module = module
        self.script = script        # how the tool's own notes name it
        self.summary = summary
        self.needs = needs          # how many arguments it can't run without

    @property
    def name(self):
        return " ".join(self.words)

    def load(self):
        folder = os.path.join(BASE, self.folder)
        if folder not in sys.path:
            sys.path.insert(0, folder)
        return importlib.import_module(self.module)

    def help(self):
        """The tool's own notes, with the command as it is typed here."""
        text = self.load().__doc__.strip()
        text = text.replace(f"python {self.script}", f"tenet {self.name}")
        for place in ("repository root", "root of a git repository"):
            text = text.replace(f"Usage, from the {place}:", "Usage:")
        return text + "\n"


COMMANDS = (
    Command(("req", "check"), "notation", "reqcheck", "notation/reqcheck.py",
            "check a set of requirements against the fixed rules", 1),
    Command(("reconcile",), "reconciler", "reconcile", "reconciler/reconcile.py",
            "merge sets, ask what they leave open, and fold in the answers", 1),
    Command(("compile",), "compiler", "reqcompile", "compiler/reqcompile.py",
            "turn a settled set into acceptance tests and a trace table", 1),
    Command(("trace", "check"), "tools", "trace_check", "tools/trace_check.py",
            "fail when a requirement has no test (exit code 1)", 2),
    Command(("owner", "check"), "tools", "owner_check", "tools/owner_check.py",
            "fail when a commit decides something for the requirements' owner", 1),
    Command(("builder", "check"), "tools", "builder_check", "tools/builder_check.py",
            "test how reliably a model builds what settled sets say", 2),
)

TAKES_VALUE = {
    "req check": ("--max-ambiguity",),
    "reconcile": ("--answers", "--out", "--render", "--questions", "--glossary", "--max-ambiguity"),
    "compile": ("--out",),
    "trace check": (),
    "owner check": ("--answers", "--protect", "--message"),
    "builder check": ("--suite", "--builds", "--sets", "--out", "--min-correctness", "--temperature", "--max-tokens",
                      "--context", "--seed", "--limit-name", "--sets-dir"),
}

TRACE_NOTE = """
Run as tenet trace check, --strict is always on, so a missing test fails a
build. Add --no-strict to get the report alone, with exit code 0.
"""


def spec_version():
    return COMMANDS[0].load().NOTATION_VERSION


def overview():
    width = max(len(c.name) for c in COMMANDS)
    lines = [f"tenet {__version__}: requirements that people and agents read the same way", "",
             "Usage: tenet COMMAND ...", "", "Commands:"]
    lines += [f"  {c.name:<{width}}  {c.summary}" for c in COMMANDS]
    lines += ["", "tenet help COMMAND shows a command's options, and tenet --version the version.",
              "", "Coding agents: run tenet agents before you touch a .tenet file.",
              "", "Every command follows fixed rules. No AI model takes part, except the one that",
              "builder check puts to the test."]
    return "\n".join(lines) + "\n"


def agents():
    """The instructions for coding agents, a copy of AGENTS.md in the repository."""
    with open(os.path.join(HERE, "AGENTS.md"), encoding="utf-8") as f:
        return f.read()


def find(argv):
    """The command argv starts with, and the rest of argv; (None, argv) when there is none."""
    for command in COMMANDS:
        n = len(command.words)
        if tuple(argv[:n]) == command.words:
            return command, argv[n:]
    return None, argv


def _help(argv):
    if not argv:
        sys.stdout.write(overview())
        return 0
    if argv == ["agents"]:
        print("tenet agents prints the instructions for coding agents that work with .tenet files.")
        return 0
    command, rest = find(argv)
    if command and not rest:
        sys.stdout.write(command.help() + (TRACE_NOTE if command.name == "trace check" else ""))
        return 0
    return _unknown(argv)


def _unknown(argv):
    near = [c.name for c in COMMANDS if c.words[0] == argv[0]]
    hint = f" Did you mean tenet {near[0]}?" if near else ""
    print(f"tenet: there is no command '{' '.join(argv[:2])}'.{hint} tenet help lists them.", file=sys.stderr)
    return 2


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("help", "--help", "-h"):
        return _help(argv[1:])
    if argv[0] in ("--version", "-V"):
        print(f"tenet {__version__} (Tenet Spec {spec_version()})")
        return 0
    if argv[0] == "agents":
        sys.stdout.write(agents())
        return 0
    command, args = find(argv)
    if command is None:
        return _unknown(argv)
    if "--help" in args or "-h" in args:
        return _help(list(command.words))
    if args and args[-1] in TAKES_VALUE[command.name]:
        print(f"tenet {command.name}: {args[-1]} needs a value.", file=sys.stderr)
        return 2
    if len(args) < command.needs:
        print(f"tenet {command.name}: something is missing. tenet help {command.name} shows how to use it.",
              file=sys.stderr)
        return 2
    tool = command.load()
    if hasattr(tool, "USAGE"):
        tool.USAGE = tool.USAGE.replace(f"python {command.script}", f"tenet {command.name}")
    try:
        if command.name == "trace check":
            strict = "--no-strict" not in args
            args = [a for a in args if a != "--no-strict"]
            return tool.main(["tenet trace check", *args, *(["--strict"] if strict and "--strict" not in args else [])])
        return tool.main(args)
    except OSError as e:
        print(f"tenet {command.name}: {e.filename or ''}: {e.strerror}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
