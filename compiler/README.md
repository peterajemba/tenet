# The compiler, first step: requirements to tests

`reqcompile.py` turns a requirement set in Tenet into
acceptance tests, before any code exists. It is the first step of the
compiler. Turning the tests into working code is a later step.

Like a compiler, it checks before it builds. If the notation checker finds an
error, it stops and lists the errors. `--force` builds anyway.

Once the `tenet` command is installed (see the top README), `tenet compile` runs this
script: type it wherever this page says `python compiler/reqcompile.py`.

## Try it

```bash
python compiler/reqcompile.py compiler/examples/gate_robot.tenet --out my_build
python -m unittest discover -s my_build
```

The fresh build fails on purpose: every step is a stub that says what to
write. That is the right starting point for acceptance tests: red until the
system does what the requirements say.

`compiler/examples/build/` shows the same build after a person wrote the
steps against `robot_sim.py`, a tiny invented robot. There, all 11 tests pass:

```bash
python -m unittest discover -s compiler/examples/build
python tools/trace_check.py compiler/examples/gate_robot.tenet compiler/examples/build --run
```

## What it writes

| File | What it holds | Can you edit it? |
|---|---|---|
| `test_SET.py` | One test per requirement and one per state table cell. Each names its requirement IDs in its name and in a `Covers:` line | No: compile again instead |
| `steps_SET.py` | The steps the tests call, such as `when_the_gate_is_opened(world)`. You write these | Yes: the compiler only adds stubs for new steps |
| `SET.feature` | The same tests as Given, When and Then scenarios, with the state table as a Scenario Outline | No |
| `SET_trace.md` | Each requirement with its risk, tests and Verify, and the table cells no requirement names | No |

## How a requirement becomes a test

- WHILE and WHERE clauses become Given steps, WHEN and IF clauses become When
  steps, and the response after "shall" becomes the Then step.
- A number with a unit becomes an argument, so "for 3 seconds" and "for 5
  seconds" share one step, `..._for_n_seconds(world, n)`.
- Each state table cell becomes a test: Given the state, When the event, Then
  the next state. Cells marked n/a are skipped.
- In Tenet 0.2, each priority that decides a next state becomes a test: Given
  the state, When both events happen on the same step (`when_events`), Then
  the winner's next state. Pairs whose guards can't hold together are skipped.
- A requirement with an open value in its Text, Measures or Verify compiles to
  a test that fails and names the value, because it can't be verified yet.
- Every file records the compiler version and a hash of the set, and the same
  set always compiles to the same files.

## From the reconciler to tests

```bash
python reconciler/reconcile.py A.tenet B.tenet --answers answers.txt --out merged.tenet
python compiler/reqcompile.py merged.tenet --out build
```

## Tests

```bash
python -m unittest discover -s compiler/tests -v
```
