# Tools for a build

Once the `tenet` command is installed (see the top README), `tenet trace check`
and `tenet owner check` run these two. `tenet trace check` is always strict.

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
