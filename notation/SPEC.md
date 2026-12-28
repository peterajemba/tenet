# Tenet, version 0.5

*What must hold, written so it can be checked.*

> **New in 0.5:** a checker always warns when a check goes past its limit on inputs, so N17, N18 and N21 each cover one more case ("The 16-input limit" in section 8); one word for one thing, with condition, response, behavior, check and verify defined in section 2; who decides a risk level (section 6); and what a conforming tool leaves out on purpose (section 9). There is no new rule, and the file format is unchanged. Every 0.1 to 0.4 file stays valid and means the same, and the new findings are warnings, so a file that passed the 0.4 check still passes.
>
> **New in 0.4:** input rules, each with its source (section 4.6); an exact conflict check, so N17 reports a clash only when some step really has two next states (sections 4.5 and 8); an ambiguity score in bits (section 8.4); and rules N21 and N22. Every 0.1, 0.2 and 0.3 file stays valid and means the same. The exact check only removes N17 errors, and the new rules are warnings, so a file that passed the 0.3 check still passes.
>
> **New in 0.3:** three checker warnings, N18 to N20 (sections 4.5 and 8), and the rule that a step on which no event happens leaves the state as it is (section 4.5). Nothing a 0.2 file can say changes meaning, and every 0.1 and 0.2 file stays valid: the new rules are warnings, so a file that passed the 0.2 check still passes.
>
> **New in 0.2:** guards, priorities and rule N17 (sections 4.5 and 8). Everything a 0.1 file can say means the same in 0.2, and every 0.1 file stays valid.

Copyright (c) 2026 Peter Ajemba.

This specification is licensed under the [Creative Commons Attribution 4.0 International License (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/). You may share and adapt it for any purpose, including commercial use, as long as you give credit as described in "How to credit this spec" below and say whether you made changes. The reference tools in this repository are under the MIT License (`LICENSE`).

"Open" here means the rules are written down in full, so any person or any tool can follow them, and nothing depends on one vendor's product. The reference checker for this version is `notation/reqcheck.py`.

## How to credit this spec

When you use, quote or adapt this spec, credit it like this:

> Tenet Spec, version 0.5, by Peter Ajemba, licensed under CC BY 4.0.

Link to the source repository where you can. If you change the rules, say that your version is adapted from version 0.5 and what you changed, so readers don't take your rules for the original. A tool that implements the notation can say which version it reads. `CITATION.cff` at the top of the repository gives the same credit in a form that GitHub and reference managers read.

## 1. Purpose and scope

Tenet is an open requirements language. Each requirement written in it is a tenet: one exact behavior, with how to verify that the built system does it.

The notation gives each requirement a fixed shape, so that people and agents read it one way and fixed rules can check it.

Version 0.5 covers:

- the file format: a header, a glossary, an optional state table and requirement records
- the five text patterns and the rules for writing a requirement’s text
- the fields each requirement needs at each risk level
- open values, written in brackets
- optional guards and priorities for the state table's events (new in 0.2)
- optional input rules, with their sources (new in 0.4)
- 23 checker rules, N00 to N22, the ambiguity score and the checker’s output

Version 0.5 doesn’t cover merging several sets, finding most conflicts and gaps, or producing code or tests from a set. Those belong to later tools that build on this spec. Section 11 says how.

The five text patterns come from EARS, the Easy Approach to Requirements Syntax, published in 2009 by Alistair Mavin, Philip Wilkinson, Adrian Harwood and Mark Novak. This spec uses them as written and adds the fields, the file format and the checker rules.

## 2. Words used in this spec

- **Must:** a file that breaks the rule fails the check.
- **Should:** a file that breaks the rule gets a warning.
- **May:** optional.
- **System:** a thing the set describes, named in the header, such as a Robot or an Operator app.
- **Glossary term:** a word or phrase defined in the glossary. Glossary terms are capitalized in requirement text.
- **Open value:** anything in square brackets: a number, a name or a decision nobody has settled yet.
- **Set:** one file of requirements.
- **Condition:** when a requirement applies, the words after WHEN, WHILE, IF or WHERE. EARS calls the one after WHEN a trigger. An event's guard and an input rule are conditions too, written over the inputs.
- **Response:** what the system does then, the words after “shall”.
- **Behavior:** a condition and its response together, which is what one requirement states.
- **Check:** to hold a set against the rules in section 8. A program does it.
- **Verify:** to show, by a test or an inspection, that the built system does what a requirement says. The Verify field says how.

## 3. A file at a glance

An invented warehouse robot, cut down from the example in the repository:

```text
Tenet: 0.1
System: Robot, Operator app

Glossary:
  Robot: one warehouse robot that carries Shelves inside the Zone.
  Gate: the only door into the Zone.
  Zone: the fenced floor area where Robots work.
  Stop: come to a full stop and hold position.

States: Moving, Stopped
Events: Gate opens, Resume pressed

State table:
  Moving | Gate opens | Stopped | R12
  Moving | Resume pressed | Same |
  Stopped | Gate opens | Same | R12
  Stopped | Resume pressed | Moving | | only if the Gate is closed

ID: R12
Text: WHEN the Gate is opened, every Robot in the Zone shall Stop.
Pattern: Event
Terms: Gate, Robot, Zone, Stop
Source: [site safety officer]
Why: People enter the Zone only through the Gate.
Risk: High
Verify: Test: open the Gate during a run; every Robot Stops.
```

## 4. File format

### 4.1 Lines

- A file is plain UTF-8 text. A file name ends in `.tenet`, or `.ten` for short. A folder named just `.tenet` is not a set: it is where tools may put what they make.
- A line that starts with `#` is a comment. Blank lines are ignored.
- Every other line that starts at the left edge is `Name: value`.
- An indented line continues the field above it, or adds an item to the header list above it.

### 4.2 Header

The header comes before the first requirement.

| Header | Need | What it holds |
| --- | --- | --- |
| Tenet | Should | The spec version the file follows, such as 0.5. Checkers also read the older name, `Notation` |
| System | Must | The systems the set describes, separated by commas. Each counts as a glossary term |
| Glossary | Must, when the text uses capitalized terms | One indented line per term: `Term: meaning`. A term can be several words |
| Units | May | Extra units this set uses, separated by commas, such as `crate, crates` |
| States | Must, with a state table | The states, separated by commas |
| Events | Must, with a state table | The events, separated by commas |
| Inputs | Must, with Guards (new in 0.2) | The boolean inputs that guards read, separated by commas. Each name is letters, digits and underscores, such as `gate_open` |
| Guards | May (new in 0.2) | One indented line per event: `Event: condition` (section 4.5) |
| Input rules | May (new in 0.4) | One indented line per rule: a condition over the inputs that holds on every step, then its source, such as `not (gate_open and battery_low) \| source: site safety officer` (section 4.6) |
| Priorities | May (new in 0.2) | One indented line per state: `State: Event > Event > ...`, the first named event winning (section 4.5) |
| State table | Must, when the set has a high-risk requirement that depends on state | One indented row per cell (section 4.4) |

### 4.3 Requirement records

A requirement starts at a line `ID: ...` and runs to the next `ID:` line or the end of the file.

| Field | Need | What it holds |
| --- | --- | --- |
| ID | Must, at every risk | A name used once in the set, such as R12, R5a or R-power |
| Text | Must, at every risk | The requirement itself, written to section 5 |
| Pattern | Must, at every risk | Always, Event, State, Unwanted, Optional or Complex |
| Risk | Must, at every risk | Low, Medium or High (section 6) |
| Source | Must, at Medium and High | Who or what the requirement came from |
| Verify | Must, at every risk | How to show it is met, such as a test or an inspection |
| Why | Must, at High | The reason the requirement exists |
| Terms | May | The glossary terms the text uses |
| Measures | May | The numbers in the text and what happens at each limit |
| Table | May | For a high-risk requirement in no state table row: `none`, then the reason |

A file may add fields of its own. Checkers ignore fields they don’t know, so a team can extend the notation without breaking the core.

### 4.4 State table rows

Each row is one cell of the table, written as:

```text
state | event | next | requirement IDs | note
```

- **State** must be in States, and **event** must be in Events.
- **Next** must be a state, `Same`, `n/a` or an open value in brackets.
- **Requirement IDs** name the requirements the cell carries out, separated by commas. It may be empty.
- **Note** is free text, such as a condition. Open values in a note count as questions.
- Every pair of state and event must have exactly one row, so an empty cell is a gap anyone can see.
- Every state must have at least one event that leads to a different state.

### 4.5 Guards and priorities (new in 0.2)

Version 0.1 reads each state table cell as one state and one event, and says nothing about two events that are true on the same step. Requirements written over conditions that are checked on every step, such as "when the pilot is in control" and "when the data is good", often have such events, and that is where they clash. A guard says when an event holds, so the checker can see the clash.

A guard is a condition over the inputs, built from input names, `not`, `and`, `or`, brackets, `true` and `false`:

```text
Inputs: gate_open, battery_low, resume

Guards:
  Gate opens: gate_open
  Battery low: battery_low
  Resume pressed: resume and not gate_open and not battery_low
```

On a step, every event whose guard is true happens. If none happens, the state stays as it is. In one state, two rows whose events can happen together must lead to the same next state, where `Same` means the row's own state. When they lead to different states, the owner says which wins in Priorities, or narrows a guard:

```text
Priorities:
  Moving: Gate opens > Battery low
```

A priority line holds for its state only. It orders the events it names, the first one winning; events it doesn't name aren't ordered. An event that another happening event beats doesn't decide the step (new in 0.4): two rows clash only when, on some step, both events happen, no happening event beats either of them, and they lead to different next states. So a clash that a higher event always settles, because it happens whenever both do, isn't a clash. Version 0.3 checked one pair at a time and reported such a clash too. Rows whose next state is `n/a` or an open value are left out of the check, since they're already questions. A row that says `n/a` still needs its event to be impossible in that state: when the event's guard can be true, the step has no next state, and the checker warns under N18 (new in 0.3). A state has at most one priority line, and each event appears in it once (N19, new in 0.3).

Guards are optional. A set without them is read as in 0.1, but the checker can't tell which of its events can happen on the same step, so it can't show that the table gives one next state on every step. When such a set has a state whose rows lead to different next states, the checker says so once, under N20 (new in 0.3). When a set has guards, every event should have one, so the checker can check every pair.

### 4.6 Input rules (new in 0.4)

Guards say when each event holds, but some combinations of inputs can't happen at all: a door can't be fully open and fully shut at once, and a gate can't be open while its lock is shut. Without a way to say so, the checker reports clashes on steps that never come. An input rule says which inputs can't be true together:

```text
Input rules:
  not (gate_open and battery_low) | source: site safety officer | why: the Gate locks while a Robot charges
  not door_open or stopped | source: [lift supplier]
```

Each rule is a condition, written as a guard is, that holds on every step. The checker then tries only assignments that keep every rule: N17 and N18 look for clashes and impossible `n/a` rows on those steps alone, the ambiguity score (section 8.4) counts only those steps, and the compiler writes no priority test for two events the rules keep apart. A rule may name inputs that no guard uses; the checker brings in every rule that shares an input with the guards it is checking, and every rule that shares an input with those, up to the 16-input limit.

An input rule is a claim about the world the system runs in, so it needs the same care as a requirement: a wrong rule hides real clashes. So after the condition, separated by `|`, each rule names its `source:`, who or what says the inputs can't be true together, and may give a `why:`. A rule with no source gets a warning under N22, and a source in brackets is an open value like any other. Other fields after a `|` are ignored, as in requirement records. If the rules can't all hold at once, no step is possible, and the checker warns under N21. A single rule may follow the header on the same line.

## 5. Writing the Text

### 5.1 Patterns

| Pattern | Shape | Example (invented) |
| --- | --- | --- |
| Always | The \[system\] shall \[response\]. | The Robot shall travel at no more than 1.5 metres per second. |
| Event | WHEN \[condition\], the \[system\] shall \[response\]. | WHEN the Gate is opened, every Robot in the Zone shall Stop. |
| State | WHILE \[state\], the \[system\] shall \[response\]. | WHILE an Emergency stop is in effect, the Robot shall accept no command except Resume. |
| Unwanted | IF \[unwanted condition\], THEN the \[system\] shall \[response\]. | IF the Robot has not received a Heartbeat for 3 seconds, THEN the Robot shall Stop. |
| Optional | WHERE \[feature is present\], the \[system\] shall \[response\]. | WHERE the Zone has a second Gate, the Robot shall treat either Gate opening as the Gate opening. |
| Complex | Two or more of the keywords together. | WHILE carrying a Shelf, WHEN an obstacle is within 0.5 metres, the Robot shall Stop. |

### 5.2 Rules for the text

1. The text must have exactly one “shall”. Two responses are two requirements.
2. The text must start with WHEN, WHILE, IF or WHERE, or, for the Always pattern, with a system’s name. An article may come first (The, A, An, Each, Every, All, No).
3. Keywords should be written in capitals, so they can’t be confused with ordinary words.
4. IF must have a THEN, and THEN must have an IF.
5. The Pattern field should match the keywords in the text.
6. Every capitalized word or phrase, other than a keyword or the article at the start, must be a glossary term. A term’s plain endings count as the term: Stop, Stops, Stopped, Stopping.
7. Every number must have a unit. A percent sign counts as a unit. Common units are built in, and the Units header adds more.
8. The text should name things again instead of using the pronouns it, its, they, them, their, this, these or those.
9. The text should avoid words that can’t be tested, such as fast, quickly, easy, intuitive, smoothly, appropriate, as needed, where possible, real time and and/or. The checker’s watch list is the full list for version 0.5, unchanged from 0.1.
10. A value nobody has settled yet goes in square brackets: `within [2] seconds`, `Source: [site safety officer]`.

“That” is left off the pronoun list on purpose. Fixed rules can’t tell “that” as a pronoun from “that” starting a clause, so a reviewer checks it.

## 6. Risk levels

Match the precision of a requirement to what a wrong build would cost.

The person who writes a requirement proposes its level, and the owner of the requirements decides it. A tool must not work out or change a level by itself. The level sets which fields the requirement needs, and nothing else: it doesn't say which of two clashing requirements wins.

| Risk | Examples | What the requirement needs |
| --- | --- | --- |
| Low | Colors, layout, wording on a screen | ID, Text, Pattern, Risk, Verify |
| Medium | Money, personal data, customer trust, losing work | Low’s fields, plus Source |
| High | Safety, security, anything a regulator checks | Medium’s fields, plus Why, and a row in the state table or `Table: none` with the reason |

For high-risk behavior that depends on state, the state table is the clearest form: it shows, for each state and each event, what happens next.

## 7. Open values

An open value is honest about what isn’t settled. The checker lists every one as a question for the owner, with its requirement and field. A set with no open values is either finished or hiding its gaps, and a reviewer should know which.

A bracketed number keeps its unit check: `within [2] seconds` passes, `within [2]` fails.

## 8. Checker rules

A checker for version 0.5 applies these rules and no others. The rules are fixed: no AI model takes part, so the same file always gets the same findings. A checker for version 0.4 applies the same rules, and above 16 inputs it warns only about a pair of events it left unchecked. A checker for version 0.3 applies N00 to N20, checking N17 one pair at a time, and one for version 0.2 applies N00 to N17.

| Rule | Severity | What it flags |
| --- | --- | --- |
| N00 | Error | A line the checker can’t read: not `Name: value`, a bad glossary line, a short table row, an unknown header; and, in 0.2, a guard that can’t be read or uses a name not in Inputs, Guards with no Inputs, or a guard or priority line naming an unknown event or state |
| N01 | Error | More or fewer than one “shall” |
| N02 | Error | Text that starts with neither a keyword nor a system’s name. A warning when the keyword isn’t in capitals |
| N03 | Error | IF with no THEN, or THEN with no IF |
| N04 | Error or warning | An unknown Pattern name (error), or a Pattern that doesn’t match the keywords (warning) |
| N05 | Warning | A watch-list word |
| N06 | Warning | A pronoun from the list in section 5.2 |
| N07 | Error | A capitalized word or phrase that isn’t a glossary term |
| N08 | Error | A number with no unit |
| N09 | Error | A Risk that isn’t Low, Medium or High, or a field that the risk needs is missing |
| N10 | Error | A missing ID, or an ID used twice |
| N11 | Error | A high-risk requirement in no state table row and with no `Table: none` reason |
| N12 | Error | A table row with an unknown state, event or next state, a cell filled twice, a row naming a requirement that isn’t in the set, or a table with no States or Events |
| N13 | Error | An empty cell in the state table |
| N14 | Error | A state with no event that leads out of it |
| N15 | Info | Every open value, as a question for the owner |
| N16 | Warning | A Terms field naming something that isn’t a glossary term |
| N17 | Error or warning (new in 0.2) | Two rows of one state whose events can happen on the same step, with no happening event beating either (exact check new in 0.4), and lead to different next states, with no priority between them, shown with one input assignment where both hold (error); or, when a set has guards, an event with no guard, or a state (new in 0.5), or a pair of guards, with more inputs than the checker tries (warning) |
| N18 | Warning (new in 0.3) | When a set has guards, a row whose next state is `n/a` while its event's guard can be true, shown with one input assignment where it holds: on that step the table gives no next state. Also a row it can't check, because the guard uses more inputs than the checker tries (new in 0.5) |
| N19 | Warning (new in 0.3) | A second priority line for one state, which the checker ignores, or a priority line that names an event more than once |
| N20 | Warning (new in 0.3) | A state table with no guards in which some state has rows leading to different next states, named in the message: the checker can't tell whether those events happen on the same step, so it can't check them for clashes. Rows whose next state is `n/a` or an open value are left out |
| N21 | Warning (new in 0.4) | Input rules that can't all hold at once, so no step is possible, or rules that use more inputs than the checker tries, so it can't tell (new in 0.5). N00 also covers an input rule that can't be read or uses a name not in Inputs, and Input rules with no Inputs |
| N22 | Warning (new in 0.4) | An input rule with no `source:`. N00 also covers a part after the condition that isn't `name: value` |

A clash under N17 is an error, so a set whose requirements conflict fails the check and doesn't compile. That fits section 10: N17 can only fire on a set that has guards, and guards are new in 0.2, so no existing set fails without notice. A checker decides it by trying every assignment of the inputs that the state's guards use, so it needs no solver and always gives the same answer (new in 0.4; version 0.3 tried the inputs of the two guards only, and ignored third events).

**The 16-input limit.** The reference checker tries at most 16 inputs together, that is 65,536 assignments, counting the inputs that input rules bring in. Above that, it does less, and always says so with a warning (new in 0.5 for all but the pair of guards):

| What uses more than 16 inputs | What the checker does | What that costs |
| --- | --- | --- |
| The guards of one state | Checks one pair of events at a time, as 0.3 does (N17 warning naming the state) | It still finds every clash between the pairs it checks, since a clash is always between two events. It can also report one that a third event always settles |
| The two guards of one pair | Doesn't check the pair (N17 warning naming the pair) | A clash between those two events can be missed |
| One guard whose row says `n/a` | Doesn't check the row (N18 warning) | A step with no next state can be missed |
| The input rules | Doesn't check that they can all hold (N21 warning) | Rules that rule out every step can be missed |

So above the limit, a state with no N17 error and no pair left unchecked still has one next state on every step. The ambiguity score isn't given for a state above the limit. For a set where nothing may go unchecked, `--require-exact` makes the checker, or the reconciler on the merged set, exit with code 1 when it gives any of these warnings. The remedy is a smaller state: split it, or replace several inputs with one that names what they mean together. A solver such as Z3 could go further, but it is left out on purpose: the tools run on standard Python alone, and a second engine could pick a different example step for the same file.

With the exact check, N17 is silent exactly when the table gives one next state on every step, as long as every event has a guard, no row says `n/a` and no next state is an open value: N18, N20 and N15 report the cases left out. A clean result then means the table is settled, and a clash means some step has two possible next states. The reference checker's tests check this both ways on random tables.

Guards stay true-or-false on purpose. Conditions on numbers, such as `speed > 1.5`, would need a solver to check, and Tenet's tools run on standard Python alone.

### 8.1 Output

Each finding is one line:

```text
FILE:LINE: RULE SEVERITY WHERE: MESSAGE
robot_flawed.tenet:42: N03 error R40: IF with no THEN.
```

The last line counts errors, warnings and open values. A checker should exit with code 1 when there is an error and 0 otherwise, so it can run in a build. With `--require-exact`, it also exits with code 1 when part of the check wasn't exact, and says why on standard error. With `--json`, the reference checker prints the same findings as a list of objects. Section 8.4 describes one more line, the ambiguity score, which comes before the counts (new in 0.4).

### 8.2 What the reference checker finds in the flawed example

The repository’s `robot_flawed.tenet` plants at least one mistake for each rule from N01 to N16. The checker reports 18 errors, 8 warnings and 4 open values on it, including:

- R5: two “shall”, the word “quickly” and the pronoun “it”
- R40: IF with no THEN, and “Safety PLC” capitalized but not in the glossary
- R41: “rest for 30” with no unit, a missing Verify field, and the ID used twice
- The state table: a next state that isn’t a state, an empty cell, and states with no way out

The clean example, `robot.tenet`, gets no errors and 14 open values. Its table has no guards, so it also gets one N20 warning (new in 0.3), which says that the checker can't look for clashes between its events.

### 8.3 What the reference checker finds in the guard examples

`robot_guards.tenet` has a Robot that Stops when the Gate opens and drives to its Dock when its Battery is low. Both can happen on one step, so the checker reports two N17 errors, for the Moving and Docking states, and shows `battery_low true, gate_open true` as the step where both hold. `robot_guards_settled.tenet` adds the owner's answer, `Gate opens > Battery low`, in both states, and passes with no findings. The compiler then writes a test for each priority, in which both events happen on one step and the Robot Stops.

### 8.4 The ambiguity score (new in 0.4)

When every event has a guard, the reference checker also says how much of the state table's behavior the set still leaves open, in bits, on a line before the counts:

```text
Ambiguity: 2.00 bits left open in the state table (Moving 1.00, Docking 1.00).
```

The score counts the ways the owner could still settle the table. A way to settle it picks a next state for every row whose next state is an open value, and an order of a state's events that keeps its priority line. On each step, the first happening event in that order decides, and a step with no event keeps the state. For each state, the checker counts how many different behaviors its steps can have across all the ways to settle it, over every assignment of the inputs its guards use. The state's share is the base-2 logarithm of that count, and the set's score is the sum of the shares. A set scores 0 exactly when every way to settle it gives the same behavior.

In the guard example, each of Moving and Docking has one step where the Gate opens and the Battery is low, with two possible next states, so each leaves 1 bit and the set leaves 2. A row whose next state is open, in a set with five states, leaves log2 5, about 2.32 bits, when its event can decide a step. Rows that say `n/a` are left out, as are events that a holding event always beats.

The score isn't a rule: it never fails a check on its own, and it isn't counted in the last line. A team that wants a build to stop on an unsettled table sets a limit: `--max-ambiguity BITS` makes the reference checker exit with code 1 when the score is above the limit or can't be given, and `--strict` is `--max-ambiguity 0` with `--require-exact`. The checker gives no score for a set without guards, or with an event that has no readable guard, and says why. It skips a state whose guards use more than 16 inputs, or that has too many ways to settle to count, and says which. `--ambiguity` prints the score as JSON, with each state's share.

## 9. What fixed rules can’t check

A checker can’t tell whether a requirement is necessary, whether it says what the owner meant, whether two requirements conflict in meaning beyond the clashes guards can show, or what the set leaves out beyond its state table. A clean result means the set is well formed, not that it is right. Those judgments need a person.

Some things are left out on purpose, so that the same file always gets the same findings and any tool can follow this spec:

- **Meaning.** A conforming checker doesn't use an AI model or any other measure of how alike two phrases are. A tool may compare phrases that a person has listed as the same, as the reference reconciler does with a glossary file.
- **Decisions.** A conforming tool reports what is open and doesn't settle it: no default values, no winner picked by risk or by order.
- **Conditions on numbers.** Guards and input rules stay true or false (section 8).

## 10. Versions and change

- A file states its version in the `Tenet:` header, and a checker states which versions it reads.
- A rule’s number is never reused for a different rule.
- A new rule starts as a warning for at least one version before it can become an error, so existing sets don’t fail without notice. A rule that can only fire on something new in the same version, as N17 can only fire on guards, may start as an error.
- Within a major version, a file that passes stays readable: fields can be added, never removed or renamed.

## 11. Built for later tools

The reference checker reads a file into a small model: the set, with its systems, glossary, units, states, events, table rows and requirements, each requirement with its fields and line numbers. Its findings come back as a list, each with a rule, a severity, a line and a message.

Later tools can build on that model instead of reading the text again:

- A **reconciler** could read several sets into one model, compare their terms and states, turn open values and empty cells into questions, and write the answers back into the notation.
- A **compiler** could take a set that passes the checker and produce acceptance tests from each Verify field, then code that has to pass them.

- A **questions file** could carry a builder's open decisions back to the owner. The reconciler in this repository reads one in the answers file's `KEY = answer` form (new in 0.4; see `reconciler/README.md`).

Neither is part of the spec itself; the reconciler and the compiler in this repository are such tools.

## 12. Open questions for the next version

- **High-risk without a table:** Tenet lets a high-risk requirement skip the state table with `Table: none` and a reason, such as a speed limit that holds in every state. Keep that, or require a table row always?
- **Watch list:** the list is a first cut. Which other words do teams misuse often enough to belong on it?

## Sources

- Alistair Mavin, Philip Wilkinson, Adrian Harwood and Mark Novak, [Easy Approach to Requirements Syntax (EARS)](https://research.manchester.ac.uk/en/publications/easy-approach-to-requirements-syntax-ears/), 17th IEEE International Requirements Engineering Conference (RE ‘09), 2009, pages 317 to 322.
