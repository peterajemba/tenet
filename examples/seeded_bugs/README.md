# Seeded bugs: what the tools catch, and what they don't

33 bugs, each planted on its own in the settled billing set
(`../billing/billing.tenet`), which has no findings before. There is at least
one for each checker rule, from N00 to N22. `bugs.json` holds the edits and the
findings to expect, and a test checks every one.

```bash
python examples/seeded_bugs/run.py
```

The second table matters as much as the first. The tools check form and
compare words by fixed rules. They don't guess at meaning, so some bugs pass
clean, and finding them stays with the people who read the set.

## Caught

| Bug | What the tools say |
|---|---|
| A header the notation doesn't have | N00 error |
| Two responses in one requirement | N01 error |
| Text that names no system and no condition | N02 error |
| IF with no THEN | N03 error |
| A Pattern that doesn't match the text | N04 warning |
| A word nobody can test | N05 warning |
| A pronoun that could mean two things | N06 warning |
| A term nobody defined | N07 error |
| A number with no unit | N08 error |
| A high-risk requirement with no reason | N09 error |
| One ID for two requirements | N10 error |
| A high-risk requirement that the state table never uses | N11 error |
| A next state that doesn't exist | N12 error |
| A state and event nobody thought about | N13 error |
| A state with no way out | N14 error |
| A value nobody has settled | N15 info. Listed as a question. It doesn't fail the check, but the compiled test fails until it is settled |
| A Terms field that names something undefined | N16 warning |
| The Customer cancels on the step a Payment lands, and nobody said which wins | N17 error |
| A row that says an event can't happen, when it can | N18 warning |
| Two priority lines for one state | N19 warning |
| A state table with no guards, so clashes can't be checked | N20 warning |
| Input rules that rule out every step | N21 warning |
| An input rule that nobody vouches for | N22 warning |
| Two teams, one condition, two responses | The reconciler asks `overlap:R2+R20` |
| The same clash in two wordings, with the glossary file | The reconciler asks `overlap:R2+R20` |
| A clash between guards that use more than 16 inputs | N17 warning. Not reported as a clash. The checker warns, naming each pair it couldn't check, and `--require-exact` fails |

## Missed, on purpose

| Bug | Why the tools can't see it |
|---|---|
| The same clash in two wordings, with no glossary file | The tools compare words, not meanings. Name the two wordings in a glossary file |
| A wrong number | 30 days is as well formed as 3. The owner has to know |
| A wrong next state | A failed Payment now lets a Suspended Customer back in. The table is complete and has no clash, so only a reader can object |
| A missing requirement | Nothing says that it was ever needed |
| A wrong input rule that hides a clash | The checker takes an input rule as true. That is why each one names its source |
| Two requirements that conflict under different conditions | R4 stops the retries and R23 goes on with them. The conditions differ, so nothing compares the two |
| A Verify that doesn't show the requirement holds | The checker sees that Verify is there, not that it is any good |
