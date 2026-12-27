# Contributing

Thank you for helping improve Tenet and its tools.

## Reporting a problem

Open an issue with the smallest `.tenet` file that shows it, the command you
ran, what you expected and what you got.

## Suggesting a rule

The checker's rules are fixed and must give the same answer every time, so a
new rule needs:

- the mistake it catches, with a short example that breaks it and one that
  passes;
- why a program can find it without judgment (see "What Tenet doesn't do, on
  purpose" in the README);
- whether it should start as a warning (new rules do, for at least one
  version, so existing sets don't fail without notice).

Rule numbers are never reused.

## Changing code

- Python 3.10 or later, standard library only.
- The `tenet` command only passes on to the scripts. Put new behavior in a
  script, and a new script in the table in `tenet/cli.py`.
- Add or update tests, and run all the suites before you send a change:

```bash
python -m unittest discover -s notation/tests
python -m unittest discover -s reconciler/tests
python -m unittest discover -s compiler/tests
python -m unittest discover -s tools/tests
python -m unittest discover -s examples/tests
python -m unittest discover -s tenet/tests
```

- Example systems must be invented: no real company, product, person or data.

## Licenses

By contributing, you agree that code you contribute is released under the MIT
License (`LICENSE`) and that changes to the spec or guide are released under
CC BY 4.0 (`LICENSE-SPEC.md`).
