# Getting started with Tenet

*What must hold, written so it can be checked.*

Copyright (c) 2026 Peter Ajemba. Licensed under CC BY 4.0, like the spec:
see `LICENSE-SPEC.md`.

This guide takes about 15 minutes. You'll write three requirements for an
invented smart door lock, check them, and turn them into acceptance tests.
The full rules are in `notation/SPEC.md`.

The commands start with `tenet`. Get it with `pip install .` in a copy of the
repository, or type `python -m tenet` in its place there.

## Why Tenet

A person reading a vague requirement fills the gaps with what they think you
meant. An agent fills them too, faster and with more confidence. Tenet
gives each requirement a fixed shape, so people and agents read it the same
way and a program with fixed rules can check it. No AI model takes part in
the checks, so the same file always gets the same findings.

## 1. Start from what you'd normally write

```text
The lock should open quickly when it gets the right code.
```

Put it in a file with a header, then check it:

```text
Tenet: 0.1
System: Lock

Glossary:
  Lock: the smart lock on one front door.
  Code: a 6-digit number that opens the Lock.

ID: R2
Text: The Lock should open quickly when it gets the right Code.
Pattern: Event
Risk: Medium
```

```bash
tenet req check draft.tenet
```

```text
draft.tenet:8: N09 error R2: missing Source, Verify (needed at risk Medium).
draft.tenet:9: N01 error R2: 0 'shall' found; state the response with 'shall'.
draft.tenet:9: N05 warning R2: 'quickly' can't be tested; give a number or a definition.
draft.tenet:9: N06 warning R2: pronoun 'it'; name the thing again.
draft.tenet:10: N04 warning R2: Pattern says Event but the text reads as Always.
2 errors, 3 warnings, 0 open values
```

Each line says what to fix. None of it needs judgment: a program can find all
of it, which leaves your reviewers free for the questions only people can
answer.

## 2. Fix it

```text
ID: R2
Text: WHEN a correct Code is entered, the Lock shall unlock within [1] second.
Pattern: Event
Source: [Owner interview]
Risk: Medium
Verify: Test: enter a correct Code; the Lock unlocks within 1 second.
```

- **WHEN** marks the condition, and the words after "shall" are the response.
  Together they are one behavior. The five patterns (Always, WHEN, WHILE, IF and
  THEN, WHERE) come from EARS, published by Alistair Mavin and colleagues in
  2009.
- **One "shall"** per requirement. Two responses are two requirements.
- **A number with a unit** replaces "quickly".
- **[Brackets]** mark a value nobody has settled yet. The checker lists each
  one as a question for the owner, so open decisions can't hide.
- **Verify** says how to show that the built system does this, by a test or an
  inspection. The checker checks the text; Verify is about the system. Every
  tenet needs one, whatever its risk.
- **Risk** sets which other fields you need. Low needs ID, Text, Pattern,
  Risk and Verify. Medium adds Source. High adds Why, and a state table row or a
  reason it needs none.

## 3. Check a whole set

`docs/examples/first_set.tenet` holds three requirements at three risk levels:

```bash
tenet req check docs/examples/first_set.tenet
```

```text
0 errors, 0 warnings, 5 open values
```

A clean result means the set is well formed, not that it's right. Whether
each requirement is needed, and whether it says what the owner meant, is
still a reviewer's call.

## 4. Merge sets from different people

When two groups write requirements for the same system, the reconciler merges
their sets, turns clashes and gaps into questions, and folds your answers back
in:

```bash
tenet reconcile \
  reconciler/examples/safety_workshop.tenet \
  reconciler/examples/product_workshop.tenet \
  --render questions
tenet reconcile \
  reconciler/examples/safety_workshop.tenet \
  reconciler/examples/product_workshop.tenet \
  --answers reconciler/examples/answers.txt \
  --out merged.tenet
```

It can also render a set as plain text or as a state diagram.

## 5. Turn requirements into tests

```bash
tenet compile docs/examples/first_set.tenet --out build
```

The compiler writes one acceptance test per requirement, a steps file for a
person or an agent to fill in, a Given, When and Then feature file, and a
trace table. Requirements with open values compile to tests that fail on
purpose until someone settles the value.

## Where to go next

- `notation/SPEC.md`: every rule, field and pattern.
- `notation/examples/robot.tenet` and `robot_flawed.tenet`: a larger set, and one
  that breaks every rule.
- `CONTRIBUTING.md`: how to suggest a rule or report a problem.
