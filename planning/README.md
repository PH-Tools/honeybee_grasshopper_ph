# planning/

Working plans for honeybee_grasshopper_ph. See [`.instructions.md`](.instructions.md) for the rules and folder contract.

**Read order:** [`STATUS.md`](STATUS.md) first.

## Layout

- `STATUS.md` — master index of active work.
- `bugs/` — reproduced, root-caused defects awaiting a fix, flat by slug, indexed in `bugs/README.md`.
- `features/` — plans for new capabilities, including `website-consolidation.md` (cross-repo).
- `refactor/` — plans for restructuring existing code.
- `archive/` — completed/superseded work, flat by slug, indexed in `archive/README.md`.

When an item is done, fold its outcome into `context/`, then move it into `archive/<slug>/` and add a row to `archive/README.md`.
