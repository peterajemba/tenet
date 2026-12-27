# The requirements notation and its rule checker

A requirement set written in Tenet is a plain text
file, usually ending in `.tenet`. `reqcheck.py` reads it and reports what a
program can check with fixed rules. It uses no AI model, so the same file
always gets the same findings.

The full rules are in `SPEC.md`, "Tenet, version 0.4",
licensed under CC BY 4.0. This folder holds the reference checker for that
version.

## Run it

```
python notation/reqcheck.py notation/examples/robot.tenet
python notation/reqcheck.py notation/examples/robot_flawed.tenet
python notation/reqcheck.py FILE.tenet --json
python notation/reqcheck.py FILE.tenet --require-exact
```

Each finding is one line: file, line number, rule, severity, requirement, and
what to fix. The exit code is 1 if there is an error, otherwise 0, so it can
run in a build. With `--require-exact` it is also 1 when a state, a row or the
input rules use more than 16 inputs, so that part of the check wasn't done on
every step (`SPEC.md`, section 8, "The 16-input limit"). The checker always
warns when that happens, with or without the option.

## What it checks

| Rule | Severity | Checks |
|---|---|---|
| N00 | error | The file can be read: fields, header lists, table rows |
| N01 | error | Exactly one "shall" in each requirement |
| N02 | error or warning | Text starts with WHEN, WHILE, IF or WHERE, or with the system's name; keywords in capitals |
| N03 | error | IF has a THEN, and THEN has an IF |
| N04 | error or warning | Pattern is a known name and matches the keywords in the text |
| N05 | warning | Watch-list words that can't be tested, such as quickly or intuitive |
| N06 | warning | Pronouns: it, its, they, them, their, this, these, those |
| N07 | error | Capitalized words that aren't glossary terms |
| N08 | error | Numbers without a unit |
| N09 | error | Risk is Low, Medium or High, and the fields that risk needs are there |
| N10 | error | Each ID is used once |
| N11 | error | Each high-risk requirement is in a state table row, or says `Table: none` and why |
| N12 | error | State table rows name known states, events, next states and requirements |
| N13 | error | No empty cell in the state table |
| N14 | error | Every state has an event that leads out of it |
| N15 | info | Every open value in brackets, listed as a question for the owner |
| N16 | warning | The Terms field names only glossary terms |

## What it can't check

Whether a requirement is necessary, whether it says what the owner meant,
most conflicts between requirements, and most gaps. Those need a person.

## Tests

```
python -m unittest discover -s notation/tests -v
```

## For later tools

`parse()` returns a `RequirementSet` with the header, glossary, state table
and requirements, and `check()` returns a list of `Finding` objects. A later
tool can import both instead of reading the text again.
