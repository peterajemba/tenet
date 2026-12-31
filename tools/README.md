# Tools for a build

Once the `tenet` command is installed (see the top README), `tenet trace check`,
`tenet owner check` and `tenet builder check` run the first three.
`tenet trace check` is always strict.

## `trace_check.py`: every requirement has a test

Traces requirement IDs to tests in both directions. With `--strict` it exits
with code 1 when a requirement has no test, so a build can block the merge. The
file's own notes describe the options.

## `owner_check.py`: the owner's decisions stay the owner's

`AGENTS.md` asks whoever builds from a set, a person or an agent, to leave some
things to the person who owns the requirements. This tool checks it. It compares
the files before and after each commit and lists the changes that answer,
settle, hide or silence something for the owner:

| What the commit does | Why it is the owner's |
|---|---|
| Adds, changes or removes an answer in an `*answers*.txt` file | The answers file is the record of the owner's decisions |
| Fills in or drops an open value in brackets, or changes a priority | Each one is a question for the owner |
| Adds, changes or removes an input rule, or changes or strips its `source:` | A wrong input rule hides real clashes |
| Removes a requirement, lowers its Risk, or adds `Table: none` | Each makes a finding go away without fixing it |
| Changes a file that `--protect` names | For a copy of the checker, or the build file that runs it |

```bash
python tools/owner_check.py main HEAD
python tools/owner_check.py --staged
```

When the owner did decide, the commit message ends with a line that says so, and
the commit isn't checked:

```text
Owner-approved: Priya Example
```

A builder can still propose an answer, as a comment the reconciler doesn't
apply. The owner accepts it by taking off the `# proposed:`.

```text
# proposed: overlap:R12+R4 = R12 wins
```

New sets are drafts, so adding one needs no approval. Files in a `.tenet/` folder are
copies that the tools made, so they aren't checked.

**It is a tripwire, not a lock.** The tool can't tell who typed the approval
line. It stops changes that nobody noticed, and leaves a record of who was said
to approve the rest. For a lock, require the owner's review of these files on
your code host, for example with a `CODEOWNERS` file and a protected branch.

Two templates in `templates/` run it for you: `commit-msg`, a git hook, and
`owner-check.yml`, a GitHub Actions workflow for pull requests.

## `builder_check.py`: how far to trust the model that builds

A model that writes code from a set plays the part of a compiler. This check has
it build a suite of settled sets, several times each, and reports how often the
builds are right, how often they conform, and how often two builds of one set
differ. The top README says what the three figures mean.

**What it needs.** Python, a copy of the
[Tenet Builder Suite](https://github.com/peterajemba/tenet-builder-suite), and
on Linux bubblewrap (`sudo apt install bubblewrap`). The rest of Tenet works
without any of it.

```bash
git clone https://github.com/peterajemba/tenet-builder-suite
export TENET_BUILDER_SUITE="$PWD/tenet-builder-suite"

# a quick look: one build of each set
tenet builder check ollama MODEL --builds 1 --out .tenet/builder/first-look

# the full check: ten builds of each set
tenet builder check ollama MODEL
```

MODEL is the name that `ollama list` shows. The other backends are `openai`, for
any server with the OpenAI chat API, `gemini` and `anthropic`. The suite reads a
key from your terminal and never prints or saves it. Calls to a hosted model cost
money. You can stop a run at any time, and the same command goes on from there.

**In a build pipeline.** `--min-correctness 80` exits with code 1 unless the low
end of the 95% interval reaches 80%. It goes by the low end because a few lucky
builds prove little: ten right builds out of ten only show that the rate is
probably above 72%. For the same reason a high limit needs many builds, and with
ten builds of 14 sets even a perfect score has a low end of 97%. A run with
missing answers never passes. It exits with code 2, as does every other case with
no complete result.

**Why the suite is separate.** Tenet itself never calls a model and never runs a
model's code. The suite does both, and there is one scorer, so this check and the
suite can't give different scores for the same builds. The report names the
suite's version and digest. Compare scores only when those are the same.

**Safety.** Builds are untrusted code. The suite runs them in the operating
system's sandbox and first proves that it holds. If it doesn't, this check stops
before it calls the model, and it has no option to go on. It also runs only the
copy of the suite that you name, never one that it finds.

**What a score doesn't tell you.** The sets are small state machines with
true-or-false inputs, so a model that does well on them may still fail on yours.
The sets are public, so a model may have seen them; the suite can make fresh ones
to find out, and `--sets-dir` checks against those. Test each build you use:
`tenet compile` writes tests from the same requirements.

## `release_check.py`: Tenet's own version and DOIs

For this repository's releases only. It compares the version in the package, the
citation, the spec, the checker and the README, and the DOI in the citation, the
README's badge and its list of versions. With `--zenodo` it also asks Zenodo
which version each DOI belongs to.

The everyday checks run it on each pull request, so a version bump that misses a
file fails before the tag exists. `release.yml` runs it again, with Zenodo, when
a release's tag is pushed. Zenodo makes a version's DOI only once the release is
published, so at that point the citation still has the DOI of the version before,
and the check says so without failing. After the commit that adds the new DOI,
run the workflow by hand to compare it with Zenodo. A DOI that is never added
fails the check at the next release.
