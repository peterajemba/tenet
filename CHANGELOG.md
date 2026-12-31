# Changes

Spec versions and tool versions are listed together. A spec version changes
when its rules change; the tools say which spec versions they read.

## Not released yet

- New command, `tenet builder check BACKEND MODEL` (`tools/builder_check.py`): has a model build a suite of settled sets and reports its correctness, conformance and disagreement, each with a 95% interval, and the suite's version. `--min-correctness PERCENT` exits with code 1 when the low end of the interval for correctness is below a limit. The sets, the calls to the model, the sandbox and the scorer are in the [Tenet Builder Suite](https://github.com/peterajemba/tenet-builder-suite), a separate project that you get a copy of. Without one, the command says so and exits with code 2, and nothing else in Tenet needs it. Tenet itself still calls no model and has no dependencies.
- `AGENTS.md`: coding agents run the builder check only when asked, since it takes long and can cost money.

## Tools 0.5.1 (December 2026)

The first version on PyPI, as `tenet-spec`. The spec is still 0.5, and the rules, the file format and every tool's findings are the same as in 0.5.

- Install: `pipx install tenet-spec` or `pip install tenet-spec`. The command is still `tenet`.
- `README.md`: every link is now a full address, so that the links also work on the package's page. A test keeps them that way.
- `tenet --version` prints the package's version and the spec's: `tenet 0.5.1 (Tenet Spec 0.5)`.
- `tools/release_check.py` also compares the version that the command prints.

## Spec 0.5 and tools 0.5 (December 2026)

Thank you to Steven Lai, who wrote the designer prototype.

- Checker, reconciler and compiler: read spec 0.1 to 0.5, and the reconciler writes merged files as `Tenet: 0.5`. The file format and the 23 rules are the same as in 0.4. N17, N18 and N21 now also warn above 16 inputs, and those are warnings, so every file that passed still passes. The compiler makes the same tests as before and stays at 0.4.
- New folder, `designer/`, by Steven Lai: a standalone prototype, apart from the language and its tools. It turns facts and guesses about a system (`traits`) and a team's reasoning (`rules`) into traceable `decisions`, and draws them as an interactive graph. It has its own spec, glossary and example. It isn't part of the `tenet` command, it needs PyYAML, and it has no tests yet. The two fonts it embeds, Inter and Space Grotesk, come with their SIL Open Font License files.
- New check, `tools/release_check.py`: compares the version in the package, `CITATION.cff`, the spec, the checker and the README, and the DOI in the citation, the badge and the README's list. It runs on every pull request, and with Zenodo's own records when a release's tag is pushed.
- `tenet agents` prints the instructions for coding agents, and `tenet help` tells agents to run it, so a project that uses Tenet doesn't need its own copy of `AGENTS.md`. The page now uses the `tenet` commands.
- The quick start writes to `.tenet/` instead of `tmp_build/`, which only this repository ignored. `.tenet/` is the name kept for what Tenet makes; the tools still write only where `--out` says.
- One command, `tenet`, for all the tools: `tenet req check`, `tenet reconcile`, `tenet compile`, `tenet trace check` and `tenet owner check`. `pip install .` installs it, as the package `tenet-spec`; in a copy of the repository, `python -m tenet` is the same with no install. `tenet trace check` is always strict. The scripts still run by themselves, with the same options and output. The reconciler and the compiler now print how to use them when they get no file.
- Wording: the README, the spec and the guide now use one word for one thing. A *condition* is when a requirement applies (it was also called a trigger, or a behavior), a *response* is what the system does then, and a *behavior* is the two together. The tools *check* a specification; a test or an inspection *verifies* the built system. The reconciler's overlap question now says "give different responses under the same condition". No keyword, field or question key changed.
- Examples: `examples/billing/`, a realistic case in which two teams' notes on subscription billing, with clashes, gaps, two wordings and overlapping events, become one settled set; and `examples/seeded_bugs/`, 33 bugs planted in that set, at least one for each rule from N00 to N22, with the finding each one gives, or why the tools miss it. A test checks every entry.
- Reconciler: fixed answers that settled nothing but still took their question off the list, such as `overlap:R12+R4 = maybe later`. The question now stays open, and the report says why.
- Reconciler: fixed `guard-overlap` answers that changed more than they said. When a state already had a priority line, `A wins` could move A down the line, reversing an order the owner had written, or decide a clash between A and a third event that nobody had answered, and drop the owner's own answer to it. Now an answer never reverses the line, every answer for a state is weighed together, and one that would decide an open question waits, listed under "Answers not applied yet". A set with only two clashing events in a state gets the same result as before. A set with more can now list more open questions than 0.4 did, because 0.4 had settled some that nobody answered.
- Reconciler: fixed a crash on answering a question about an open value in an input rule, such as `source: [site safety officer]`. The question's key is now `open:input-rule:VALUE`.
- New tool, `tools/owner_check.py`: compares the files before and after each commit and fails when one answers a question, settles an open value or a priority, changes an input rule or its source, or removes, down-rates or exempts a requirement, unless its message ends with `Owner-approved: NAME`. A git hook and a GitHub Actions workflow are in `tools/templates/`. `AGENTS.md` now asks builders to draft answers as `# proposed:` comment lines, which the reconciler never applies; before, a drafted answer was live as soon as it was in the file.
- Checker and reconciler: `--max-ambiguity BITS` exits with code 1 when the state table leaves more than that many bits open, or when the score can't be given, so a build can block an unsettled set with no wrapper script. `--strict` is a limit of 0 bits with `--require-exact`; in the reconciler it also fails on an open question or a checker error in the merged set. The reasons go to standard error, so the JSON and rendered outputs are unchanged.
- Checker: the 16-input limit is never silent. A state whose guards use more than 16 inputs now gets an N17 warning that it was checked one pair of events at a time, and an `n/a` row (N18) or input rules (N21) above the limit get a warning that they weren't checked. `--require-exact`, in the checker and the reconciler, exits with code 1 on any of these. No set within the limit gets a different result. The checker now refuses an option it doesn't know. Spec section 8 says what the pairwise check can and can't miss.
- Reconciler: `--glossary FILE` reads `canonical: alias1, alias2` lines and compares conditions and responses as if each alias were its canonical phrase, so two teams that name one thing two ways get the overlap question they would otherwise miss. It is a fixed lookup, used only to compare: every output keeps the original wording. A phrase given two meanings stops the run and names the line.

## Spec 0.4 and tools 0.4 (December 2026)

- Spec and checker: each input rule names its source after the condition, as in `not (gate_open and battery_low) | source: site safety officer`, with an optional `why:`. New rule N22 warns about a rule with no source; a bracketed source is an open value. The reconciler keeps one copy of a condition that two sets share and names both sources.
- Reconciler: `--questions FILE` reads a builder's questions file, `KEY = what the builder assumed` with an optional indented `why:` line. The report shows each answer beside the open question it answers, flags builder answers that differ from the owner's, and lists decisions the set doesn't ask about (`ask:` keys). Builder answers are never applied. Example: `reconciler/examples/builder_questions.txt`; `AGENTS.md` asks builders to write one.
- Spec and checker: an optional `Input rules:` header lists conditions over the inputs that hold on every step, such as `not (gate_open and battery_low)`. N17, N18 and the ambiguity score try only steps that keep the rules, and the compiler writes no priority test for events the rules keep apart. New rule N21 warns when the rules can't all hold at once; N00 covers rules that can't be read. The reconciler keeps every set's input rules in the merged set.
- Checker: an ambiguity score, in bits, of how much of the state table's behaviour a guarded set leaves open, given on a line before the counts and with `--ambiguity` as JSON (spec section 8.4). A settled set scores 0. The score is not a rule and never fails a check.
- Checker: N17 checks each state's steps exactly. It tries every assignment of the inputs the state's guards use and reports two rows only when both events hold, no holding event beats either, and they lead to different next states, so a clash that a higher event always settles is no longer reported. With every event guarded, no `n/a` rows and no open next states, a clean N17 now means every step has one next state, and the reverse. Above 16 inputs in a state, it checks pairs as in 0.3. The change only removes findings, so no set that passed now fails.
- Checker, reconciler and compiler: read spec 0.1 to 0.4, and the reconciler writes merged files as `Tenet: 0.4`. Every 0.1, 0.2 and 0.3 file that passed still passes: the exact check only removes N17 errors, and N21 and N22 are warnings. The compiler is now 0.4 too, since it writes no priority test for events that input rules keep apart.

## Spec 0.3, checker and reconciler 0.3 (December 2026)

- Checker: rule N18 warns when a row says `n/a` but its event's guard can be true, so the step would have no next state, with an input assignment where it holds; rule N19 warns about a second priority line for one state, which was silently replacing the first, and about an event named twice in one line. Both start as warnings under the policy in section 10 of the spec.
- Checker: a second priority line for a state no longer replaces the first; the first line counts, and N19 warns.
- Checker: rule N20 warns, once per set, when a state table has no guards and some state has rows that lead to different next states, since the checker can't then tell whether those events happen on the same step. The example sets `robot.tenet` and `gate_robot.tenet` have no guards and now get this warning; they still pass.
- Spec: section 4.5 now says that a step on which no event happens leaves the state as it is.
- Checker: reads spec 0.1, 0.2 and 0.3; the reconciler writes merged files as `Tenet: 0.3`. Every 0.1 and 0.2 file that passed still passes, since the new rules are warnings. The compiler is unchanged at 0.2 and reads 0.3 sets.
- Reconciler: an answer to a pair question (`overlap`, `duplicate`, `guard-overlap`) now counts under either order of the pair, so an answers file works whichever set is listed first. A numbered answer keeps the meaning of the options its writer saw.

## Spec 0.2 and tools 0.2 (December 2026)

- Guards: optional `Inputs:` and `Guards:` headers say when each event holds, as a condition over boolean inputs (`not`, `and`, `or`).
- Priorities: an optional `Priorities:` header says, per state, which of two events that hold together wins.
- Checker: rule N17 is an error for two rows of one state whose events can hold on one step and lead to different next states, with a witness assignment, so conflicting requirements fail the check; it warns about an event with no guard. N00 now also covers unreadable guard and priority lines. Files with no guards are checked as before.
- Guards stay true-or-false, so the tools keep running on standard Python alone.
- Reconciler: asks `guard-overlap`, `guard`, `guard-clash` and `priority-clash` questions; an answer such as `A wins` adds a priority. Merged files keep Inputs, Guards and Priorities, and are written as `Tenet: 0.2`.
- Compiler 0.2: writes a test for each priority that decides a next state, calling a new `when_events` step with both events, and a matching Scenario Outline in the feature file.
- Examples: `notation/examples/robot_guards.tenet` and `robot_guards_settled.tenet`.

## Spec 0.1 and tools 0.1 (December 2026, early public release)

- The language is named Tenet. Files end in `.tenet` or `.ten`, and the
  header is `Tenet: 0.1` (checkers still read `Notation: 0.1`).
- Every requirement needs a Verify field, whatever its risk.
- Tenet spec 0.1 (`notation/SPEC.md`), licensed under CC BY 4.0.
- Checker: rules N00 to N16.
- Reconciler: merges sets, asks questions, folds in answers, renders text,
  notation and state diagrams, and scores sets.
- Compiler: turns a checked set into acceptance tests, a steps file, a
  feature file and a trace table.
- Getting-started guide (`docs/GUIDE.md`).
- `trace_check.py --strict` and `--strict-orphans` fail a build on gaps.
- `AGENTS.md` for coding agents, and a GitHub Actions check.
