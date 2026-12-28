# System Designer

A standalone prototype experiment exploring a tool that helps teams and agents research a system's context, turn facts and guesses into decisions, and see how a design fits together. It is separate from the rest of the Tenet repo. See [glossary.md](glossary.md) for terms.

## Overview

We keep three things separate:

- **Traits** are facts and guesses that affect the design. They are usually out of our control.
- **Rules** are the reasoning for selecting an option given a set of traits. They are in our control.
- **Decisions** are the outputs produced by running the rules on a set of traits. Together, they form a system's **design**.

A deterministic program turns traits and rules into decisions. Rules are short, readable YAML that forms a DAG, and a renderer draws them as an interactive graph.

## Rules Format (Graph Design)

A rules file holds two maps, `traits` and `rules`, each keyed by name, plus an optional `levels` map. Together they say which traits to record and which rules to evaluate, and in what order.

### Traits

A trait is a fact or guess that is out of our control: its value is the same whatever we design.

- It has a `question` and a short list of possible `values` (often `yes` or `no`, or a small list).
- It is recorded from `probe` (calling a live API or running a test), `docs`, `person`, or `guess`, with evidence saved alongside it.
- Any recorded value (including a `guess`) unblocks evaluation; guesses stay marked with `by: guess` so reviewers can see what depends on them.
- If a trait has no recorded value, every rule that needs it goes to a person.

### Rules

A rule is the reasoning for a decision. It is in our control: we choose how it selects an option.

- It has a `question` and a map of `options`, each with a `when`. Only one option can be chosen at a time.
- `applies_when` says when the rule applies. Leave it out and the rule always applies.

To tell a trait from a rule, ask whether anything we design could change the answer. If nothing could, it is a trait. If something could, it is a rule.

For example, "Do pages need to be indexed by search engines like Google?" is a trait (`yes` or `no`). The rule "How should pages be rendered?" has options `server_rendered`, `static_site`, and `client_spa`. When pages need search indexing, select `server_rendered`.

### Levels

A level says what one value covers, such as the whole app or one feature.

- List levels in `levels`, broadest first, each with a one-line description. A rules file can have as many levels as it needs.
- When `levels` is present, every trait and rule has a `level`. Lower levels can have different values and decisions for each component.
- A rule reads only names at its own level or a broader one.
- Without `levels`, there is one level and nothing sets `level`.

### Options and Limits

Every option requires a `when`, which is one of three things:

- **A condition:** selects the option when it matches. Conditions reference traits and options from earlier rules.
- **`ask`:** never selected automatically. Only a person selects it.
- **`otherwise`:** the default, selected when no other option matches. At most one per rule, placed last by convention.

An option can also have `possible_when`, a hard limit from outside our control that must hold for the option to be possible at all.

- `when` is a preference among possible options; `possible_when` is what is possible.
- `possible_when` names only traits, never rules.
- An option with no `possible_when` is always possible.

### Option Descriptions

Each option can have a one-sentence plain-language description stored beside the rules in `<rules-name>.about.yaml` (mapping rule name → option name → sentence), so the rules file holds only logic. Descriptions are optional.

### Conditions

`applies_when`, `possible_when`, and each option's `when` use the same syntax: a map of trait or rule names to allowed values.

- Multiple keys mean AND: every name must match.
- A list of values means OR: any one matches. A single value is a list of one.
- Empty conditions (`{}`) are not allowed.

### Evaluation Rules

- **Done and skipped:** A trait is done when it has a recorded value (including `by: guess`). A rule is done when an option is selected. A rule is skipped when its `applies_when` fails, or when an earlier rule it names is skipped.
- **Limits first:** Any option whose `possible_when` fails is ruled out and cannot be selected by a condition, the default, or a person (fix the trait first). Options referencing unrecorded traits are not ruled out yet.
- **Single or zero possible options:** If only one option remains possible, it is selected. If none are possible, a person decides and the gap is noted.
- **Matching:** Option order never matters because no two options may overlap. A missing trait value never falls through to the default: the default (and a person's decision) waits until every trait named by the options is recorded.
- **Overrides:** A person can override any decision among the possible options. Downstream rules are re-evaluated and previously skipped rules are re-checked.
- **Order of work:** A rule is ready when every earlier rule it names is done. Check `applies_when` traits first; if it still applies, check option traits. Ready rules can run in parallel, and a rule selects as soon as one condition matches. Traits are researched only when a ready rule needs them.

### Checks

- Every name in a condition is a defined trait or rule, with no name collisions between traits, rules, and options.
- Every value belongs to that trait's `values` or that rule's `options`.
- Rules form a DAG (no loops).
- Every option has a `when`, and no `when` or `possible_when` is empty.
- `possible_when` names only traits.
- No two options of a rule can match the same values.
- At most one `otherwise` per rule, placed last.
- With `levels`, every trait and rule has a valid `level` and reads only its own level or a broader one.
- Every entry in `<rules-name>.about.yaml` names a real rule and option.

Not checked yet:

- Whether an option's `when` contradicts its own `possible_when` (making it impossible to select).
- Whether a rule's `applies_when` can ever be satisfied (dead rules).
- Whether a trait or rule is unused.

### Add Later

- **OR across names:** allow a condition to be a list of condition maps where any matching map succeeds.
- **Reasons:** record the exact path for why each option was selected, tagging default and human decisions.

### Example

See [designs/rules.yaml](designs/rules.yaml) (with descriptions in [designs/rules.about.yaml](designs/rules.about.yaml) and a walk-through in [designs/shop-app.design.yaml](designs/shop-app.design.yaml)). It demonstrates:

- **Ready from the start:** `rendering` waits on no other rules.
- **Levels:** `rendering` and `auth_mode` at `app`; `offline_cache`, `updates`, `data_access`, and `caching` at `feature`.
- **Gating:** `rendering: server_rendered` skips `offline_cache`.
- **Combining rules:** `data_access` reads both `auth_mode` and `updates` with no `applies_when`.
- **Limits:** `live_push` requires `supports_push: yes`.
- **Default:** `needs_search_indexing: no` and `offline_required: no` select `client_spa`.
- **`ask`:** `custom_sync` is never selected automatically.
- **Gap:** in `caching`, `allows_stale_data: no` matches neither option and has no default, so a person decides.

## Design File Format

A design file records one system's walk through the rules in `<system>.design.yaml`. Examples in this repo live in `designer/designs/`; in real projects, `<system>.design.yaml` lives alongside the system's code.

### Structure

- `rules`: path to the rules file.
- `system`: the system's name.
- Top-level `traits` and `decisions`: the broadest level.
- `levels:`: narrower levels keyed by the exact level name from the rules file (e.g., `levels: feature: checkout:`), each holding `traits` and `decisions`.
- Group identical components in one entry by listing them under `items:`.
- Without `levels` in the rules file, only top-level `traits` and `decisions` are used.
- Prototype limit: with 3 or more levels, lower-level entries currently inherit only the broadest level's traits and decisions, not a parent entry in a middle level.

### Entries

- **`traits`** (keyed by trait name): `value`, `by` (`probe`, `docs`, `person`, or `guess`), and `evidence`. Unneeded or unrecorded traits are omitted; there is no `unknown` value.
- **`decisions`** (keyed by rule name):
  - `option`: what the system does or will do. The rules' own decision is never stored because it follows from the traits.
  - `deviation`: required when `option` differs from what the rules decide.
  - `why`: required when the rules leave the decision to a person (`ask` or no possible option). Not a deviation.
  - Skipped rules have no decision.

### Checks

- Every trait and rule exists in the rules at the section's level.
- Every `value` and `option` is valid, and every trait has `by` and `evidence`.
- Every applicable rule has a decision once its traits are recorded; skipped rules have none.
- Deviations include `deviation`; human-deferred decisions include `why`.
- Selecting an option ruled out by `possible_when` is an error, not a deviation. Fix the trait first.

## Renderer Design

The renderer draws a rules graph (and optionally a design file) as a self-contained interactive HTML page. Nothing is published.

### Running It

`designer/renderer/render.py RULES.yaml`

- Writes to `<temp dir>/designer/<rules-name>.html` (or `<design-name>.html` with `--design`) and prints its link.
- Flags: `--design DESIGN.yaml`, `--about FILE` (defaults to `<rules-name>.about.yaml`), `-o OUT.html`, `--title TITLE`, `--no-open`.
- `render.py` runs checks and computes layout; `template.html` holds styling and interaction; `fonts/` holds bundled Inter and Space Grotesk `.woff2` files embedded in the HTML.
- Checks run before drawing. Problems are printed to stderr and shown in a banner at the top, and the graph still draws so broken rules can be inspected. The command still exits 0 (a `--strict` flag for CI can be added later).

### Drawing and Layout

- Traits are outlined pills in the first column. Rules are filled boxes placed one column right of the last rule they wait for, with `ask` and `default` tags on matching rows.
- One arrow goes from `A` to `B` when `B` waits for `A`: solid if `A` is in `B`'s `applies_when` (or both), dashed if `A` is only in `when` or `possible_when`. A legend explains both.
- Declared `levels` draw as horizontal bands, broadest on top.
- Arrows skipping a column get dedicated lanes. Nodes are ordered inside each column and band to reduce crossings, pulled vertically toward neighbors, and arrow ports are spread along box edges.

### Interaction

- Hovering a trait, rule, option, or arrow highlights connected elements, dims the rest, and previews details in the side panel. Clicking pins it; clicking empty space unpins.
- Every name in the side panel is a clickable link with shared highlighting. `Tab` moves focus and `Enter` pins.
- Hovering an option row shows its description as a tooltip.
- Zoom and pan: `+`, `-`, `Fit` buttons (or `+`, `-`, `0` keys), scroll/pinch to zoom at pointer, drag to pan (0.3× to 8× fitted scale).

### Design View (`--design`)

- One view per lower-level entry, always including broader-level traits and decisions. A dropdown switches views or shows the rules only.
- Recorded traits show their value and source (`by`). Unrecorded traits are dashed.
- The system's decision is a filled green row; the rules' decision (when different) has a dashed green outline; options ruled out by `possible_when` are struck through.
- Status badges above rules: `decided`, `deviation`, `a person's decision`, `waiting`, `no decision`, or `skipped` (faded).
- The side panel displays trait evidence, the system's decision, the rules' decision, how the rules got there, and any `deviation` or `why`.

### Add Later

- Show structured reason trails once tracked.
- Faster crossing-minimization for very large graphs (current count is pairwise between adjacent columns).

## Team Workflow

### Where Files Live

- Rules live in one file on `main` until size requires splitting.
- Each system's design file (`<system>.design.yaml`) lives alongside the system's code and is updated in the same PRs as the code, so design changes are tracked in source control. Never commit rendered HTML, which is always generated from the YAML.

### Changing Rules and Designs

- Rule PRs are curated by the engineers working on the design and explain the motivating case, affected systems (before/after where helpful), reasoning, and deferred edge cases.
- Start broad, refine edge cases over time, and prune rules that get in the way. The goal is reliable rules to design with, not describing every legacy system.
- CI runs checks and renders the graph on every PR so reviewers see the visual change.

### Working With Systems, Reviews, and Agents

- Use the rules across scoping, design, coding, review, and reading existing systems. Check existing systems when you work on them, not on a schedule.
- Agents apply the rules as input instead of guessing each run, and spend their effort checking traits from docs and probes.
- Probes beat docs when available; back up doc claims with probes where feasible. When neither settles a trait, a person decides (or records a guess with its reason). If quality slips, reword the trait, add verification guidance (such as multi-agent quorum), or re-check independently.
- Agents record deviations rather than silently overriding rules.
- When code and rules disagree, developers decide whether to fix the rule or the code.
- A good deviation explains how it helps users, the team, or the business (correctness, performance/cost, reliability, cleaner recovery, a new case, or removing a class of maintenance problems). Repeated deviations feed back into rule PRs without blocking work.
