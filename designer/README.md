# Designer

A standalone prototype experiment separate from the rest of the Tenet repo. It turns facts and guesses about a system (`traits`) and team logic (`rules`) into traceable `decisions` (together, a system's `design`).

## What's here

- `designer.md`: the source of truth spec for the designer. Keep it in plain language.
- `glossary.md`: plain-language definitions for the terms used in the designer.
- `designs/`: example files (a web app with `app` and `feature` levels).
  - `rules.yaml`: example traits and rules.
  - `rules.about.yaml`: one-line descriptions for each rule option.
  - `shop-app.design.yaml`: example system walk-through with traits, decisions, a `why`, and a `deviation`.
- `renderer/`: turns a rules file (and optional design file) into an interactive HTML graph.
  - `render.py`: runs checks, computes layout, and writes the page.
  - `template.html`: styling and interaction for the generated page.
  - `fonts/`: bundled Inter and Space Grotesk `.woff2` files embedded in the HTML, with their licenses (SIL Open Font License 1.1).

## Rendering the example

For agents and developers, run from the repo root:

```bash
# Rules only
uv run designer/renderer/render.py designer/designs/rules.yaml

# With the example system's design overlaid
uv run designer/renderer/render.py designer/designs/rules.yaml --design designer/designs/shop-app.design.yaml
```

Add `--no-open` to write the HTML file without opening a browser, or `-o path/to/out.html` to choose where it goes.
