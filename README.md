# Tenet Spec

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25737247.svg)](https://doi.org/10.5281/zenodo.25737247)

*What must hold, written so it can be checked.*

**New to Tenet? Start with the [15-minute guide](https://github.com/peterajemba/tenet/blob/main/docs/GUIDE.md).**

Tenet Spec is an open requirements language and a deterministic toolchain for writing clear specifications that a program can check, and that people and coding agents read the same way. **No AI model takes part in checking, reconciling, or compiling**, so the same input always gives the exact same result.

Each tenet states one exact behavior (when this condition holds, the system gives this response) and says how to verify that the built system does so. The tools check a set of tenets against [23 fixed rules](https://github.com/peterajemba/tenet#the-23-rules), reconcile sets written by different teams into explicit questions, and compile settled sets into acceptance tests and a trace table.

**What you get, even if you never compile a test:**

- **One source of truth.** Several teams' notes become one settled set. Each decision is a line in an answers file, with who won, so nobody has to dig it out of a chat or the code.
- **The same answer every time.** Fixed rules find the gaps and the clashes, so a finding can block a build, and two people who run the tools see the same thing. An AI model asked to review the same notes can give a different list each time.
- **Questions before code.** What the notes leave open comes back as a question for the owner, not as a guess inside the code.

The settled set is often all that a coding agent, or a person, needs to write code, tests or documents. The compiler is there for when you also want tests and a trace that come from the set by fixed rules and not from a model's reading of it.

> **Status:** early public release, version 0.5.1. The syntax and rules are open for feedback.

## What a Tenet workflow catches

Two invented workshops write requirements for the same warehouse robot.

`reconciler/examples/safety_workshop.tenet`:

```text
ID: R12
Text: WHEN the Gate is opened, every Robot in the Zone shall Stop.
Risk: High
```

`reconciler/examples/product_workshop.tenet`:

```text
ID: R4
Text: WHEN the Gate is opened, the Robot shall finish the current Shelf move.
Risk: Medium
```

`reconcile.py` merges both sets and, before any code is written, asks:

```text
[overlap:R12+R4]
  R12 and R4 give different responses under the same condition. Can both hold, or does one win?
  1. both hold
  2. R12 wins
  3. R4 wins
```

The answer goes in a plain answers file (`overlap:R12+R4 = R12 wins`), which becomes the record of the decision. On this example the reconciler raises 10 such questions. Once they're answered, `merged.tenet` holds what both teams agreed to, and that set is the main result: hand it to whoever builds.

If you also want tests that follow from the set by fixed rules, `reqcompile.py` turns it into acceptance tests, a Given/When/Then feature file, and a trace table:

```gherkin
@R12 @High
Scenario: R12 WHEN the Gate is opened, every Robot in the Zone shall Stop.
  When the Gate is opened
  Then every Robot in the Zone shall Stop
```

```text
| ID  | Risk | Tests                                                                                    | Verify                                               |
| R12 | High | test_R12_the_gate_is_opened, test_R12_table_moving_gate_opens, test_R12_table_stopped_gate_opens | Test: open the Gate during a run; every Robot Stops. |
```

### Words used here

| Word | Means |
| :--- | :--- |
| **Condition** | When a requirement applies: the words after WHEN, WHILE, IF or WHERE. EARS calls the one after WHEN a trigger |
| **Response** | What the system does then: the words after "shall" |
| **Behavior** | The two together, one whole tenet: under this condition, this response. It is what Given, When and Then say in a feature file |
| **Check** | What the tools do to a *specification*: read it, and hold it against the fixed rules |
| **Verify** | What a test or an inspection does to the *built system*: show that it behaves as the tenet says. Every tenet has a `Verify` field that says how |

So a set can pass every check and still describe a system that nobody has verified, or the wrong system.

### What `High` means, and who says so

`Risk` answers one question: what would it cost if this were built wrong? The person who writes a requirement proposes a level, and the owner of the requirements decides. The tools never work it out or change it. If it is missing, the reconciler asks.

| Risk | For example | What the requirement then needs |
| :--- | :--- | :--- |
| Low | Colors, layout, wording on a screen | The basics: ID, Text, Pattern, Risk, Verify |
| Medium | Money, personal data, customer trust, lost work | A Source as well: who asked for it |
| High | Safety, security, anything a regulator checks | A Why as well, and a place in the state table, or the reason it needs none |

The level is there so that care goes where a mistake is expensive: nobody has to justify a button color, and nobody can add a safety rule with no reason. It doesn't settle clashes. R12 won above because the owner said so, not because it is High.

The compiler copies the level into the trace table and the feature file, as the tag `@High`, so a team can run the high-risk scenarios first, or on every build, with its test runner's tag filter.

## Where Tenet fits

Tenet sits between a product document and the code. It is stricter than prose, so people and agents can't read a requirement two ways, and lighter than formal methods, so it needs no special training. It builds on the EARS patterns for requirement text, and it writes Gherkin feature files rather than replacing them.

It has limits worth knowing. The reconciler finds clashes between requirements that word their condition the same way, or whose wordings a glossary file matches, not ones that merely mean the same. Since version 0.2, a set can give its state table's events guards over true-or-false inputs, and the checker then fails any two events that can happen on the same step and lead to different states (rule N17), until the owner says which wins. Since version 0.3, it also warns when a table has no guards at all, since it can't then look for such clashes (rule N20). Since version 0.4, the check is exact: it reports a clash only when some step really has two next states, it skips steps that a set's input rules rule out, and it says how many bits of the table's behavior a set still leaves open. The exact check tries up to 16 inputs per state. Above that, the checker compares events two at a time and, since version 0.5, always warns you: it still finds clashes between the pairs it can check, but may also report one that a third event always settles, and it names any pair it couldn't check. `--require-exact` fails the check in either case ([the limit in full](https://github.com/peterajemba/tenet/blob/main/notation/SPEC.md#8-checker-rules)). A clean check means a set is well formed, not that it is right: whether a requirement is needed, and whether it says what the owner meant, still takes a person.

## What Tenet doesn't do, on purpose

- **It doesn't guess at meaning.** No AI model and no semantic matching inside the checker, the reconciler or the compiler. `--glossary` is a lookup of phrases that a person listed, not a judgment that two phrases are alike.
- **It doesn't decide.** The tools ask; the owner answers. They never pick a default, rank two requirements by risk, or apply what a builder assumed.
- **It doesn't say that a set is right.** A clean check means that it is well formed. [Seeded bugs](https://github.com/peterajemba/tenet/blob/main/examples/seeded_bugs/README.md) shows seven kinds of mistake that pass clean.
- **It doesn't need a solver.** Guards are true or false, with no conditions on numbers, so the tools run on standard Python alone and give the same example step every time.
- **It doesn't write the product's code.** The compiler stops at tests, steps to fill in, and a trace.

An AI model can still work *around* the tools: drafting a set, proposing answers, writing the code. What it writes then goes through the same fixed rules as anyone else's. A feature that would put a model's judgment, or a fuzzy match, inside the tools doesn't fit, however useful it is; it belongs in a separate tool that writes `.tenet` files. `tenet builder check` calls a model only to test it, and fixed rules do the scoring.

## What's here

| Folder | Tool | What it does |
| :--- | :--- | :--- |
| `notation/` | `SPEC.md`, `reqcheck.py` | Tenet's specification, and a checker that applies it: checks a set of tenets against [23 fixed rules](https://github.com/peterajemba/tenet#the-23-rules) and lists every open value as a question |
| `reconciler/` | `reconcile.py` | Merges several sets into one, turns gaps and clashes into questions, folds in answers, and renders the set as text, notation, or a state diagram, with scores |
| `compiler/` | `reqcompile.py` | Turns a checked set into acceptance tests, with steps for a person or an agent to write, a Given/When/Then feature file, and a trace table |
| `tools/` | `trace_check.py` | Traces requirement IDs to tests in both directions. With `--strict` it fails a build when a requirement has no test or a test fails |
| | `owner_check.py` | Fails a build when a commit answers, settles, hides or silences something that is the requirement owner's to decide, with no word that the owner approved it. Git hook and GitHub Actions templates are in [`tools/`](https://github.com/peterajemba/tenet/blob/main/tools/README.md) |
| | `builder_check.py` | Tests how reliably a model builds what settled sets say, with the [Tenet Builder Suite](https://github.com/peterajemba/tenet-builder-suite), a separate project. See [Check your builder](https://github.com/peterajemba/tenet#check-your-builder) |
| `examples/` | `billing/`, `seeded_bugs/` | A realistic, messy case: two teams' notes on subscription billing, settled into one set. And 33 bugs planted in that set, with what the tools catch and what they miss on purpose |
| `designer/` | `render.py` | A standalone prototype by Steven Lai, apart from the language and its tools: it turns facts and guesses about a system, and a team's rules, into design decisions that can be traced, and draws them as an interactive graph. It isn't part of the `tenet` command, and it needs PyYAML. See [`designer/`](https://github.com/peterajemba/tenet/blob/main/designer/README.md) |

Every example system is invented for teaching: no real company, product, person, or data.

## The 23 rules

`reqcheck.py` applies these and no others. Each finding names its rule, and [section 8 of the specification](https://github.com/peterajemba/tenet/blob/main/notation/SPEC.md#8-checker-rules) defines them in full, with which are errors and which are warnings.

| About | Rules |
| :--- | :--- |
| The file | **N00** every line can be read |
| A requirement's text | **N01** exactly one "shall" · **N02** starts with WHEN, WHILE, IF, WHERE or a system's name · **N03** IF has its THEN · **N04** the Pattern matches the text · **N05** no words that can't be tested, such as "quickly" · **N06** no pronouns · **N07** capitalized words are in the glossary · **N08** every number has a unit |
| A requirement's fields | **N09** the fields its risk level needs are there · **N10** each ID is used once · **N16** Terms names only glossary terms |
| The state table | **N11** every high-risk requirement is in it, or says why not · **N12** it names only known states, events and requirements · **N13** no empty cell · **N14** every state has a way out |
| Clashes between events | **N17** two events on one step never lead to different next states, unless the owner says which wins · **N18** a row that says `n/a` really can't happen · **N19** one priority line per state, each event once · **N20** a table has guards, so clashes can be checked |
| Input rules | **N21** the rules can all hold at once · **N22** each rule names its source |
| Open questions | **N15** lists every open value in brackets, as a question for the owner |

## Quick start

You need Python 3.10 or later, and the `tenet` command. Tenet itself uses only Python's standard library, so installing it brings in nothing else.

```bash
# as a command of its own, with pipx
pipx install tenet-spec

# or into the Python environment you are in
pip install tenet-spec
```

The package is `tenet-spec` and the command is `tenet`. The package called `tenet` on PyPI is someone else's and has nothing to do with this one.

If you don't have Python, [python.org](https://www.python.org/downloads/) has installers, and most Linux distributions include it. There is no ready-made program or container image that runs without Python yet.

To try the examples below, get a copy of the repository and run them from its root. There, `python -m tenet` works in place of `tenet` with no install. The commands write to a folder named `.tenet`. They are written for Linux and macOS, and the automatic checks run on Linux. On Windows, use WSL or a Linux container.

```bash
# 1. Check a set against the 23 fixed rules
tenet req check notation/examples/robot.tenet

# 2. Reconcile two teams' sets, folding in the owner's answers
tenet reconcile \
  reconciler/examples/safety_workshop.tenet \
  reconciler/examples/product_workshop.tenet \
  --answers reconciler/examples/answers.txt \
  --out .tenet/merged.tenet

# 3. Compile the settled set into acceptance tests and a trace table
tenet compile .tenet/merged.tenet --out .tenet/build

# 4. Trace requirements to tests; this fails if a requirement has no test
tenet trace check .tenet/merged.tenet .tenet/build
```

When a requirement has no test, `tenet trace check` says so and exits with code 1, so CI can block the merge:

```text
Requirements with no test: R12
...
Strict check: FAILED
```

`tenet req check` and `tenet reconcile` do the same with `--max-ambiguity BITS` or `--strict`, for a state table that still leaves behavior open.

The compiled tests fail until someone writes their steps. That's the right start for acceptance tests. `compiler/examples/build/` shows a set with its steps written and every test passing.

### The `.tenet/` folder

`.tenet/` is for what Tenet makes, as `build/` or `bin/` is for other tools. A merged set, a compiled build or a report can go there, and all of it can be made again. The tools write only where `--out` says, except that `tenet builder check` keeps its runs in `.tenet/builder/` when you don't say. The name is a habit and not a rule, and whether git tracks the folder is your choice.

Two things to know:

- **Keep the steps you write somewhere else.** `tenet compile` writes a `steps_SET.py` file that you then fill in by hand. For real work, compile into a folder you keep, such as `--out tests/acceptance`.
- **The folder's name ends like a set's.** `*.tenet` in a shell skips it, but `find . -name "*.tenet"` lists it too: add `-type f`.

### All the commands

| Command | Script it runs | Exits with code 1 when |
| :--- | :--- | :--- |
| `tenet req check` | `notation/reqcheck.py` | The set has an error, or goes over a limit you give |
| `tenet reconcile` | `reconciler/reconcile.py` | The merged set goes over a limit you give |
| `tenet compile` | `compiler/reqcompile.py` | The set has an error, so nothing was compiled |
| `tenet trace check` | `tools/trace_check.py --strict` | A requirement has no test, a test names an unknown requirement, or, with `--run`, a test fails |
| `tenet owner check` | `tools/owner_check.py` | A commit decides something for the requirements' owner |
| `tenet builder check` | `tools/builder_check.py` | The model's correctness is below a limit you give |

`tenet help COMMAND` shows the options. The scripts still run by themselves, with the same options and output, so nothing that calls them has to change. Each folder has its own README.

### Check your builder

When a model writes code from a settled set, the set is the source code and the model plays the part of the compiler. A settled set leaves it nothing to choose, so a wrong build is the model's own error. `tenet builder check` shows how often that happens, before you trust the model with your own set:

```bash
tenet builder check ollama MODEL --suite path/to/tenet-builder-suite
```

It needs a copy of the [Tenet Builder Suite](https://github.com/peterajemba/tenet-builder-suite), which holds the test sets, the sandbox that runs the builds, and the scorer. The model builds each set ten times, and you get:

- **Correctness:** the share of builds that are right in every situation.
- **Conformance:** the share that do only what the set allows. For settled sets it equals correctness.
- **Disagreement:** the share of pairs of builds of one set that differ somewhere.

Each comes with a 95% interval, the suite's version and what was tested. A score is a rate for one model at one setting, not a certificate: whatever it is, test each build you use. [`tools/README.md`](https://github.com/peterajemba/tenet/blob/main/tools/README.md) has the options, the limit for a build pipeline, and what the check doesn't cover.

### For coding agents

Coding agents should run `tenet agents` before touching `.tenet` files. It prints [`AGENTS.md`](https://github.com/peterajemba/tenet/blob/main/AGENTS.md), so a project that uses Tenet needs no copy of that file, and `tenet help` points agents to it. In short: agents may propose requirement edits or draft answers in `answers.txt`, as comment lines, for the owner to approve, but must never silence the checker's rules, assume answers to open questions, or hand-edit trace IDs.

## Tests

```bash
python -m unittest discover -s notation/tests
python -m unittest discover -s reconciler/tests
python -m unittest discover -s compiler/tests
python -m unittest discover -s tools/tests
python -m unittest discover -s examples/tests
python -m unittest discover -s tenet/tests
```

## Contributing

The most useful contributions are example sets for new domains (sign-in and retries, offline sync, billing and rounding, robotics, safety-critical workflows) and edge-case tests for the checker's rules. See [`CONTRIBUTING.md`](https://github.com/peterajemba/tenet/blob/main/CONTRIBUTING.md).

Thank you to **Steven Lai**, who wrote the [designer](https://github.com/peterajemba/tenet/blob/main/designer/README.md) prototype.

## License and commercial use

- **Code:** MIT License, see [`LICENSE`](https://github.com/peterajemba/tenet/blob/main/LICENSE).
- **Specification and guide** (`notation/SPEC.md`, `docs/GUIDE.md`): Creative Commons Attribution 4.0 (CC BY 4.0), see [`LICENSE-SPEC.md`](https://github.com/peterajemba/tenet/blob/main/LICENSE-SPEC.md).
- **Fonts** (`designer/renderer/fonts/`): Inter and Space Grotesk, by their own authors, under the SIL Open Font License 1.1, see [their license files](https://github.com/peterajemba/tenet/blob/main/designer/renderer/fonts/README.md).

**Can my company use this?** Yes. You can use Tenet commercially, and your own `.tenet` files stay yours: nothing in either license reaches them. Credit the specification only when you share or adapt `SPEC.md` or `GUIDE.md`.

## How to credit

> Tenet Spec, version 0.5, by Peter Ajemba, licensed under CC BY 4.0.

`CITATION.cff` gives the same credit in a form GitHub and reference managers read. Version 0.5.1 is archived on Zenodo with the DOI [10.5281/zenodo.25737247](https://doi.org/10.5281/zenodo.25737247), version 0.5 with the DOI [10.5281/zenodo.25708765](https://doi.org/10.5281/zenodo.25708765), version 0.4 with the DOI [10.5281/zenodo.25617272](https://doi.org/10.5281/zenodo.25617272), version 0.3 with the DOI [10.5281/zenodo.25616997](https://doi.org/10.5281/zenodo.25616997), version 0.2 with the DOI [10.5281/zenodo.25608299](https://doi.org/10.5281/zenodo.25608299), and version 0.1 with the DOI [10.5281/zenodo.25434621](https://doi.org/10.5281/zenodo.25434621).