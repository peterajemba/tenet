# Tenet

*What must hold, written so it can be checked.*

Tenet is an open requirements language for writing clear, verifiable
specifications that people and agents read the same way. Each tenet pairs one
exact behavior with the check that shows it holds. The tools here check a set
of tenets, reconcile sets from different people and compile them into
acceptance tests. Version 0.1, a private draft.

Every tool here uses fixed rules. No AI model takes part in checking,
reconciling or compiling, so the same input always gives the same result.

## What's here

| Folder | Tool | What it does |
|---|---|---|
| `notation/` | `SPEC.md`, `reqcheck.py` | Tenet's specification, and a checker that applies it: checks a set of tenets against 16 fixed rules, and lists every open value as a question |
| `reconciler/` | `reconcile.py` | Merges several sets into one, turns gaps and clashes into questions, folds in answers, and renders the set as text, notation or a state diagram, with scores |
| `compiler/` | `reqcompile.py` | Turns a checked set into acceptance tests, with steps for a person or an agent to write, a Given, When and Then feature file and a trace table |
| `tools/` | `trace_check.py` | Traces requirement IDs to tests in both directions |

Every example system is invented for teaching: no real company, product,
person or data.

## What you need

Python 3.10 or later. Everything uses the standard library, so there's
nothing to install. Run commands from this folder.

## The loop in four commands

```
python notation/reqcheck.py notation/examples/robot.tenet
python reconciler/reconcile.py reconciler/examples/safety_workshop.tenet reconciler/examples/product_workshop.tenet --answers reconciler/examples/answers.txt --out merged.tenet
python compiler/reqcompile.py merged.tenet --out build
python tools/trace_check.py merged.tenet build
```

1. Write requirements in Tenet and check them.
2. Reconcile several sets and answer the questions until none are left.
3. Compile the settled set into acceptance tests, which fail until the steps
   and the system are written.
4. Trace every requirement to its tests.

Each folder has its own README. New to Tenet? Start with
`docs/GUIDE.md`.

## Tests

```
python -m unittest discover -s notation/tests
python -m unittest discover -s reconciler/tests
python -m unittest discover -s compiler/tests
```

## License

The code is released under the MIT License: see `LICENSE`.

Tenet's specification, `notation/SPEC.md`, and the guide,
`docs/GUIDE.md`, are licensed under Creative
Commons Attribution 4.0 (CC BY 4.0): see `LICENSE-SPEC.md`. You may share and
adapt it, including commercially, as long as you credit it.

## How to credit

> Tenet, version 0.1, by Peter Ajemba, licensed under CC BY 4.0.

`CITATION.cff` gives the same credit in a form GitHub and reference managers
read.
