---
DATE: 2026-07-15
STATUS: CANONICAL
---

# honeybee_grasshopper_ph — Tech Stack

## Runtime

- **IronPython 2.7** for everything in `honeybee_ph_rhino/` (Rhino GHPython interpreter).
- **CPython 3** for `scripts/`: the release helpers, and the native replays (see Testing), which run inside Rhino 8.

## Dependencies

This repo has no model logic of its own — it calls into upstream PyPI libraries, **pinned in `requirements.txt`**:

- `honeybee_ph` — the PH data model.
- `PHX` — PHPP/WUFI serialization and export. Required as **`PHX[all]`**, in `requirements.txt` and in the installer's `requirements` panel: from PHX 1.60 the Excel libraries (`xlwings`, `openpyxl`) arrive only through a PHX extra, and "Write to PHPP" needs `xlwings`. The installer drops the `[...]` when it looks for the installed `dist-info` folder, and both release scripts keep it when they rewrite the pin.
- `PH_units` — unit conversion.

Type stubs for the Rhino/GH APIs live in `stubs/` (see `stubs/ADDING_MORE_STUBS.md`).

## Packaging

- Not a pip package — `pyproject.toml` carries tooling config (black/ruff, bump-my-version) but no `[project]` metadata. Distribution is the `.ghuser` user objects installed via `hbph_installer.ghx`.

## Dev loop (fsdeploy)

`.vscode/settings.json` `fsdeploy` config auto-copies `honeybee_ph_rhino/` on save into the local `ladybug_tools` site-packages and the `PHX` venv, so edits are live in Rhino and the other repos immediately.

## Testing

- **Worker smoke & contract tests live in `tests/`.** `tests/conftest.py` stubs only the Rhino/.NET boundary (`System`, `GhPython`, `Grasshopper`, `Rhino`, `ladybug_rhino`) while importing the real `honeybee_ph`, `honeybee`, `PHX`, `ph_units`, and `ph_gh_component_io` packages. `tests/test_static_guards.py` enforces IronPython 2.7 syntax compatibility and bans unsafe `vars()`/`dir()` reflection on upstream objects.
- Run locally with `.venv/bin/python -m pytest tests/`. Enforced by `.github/workflows/ci.yml` (`lint` + `test`) and `.github/workflows/release.yml` (against the fetched PyPI versions before tagging/publishing).
- Formatting: `black` + `isort` (line-length 120; `honeybee_grasshopper_ph/` excluded). Geometry and `.ghuser` canvas behavior still require verification inside Rhino/Grasshopper.
- **Native replays** (`scripts/replay_*.py`) solve the saved components off canvas in Rhino 8 and check the exported HBJSON. Nothing runs them automatically; use them after changing how a component shares or identifies its objects. Start with `replay_every_category.py`; the others each cover one category, or HB Move prefixes.
  - Run from Rhino 8 ScriptEditor (Python 3), or from the Rhino MCP `run_python` with `runpy.run_path(<script>, run_name="__main__")`. Use a disposable Rhino with one empty, unsaved document in metres and no Grasshopper definitions open.
  - This checkout must be named `honeybee_grasshopper_ph`, with `honeybee_ph` beside it; the replays load those checkouts, not the installed packages. `replay_every_category.py` also needs `PHX` beside it, with its `.venv`.
  - They read `examples/Thermal Bridges - Native.gh` and refuse a changed copy: after re-saving it, update `DIGEST` in `replay_thermal_bridges.py`.

## Versioning & release (orchestrated — do not hand-edit)

- **`main` requires CI and allows auto-merge.** The ruleset *main: CI must pass* requires the PR checks, so a PR can arm auto-merge and GitHub merges it once they pass. Repository admins (direct planning pushes) and the deploy key *Release bump (CI)* bypass it. The release job in `.github/workflows/release.yml` pushes with that key (secret `RELEASE_DEPLOY_KEY`), because GitHub Actions' own token cannot bypass a repository ruleset. Only the step *Push the release* has the key, and it runs only `.github/scripts/push_release.sh`, which uses git; checkout keeps no credentials. So no step that installs packages or runs tests can read the key (`tests/test_release_workflow.py`). It is still the same runner: a compromised package could tamper with a later step. Only a separate publishing job would prevent that. The release commit carries `[skip ci]` (written in `.github/workflows/release.yml`). An empty secret, a removed or read-only key, or a missing bypass all fail the release at the push step, before anything is published: fix the key or the ruleset, then run the workflow again.
- **A release stops if `main` moves while it runs.** The job does not rebase, because the merged changes would be published untested. GitHub refuses the push, nothing is published, and the error asks for a new run. Use *Run workflow*: *Re-run jobs* checks out the old commit again.
- `RELEASE_VERSION` (`_component_info_.py`), the `requirements.txt` pins, and `hbph_installer.ghx` are **auto-updated by the release orchestrator** (`.github/workflows/release.yml`, manual `workflow_dispatch`): it fetches the latest PyPI versions of the PH-Tools libs, updates those three, bumps via `bump-my-version`, tags, and cuts a GitHub Release.
- The installer of release `vX.Y.Z` downloads this repo's components from the tag `vX.Y.Z`. `scripts/update_installer_ghx.py` writes the tag into the `HBPH_GH_TAG` line of the installer's script, and the workflow runs `tests/test_installer.py` before it tags. It downloads `honeybee_grasshopper_ph_plus` and `PH_GH_Component_IO` from their latest release tags, which `.github/scripts/find_sibling_releases.py` finds and the same script writes (`HBPH_PLUS_GH_TAG`, `PH_GH_IO_TAG`). So Honeybee-PH+ is released **before** this repo: the workflow stops if its `main` has unreleased components, unless `allow_unreleased_plus` is ticked. The installers of v2.1.0 and earlier download `main`.
- The installer pins `honeybee-ph`, `PHX[all]` and `PH-units` with `==`, to the versions the workflow tested. `ladybug-rhino` and `plotly` stay on `>=`, because other tools share them. `requirements.txt` stays on `>=` with `<3`: CI of this repo and of `honeybee_ph` installs from it. `.github/scripts/find_library_versions.py` stops the release if PyPI is behind a library's latest tag (#105). `hbph_installer_v1.ghx` pins its GitHub downloads by commit and the libraries with `==`. The release workflow does not change it.
- Both installers stop if pip reports a failure, even when the package itself is already installed (#103). They read pip's exit status from `Popen.wait()`: IronPython on macOS never sets `Popen.returncode`.
- Pushing to `main` does **not** release (unlike the PyPI library repos), and does not reach users: they get it from the installer of the next release.
- Full ecosystem build/release detail: `WORKFLOW.md` (repo root).

## Docs

- User documentation is at passivehousetools.com, not here. `docs/public/` holds only the redirect pages from this repo's old site, deployed to GitHub Pages by `.github/workflows/hugo.yml`.
