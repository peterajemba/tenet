# Glossary

Plain-language definitions for the terms used in the designer. See [designer.md](designer.md) for the full spec.

## Core concepts

- **Trait:** A fact or guess that affects the design and is out of our control (for example, `needs_search_indexing`). Has a `question` and allowed `values`.
- **Rule:** The reasoning for making a decision given a set of traits and earlier rules. In our control. Has a `question` and mutually exclusive `options`.
- **Option:** One possible choice inside a rule. Only one option can be selected per rule.
- **Decision:** The option selected for a rule. Can come from the rules automatically or from a person.
- **Design:** The full set of decisions for a system (stored alongside the system's recorded traits in `<system>.design.yaml`).
- **Level:** What one value covers, ordered broadest first (for example, `app`, then `feature`). A rule can only read names at its own level or a broader one.
- **Component:** One named item at a lower level (such as `checkout` or `search` at the `feature` level).

## Rule fields

- **`applies_when`:** Condition saying when a rule applies. If it fails, the rule is skipped. Omitting it means the rule always applies.
- **`when`:** Says how an option is selected. Either a condition map, `ask`, or `otherwise`.
- **`possible_when` (limit):** Hard constraint from outside our control that must hold for an option to be possible. Names only traits, never rules.
- **Condition:** A map of trait or rule names to allowed values. Multiple keys mean AND; a list of values means OR.
- **`otherwise` (default):** Selected when no other possible option's condition matches and every other option's traits are recorded. At most one per rule, placed last.
- **`ask`:** Never selected automatically. A person must choose it.

## Trait sources (`by`)

- **`probe`:** Checked directly against a running system, API, or test.
- **`docs`:** Taken from documentation.
- **`person`:** Confirmed directly by a person.
- **`guess`:** A guess recorded when there is no other way to verify. It unblocks evaluation like any other recorded value, stays marked with `by: guess`, and must include the reason in `evidence`.
- **`evidence`:** What backs up a trait's value (a link, probe output, or reasoning).

## Decisions and status labels

- **`decided`:** The rule has a decision matching the rules (or no deviation).
- **`deviation`:** A decision that differs from what the rules decide. Must record a `deviation` reason explaining the outcome.
- **`a person's decision`:** The rules left the decision to a person (`ask` or no possible option). Must record a `why`. Not a deviation.
- **`waiting`:** The rule cannot finish yet because a trait or earlier rule it needs is not recorded.
- **`no decision`:** The rule applies and can be decided, but no decision is recorded in the design file yet.
- **`skipped`:** The rule does not apply because its `applies_when` failed or an earlier rule it reads was skipped.
- **`ruled out`:** An option whose `possible_when` failed. Neither the rules nor a person can select it without fixing the trait first.

## Files

- **Rules file (`rules.yaml`):** Holds `levels`, `traits`, and `rules`.
- **About file (`<rules-name>.about.yaml`):** Optional one-sentence plain-language descriptions for each rule option.
- **Design file (`<system>.design.yaml`):** Holds one system's recorded `traits` and `decisions` against a rules file.
