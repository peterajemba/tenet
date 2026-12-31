# Instructions for coding agents

Tenet is a requirements language with its own tools. Follow these when you work
with requirements or `.tenet` files, in the Tenet repository or in any project
that uses Tenet. `tenet agents` prints this page wherever the `tenet` command is
installed. In a copy of the repository, `python -m tenet` works in its place.

1. **Don't invent or bypass rules.** After you edit a `.tenet` file, run
   `tenet req check FILE.tenet` and fix every error before you go on.
2. **Surface open questions.** If `tenet req check` lists open values, or
   `tenet reconcile` lists questions, stop and ask the person who owns the
   requirements. Don't pick a default, and don't fill in a bracketed value
   yourself. You may propose requirement edits, and you may draft answers in
   `answers.txt` as comment lines, `# proposed: KEY = answer`, which the tools
   don't apply: the owner accepts one by taking off the `# proposed:`. If you
   are told to build before the owner answers, or find a decision the set
   doesn't name, don't bury it in the code: write each one in a questions file:
   `KEY = what you assumed`, with an indented `why:` line, using the
   reconciler's keys or `ask:` for anything it doesn't ask about.
3. **Never silence a rule.** Don't change the checker, its watch list or a
   file's fields to make a finding go away. Fix the requirement, or ask.
   `tenet owner check BASE` lists commits that answer, settle, hide or silence
   something for the owner. When the owner tells you that they approve such a
   change, end the commit message with `Owner-approved: NAME`. Never write that
   line without their word.
4. **Compile before you implement.** Run `tenet compile SET.tenet --out build`
   to get the acceptance tests and the steps they call.
5. **Edit the steps file, never the compiled tests.** The tests belong to the
   requirements and are rebuilt every time the set changes. Write behavior in
   the steps file; the compiler only adds stubs there and never changes a step
   you wrote. Never hand-edit trace IDs: the requirement IDs in test names and
   Covers lines come from the set, and change only when the set changes.
6. **Check the trace before you finish.** Run
   `tenet trace check SET.tenet build --run` and make sure every requirement
   has a passing test. Report any test that serves no requirement, since it is
   behavior nobody asked for or a missing requirement.

Every tool uses fixed rules and no AI model, except that `tenet builder check`
calls the model that it tests. Run that one only when you are asked to: it takes
long and can cost money. If a tool and your own reading of a requirement
disagree, the tool's finding stands until the owner says otherwise.
