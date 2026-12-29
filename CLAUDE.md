# honeybee_grasshopper_ph

The **Grasshopper UI layer** for Honeybee-PH — the Passive House modeling components users drop onto the Rhino/Grasshopper canvas. This repo contains *only* the components; the data model and logic live upstream (`honeybee_ph`, `PHX`, `PH_units`), pinned in `requirements.txt`.

> **Runtime constraint (critical):** everything in `honeybee_ph_rhino/` must run under **IronPython 2.7** (Rhino's GHPython interpreter). `scripts/` is normal Python 3 — that distinction matters. Apply the **ironpython-27-compatibility** skill; repo specifics in `context/CODING_STANDARDS.md`.

Data flow: GH components (here) build a `honeybee_ph` model → `PHX` serializes it → exports to PHPP (`.xlsx`) or WUFI-Passive (`.xml`).

## Where things live — read before working

| Working on… | Read |
|-------------|------|
| What this repo is/isn't, scope | `context/PRD.md` |
| Component anatomy (worker + wrapper + registry), `gh_io.IGH`, `.ghuser` export | `context/ARCHITECTURE.md` |
| IronPython 2.7 rules, imports, type comments, formatting | `context/CODING_STANDARDS.md` |
| Deps, dev loop (fsdeploy), release orchestrator, versioning | `context/TECH_STACK.md` |
| Ecosystem build/release detail | `WORKFLOW.md` (repo root) |
| Current / in-flight work | `planning/STATUS.md` |

Full context index: `context/README.md`.

## Hard rules

1. **IronPython 2.7 in `honeybee_ph_rhino/`.** No f-strings/`pathlib`/modern stdlib. Never bare `import typing` — nest in `try/except ImportError: pass` and use type *comments*, not annotations. Wrap third-party imports in `try/except` that re-raises a helpful `ImportError`. Route all Rhino/GH API calls through `gh_io.IGH`, never import Rhino APIs into a worker.
2. **Every component needs a registry entry.** Adding/renaming a component requires an entry in `honeybee_ph_rhino/_component_info_.py` (`COMPONENT_PARAMS`). Nothing raises without one: it loads with no nickname or version message, on the `01 | Model` tab.
3. **`src/*.py` is a scrape, never a source.** The GHPython components in Grasshopper are the source of truth; the maintainer's export util overwrites every `src/*.py` from them. Never edit, format, or revert `src/`; commit whatever the scrape produces. `tests/test_component_export.py` fails when a script does not match its `.ghuser`. A change to a component's own script is delivered as paste-ready code for Ed to put into the component, followed by the `.ghuser` export and the scrape. See `context/ARCHITECTURE.md`.
4. **Do not hand-edit versions.** `RELEASE_VERSION`, `requirements.txt` pins, and `hbph_installer.ghx` are auto-updated by the release orchestrator (`.github/workflows/release.yml`). Pushing to `main` does not release.
5. **`docs/public/` holds only redirect pages** to passivehousetools.com (deployed by `.github/workflows/hugo.yml`). User documentation does not go there.
6. **Run the worker smoke tests.** `tests/` exercises real `honeybee_ph_rhino` workers against real upstream `honeybee_ph` / `PHX` packages (stubbing only the Rhino/.NET boundary in `tests/conftest.py`) and enforces IronPython 2.7 + reflection AST guards. Run `.venv/bin/python -m pytest tests/`; CI and the release workflow enforce it. Geometry/canvas changes still require Rhino/Grasshopper verification.

## Related repos (all under `~/Dropbox/bldgtyp-00/00_PH_Tools/`)

`honeybee_ph` (data model) · `PHX` (PHPP/WUFI serialization) · `PH_units` (unit conversion) · `honeybee_ref` (document tracking; not used or installed by this repo). Logic changes often belong upstream, not here.
