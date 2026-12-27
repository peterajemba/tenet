# A realistic case: subscription billing

The warehouse robot in `reconciler/examples/` is small on purpose. This case is
closer to what teams really hand over. It is still invented: no real company,
product, person or data.

Two teams wrote notes on the same billing service. Finance cares about unpaid
use and card network fines. Product cares about not losing customers. Each set
of notes reads well on its own.

| File | What it is |
|---|---|
| `finance_notes.tenet` | Finance's notes: a state table with guards, retries and refunds, and a few gaps |
| `product_notes.tenet` | Product's notes: a different idea of what a failed charge and a cancellation do |
| `glossary.txt` | The one phrase the teams word two ways |
| `answers.txt` | What the invented owner decided |
| `billing.tenet` | The settled set that the four files above give |

## What the notes hide

```bash
python reconciler/reconcile.py \
  examples/billing/finance_notes.tenet \
  examples/billing/product_notes.tenet \
  --glossary examples/billing/glossary.txt
```

It asks 22 questions. These cost the most if nobody asks:

- **A failed charge does two things.** Finance marks the Subscription Past due
  (R2). Product leaves it Active for 7 days (R20). One says "a Payment fails",
  the other "a card is declined", so the clash shows only with the glossary
  file. Without it, there are 21 questions and this one isn't among them.
- **"The Customer cancels" ends the plan now, or at the end of the paid month.**
  Both teams called their requirement R5.
- **The Customer cancels on the step a Payment lands.** While Past due, one
  leads to Cancelled and the other back to Active. Neither team saw it.
- **"Suspended" means two things**: can't be used, or hidden from the Customer.
- **Nobody owns a claim.** Product says that a Customer can't cancel and
  resubscribe at once, and left open who vouches for it.

## Settle it

```bash
python reconciler/reconcile.py \
  examples/billing/finance_notes.tenet \
  examples/billing/product_notes.tenet \
  --glossary examples/billing/glossary.txt \
  --answers examples/billing/answers.txt \
  --out billing.tenet --strict
```

With the owner's answers, no question is left, the state table leaves 0 bits
open, and `--strict` passes. `answers.txt` is the record of who won and why
the set says what it says.

`../seeded_bugs/` plants bugs in the settled set, one at a time, to show what
the tools catch and what they can't.
