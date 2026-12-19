# Changes

Spec versions and tool versions are listed together. A spec version changes
when its rules change; the tools say which spec versions they read.

## Spec 0.1 and tools 0.1 (December 2026, not yet released)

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
