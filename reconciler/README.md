# The reconciler

The reconciler takes a few requirement sets written in Tenet,
merges them into one model, asks about the gaps and clashes, folds your
answers back in, and goes round again until nothing more can be settled. At
any point it can show the model as notation, as full requirements text, or as
a state diagram, with scores.

It uses fixed rules only, built on the notation checker in `notation/`. No AI
model takes part, so the same files and answers always give the same result.
It tells you that a set is well formed and where it needs the owner. It can't
tell you that the set is right.

Once the `tenet` command is installed (see the top README), `tenet reconcile` runs this
script: type it wherever this page says `python reconciler/reconcile.py`.

## Try the example

Two invented workshops wrote notes about the same warehouse robot.

```bash
python reconciler/reconcile.py \
  reconciler/examples/safety_workshop.tenet \
  reconciler/examples/product_workshop.tenet
```

That gives 10 questions. Among them: the two notes define "Robot" two ways,
disagree about what a moving robot does when the gate opens, and have R4
("finish the current Shelf move") and R12 ("Stop") giving different responses
under the same condition.

Now fold in the invented owner's answers:

```bash
python reconciler/reconcile.py \
  reconciler/examples/safety_workshop.tenet \
  reconciler/examples/product_workshop.tenet \
  --answers reconciler/examples/answers.txt \
  --out merged.tenet
```

No questions are left, the scores are 100, and `merged.tenet` passes the
notation checker with no findings.

## Answer questions as you go

```bash
python reconciler/reconcile.py A.tenet B.tenet --answers my_answers.txt --ask
```

It asks each open question, saves your answer in `my_answers.txt`, and goes
round again, because one answer can change the other questions. Press Enter to
skip a question. An answer the reconciler can't apply, or `skip`, leaves its
question open, and the report lists it under "Answers not applied yet". Each line of the answers file is `KEY = answer`; you can edit
it by hand and run again.

A question about a pair, such as `overlap:R12+R4`, names the pair in the order
the sets were read. An answer written under either order counts, so the same
answers file works whichever set you list first. A numbered answer keeps the
meaning of the option list its writer saw.

## Questions from a builder (new in 0.4)

Whoever builds from a set, a person or a coding agent, often has to decide
something the set leaves open. A questions file writes those decisions down
in a form the reconciler reads, so the owner sees them instead of finding
them in the code later:

```text
# KEY = what the builder assumed, with an optional indented why line.
cell-conflict:Moving|Gate opens = Stopped
  why: stopping is the safe reading of the two sets.
overlap:R4+R12 = R4 wins
ask:R8 = the Heartbeat timer starts again after Resume
  why: neither set says what happens to the timer once a Robot moves again.
```

Use the reconciler's own keys (`--render questions` lists them) for the
questions it asks, and write the chosen option's text, not its number. For a
decision the reconciler doesn't ask about, start the key with `ask:` and name
the requirement or the `STATE|EVENT` cell it concerns.

```bash
python reconciler/reconcile.py \
  reconciler/examples/safety_workshop.tenet \
  reconciler/examples/product_workshop.tenet \
  --answers reconciler/examples/answers.txt \
  --questions reconciler/examples/builder_questions.txt
```

The report then lists, under "From builders", the open questions a builder
answered, the builder answers that differ from the owner's, and the decisions
the set doesn't ask about, each with the file and line it came from. In the
example, the builder chose R4 where the owner chose R12, and made one decision,
about the Heartbeat timer, that neither set asks about. The reconciler never
applies a builder's answer. To accept one, the owner copies the line into the
answers file. `--questions` can be given more than once, one file per builder.

## Two teams, two wordings: `--glossary`

The reconciler compares conditions word for word, so "WHEN the Gate is opened"
and "WHEN the Zone door opens" don't meet, and a clash between them stays
hidden. A glossary file says which phrases mean the same:

```text
# canonical: alias1, alias2
the Gate is opened: the Zone door opens, the Gate opens
Stop: halt
```

```bash
python reconciler/reconcile.py A.tenet B.tenet --glossary glossary.txt
```

With it, the reconciler compares requirements as if every alias were its
canonical phrase, in the condition and in the response. Case and articles don't
matter, whole words only, and the longest phrase is taken first, once.

- **Nothing is rewritten.** Questions, merged sets and every other output keep
  each requirement's own wording. When only the glossary file makes two
  conditions the same, the question says so.
- **It is a lookup, not a guess.** Phrases that aren't in the file stay
  different, however close they sound.
- **A phrase means one thing.** If an alias is given to two canonical phrases,
  or is itself a canonical phrase, the reconciler stops with the line number.
  So does a line it can't read.

An alias is a claim that two teams mean the same thing, so the owner of the
requirements should agree to each line: a wrong one asks a needless question,
or, in a response, hides a real one. This file is separate from the `Glossary:`
header in a set, which says what a term means.

## Renders

| `--render` | Shows |
|---|---|
| `report` (default) | Scores, changes made, open questions, unused answers |
| `questions` | Open questions only |
| `notation` | The merged set in the notation |
| `text` | Full requirements text in Markdown, grouped by risk, with the state table |
| `diagram` | A Mermaid state diagram of the state table |
| `scores` | The three scores and the count of open questions |

## In a build

The reconciler exits with code 0 whatever it reports, unless you give a limit.
Each of these exits with code 1 and says why on standard error:

| Option | Fails when |
|---|---|
| `--max-ambiguity BITS` | The merged state table leaves more than BITS bits open, or the score can't be given |
| `--require-exact` | A state, a row or the input rules use more than 16 inputs, so part of the check wasn't done on every step |
| `--strict` | Either of the above, with a limit of 0 bits, or a question is still open, or the checker finds an error in the merged set |

Open questions matter here because two requirements can clash with no state
table to show it, so 0 bits alone doesn't mean that a set is settled.

## What it asks about

| Key | When |
|---|---|
| `glossary:TERM` | Two sets give a term different meanings |
| `same-id:ID:N` | Two sets give one ID different texts |
| `duplicate:A+B` | Two IDs have the same text |
| `cell-conflict:STATE|EVENT` | Two sets fill one state table cell differently |
| `overlap:A+B` | Two requirements give different responses under the same condition |
| `field:ID:FIELD` | A field the risk level needs is missing |
| `table:ID` | A high-risk requirement is in no state table row |
| `define:TERM` | A capitalized term isn't in the glossary |
| `unit:ID:NUMBER` | A number has no unit |
| `wording:ID:WORD` | A vague word or a pronoun |
| `split:ID` | More than one "shall" |
| `text:ID` | Text that fits no pattern |
| `cell:STATE|EVENT` | An empty state table cell |
| `way-out:STATE` | No event leads out of a state |
| `open:...` | A value in square brackets |
| `guard-overlap:STATE|A+B` | Two events can happen on one step in STATE and lead to different next states (0.2). The answer `A wins` puts A before B on that state's Priorities line. It never reverses the line, and if the line would then also decide a clash nobody has answered, the answer waits and the report says so |
| `guard:EVENT` | A set has guards, but EVENT has none (0.2). The answer is the guard |
| `guard-clash:EVENT` | Two sets give EVENT different guards (0.2) |
| `priority-clash:STATE` | Two sets give STATE different priority orders (0.2) |

Two fixes need no owner and are made for you: a keyword written in lower case
is put in capitals, and the Pattern field is set to match the keywords.

## Scores

- **Well formed:** the share of requirements with no form error (one "shall",
  a pattern, IF with THEN, glossary terms, units, unique IDs).
- **Complete:** the share of needed items that are filled and settled: the
  fields each risk level needs, the state table cells, and the glossary
  entries the text uses.
- **Testable:** the share of requirements with a way to verify them (Low risk
  needs none) and no vague words, pronouns or numbers without units.

All three measure form, not truth.

## Tests

```bash
python -m unittest discover -s reconciler/tests -v
```
