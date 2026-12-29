# Honeybee-PH: Build & Release Workflow

This document describes how to build, version, and release updates across
the Honeybee-PH plugin ecosystem.

---

## Repository Map

| Repo | Purpose | Published to | Auto-version? |
|------|---------|-------------|---------------|
| [PH_units](https://github.com/PH-Tools/PH_units) | Unit conversion library | PyPI (`PH-units`) | Yes |
| [honeybee_ph](https://github.com/PH-Tools/honeybee_ph) | Core Passive House plugin for Honeybee | PyPI (`honeybee-ph`) | Yes |
| [PHX](https://github.com/PH-Tools/PHX) | PHPP/WUFI export engine | PyPI (`PHX`) | Yes |
| [honeybee_ref](https://github.com/PH-Tools/honeybee_ref) | Reference/document tracking extension | PyPI (`honeybee-ref`) | Yes |
| [PH_GH_Component_IO](https://github.com/PH-Tools/PH_GH_Component_IO) | GH component I/O utility | GitHub (auto-tag) | Yes |
| [honeybee_grasshopper_ph](https://github.com/PH-Tools/honeybee_grasshopper_ph) | Grasshopper components + installer | GitHub Releases | Orchestrator |
| [honeybee_grasshopper_ph_plus](https://github.com/PH-Tools/honeybee_grasshopper_ph_plus) | Additional GH components | GitHub Releases | Orchestrator |

### Dependency Chain

```
PH_units  (standalone)
    |
honeybee_ph  (depends on PH_units)
    |
PHX  (depends on honeybee_ph, PH_units)

honeybee_ref  (standalone, depends only on honeybee-energy)

PH_GH_Component_IO  (standalone GH utility library)

honeybee_grasshopper_ph      (depends on all of the above at runtime, except honeybee_ref)
honeybee_grasshopper_ph_plus (depends on all of the above at runtime, except honeybee_ref)
```

---

## How Versioning Works

All repos use [bump-my-version](https://github.com/callowayproject/bump-my-version)
with a consistent pattern:

### PyPI Libraries (PH_units, honeybee_ph, PHX, honeybee_ref)

**On every push to `main`:**
1. Tests run automatically
2. Version is bumped (patch by default) and a new git tag is created
3. Package is built and published to PyPI via OIDC trusted publishing

**To control the bump level:**
- Direct push to `main` → always bumps **patch** (e.g., 1.5.28 → 1.5.29)
- Merge a PR with label `bump:minor` → bumps **minor** (e.g., 1.5.28 → 1.6.0)
- Merge a PR with label `bump:major` → bumps **major** (e.g., 1.5.28 → 2.0.0)
- Merge a PR with no label → bumps **patch**

The bump commit message includes `[skip ci]` so it doesn't trigger another CI run.

### Grasshopper Repos

These are versioned by the **release orchestrator** (see below), not on every push.
The `RELEASE_VERSION` string in `_component_info_.py` is updated automatically.

---

## Daily Development Workflow

**Published** below means on PyPI or tagged. Users of `hbph_installer.ghx` get the change only with the next
[release of this repo](#releasing-a-user-facing-update).

### Making a quick bug fix to a PyPI library

1. Fix the bug in (e.g.) `PHX`
2. Push directly to `main`
3. CI runs tests, bumps patch, deploys to PyPI → **published**

### Making a change to PH_GH_Component_IO

1. Edit code, push to `main`
2. CI runs tests, bumps patch, creates a git tag → **published** (no PyPI publish — distributed via GitHub download)

### Adding a new feature (with PR)

1. Create a feature branch: `git checkout -b feat/my-feature`
2. Make your changes, push, open a PR
3. Add the `bump:minor` label to the PR
4. Merge → CI bumps minor version, deploys to PyPI → **published**

### Working on Grasshopper components

1. Edit worker classes in `honeybee_ph_rhino/gh_compo_io/`
2. If needed, edit GHPython components in Grasshopper, then save each one over its installed
   `.ghuser` (File → Create User Object). The export reads the installed files, not the canvas.
   See "`.ghuser` files and the export step" in `context/ARCHITECTURE.md`
3. Run the maintainer's `__HBPH__Util_Update_GHCompos` component in Grasshopper to export
   `.ghuser` and `.py` files to the repo
4. Push to `main`
5. Tests run, but **no version bump or release happens** (that's the orchestrator's job)

---

## Releasing a User-Facing Update

When you're ready to publish a new version that users can install:

### Step 1: Ensure all library changes are published

Check that any library changes (PHX, honeybee_ph, etc.) have been pushed
and their CI has completed successfully. The orchestrator stops if PyPI does not show the latest
tagged version of a library. If the library's CI has just completed, wait a few minutes and run it again.
If its upload to PyPI failed, publish the library first. For `PH_units` that takes a new
push: running the same CI again skips the upload.

`PH_GH_Component_IO` tags itself the same way. Check that the CI run of its last change has completed.

### Step 2: Release PH-Plus, if it changed

The installer downloads the latest Honeybee-PH+ **release**, so release Honeybee-PH+ before this repo:

1. Go to **[honeybee_grasshopper_ph_plus → Actions → "Release Honeybee-PH+"](https://github.com/PH-Tools/honeybee_grasshopper_ph_plus/actions/workflows/release.yml)**
2. Click **"Run workflow"**, select bump level, run it, and wait until it has completed

On its own this does not reach users who install with `hbph_installer.ghx`. They get it with Step 3, so a
fix to Honeybee-PH+ alone needs a patch release here too.

### Step 3: Run the Release Orchestrator

1. Go to **[honeybee_grasshopper_ph → Actions → "Release Honeybee-PH"](https://github.com/PH-Tools/honeybee_grasshopper_ph/actions/workflows/release.yml)**
2. Click **"Run workflow"**
3. Select the bump level (patch / minor / major)
4. Click **"Run workflow"**

The orchestrator will automatically:
- Find the latest release tags of `honeybee_grasshopper_ph_plus` and `PH_GH_Component_IO`. It stops if
  Honeybee-PH+ has components on `main` that are not in a release. Release Honeybee-PH+ (Step 2) and run it
  again, or tick **"Release even if Honeybee-PH+ has components on main..."** to install its last release
- Fetch the latest versions of `honeybee-ph`, `PHX` and `PH-units` from PyPI
- Update `requirements.txt` with those versions. It stops if a package has no line there
- Bump `RELEASE_VERSION` in `_component_info_.py`
- Update the `hbph_installer.ghx` with exact pins (`==`) of the library versions it tested, the tag of this release and the two tags above
- Commit everything, create a git tag, and publish a GitHub Release. It stops if something was merged or
  pushed to `main` while it ran, because that was not tested. Click **"Run workflow"** again (not "Re-run jobs",
  which uses the old commit)

### That's it!

Users who download the new `hbph_installer.ghx` and run it get this release. An installer they saved
earlier installs the components of its own release, not the new ones (the installers of v2.1.0 and
earlier still download `main`). Changes merged to `honeybee_grasshopper_ph`, `honeybee_grasshopper_ph_plus`
or `PH_GH_Component_IO` reach users only with a release of this repo.

The same is true of the libraries. The installer pins `honeybee-ph`, `PHX` and `PH-units` with `==`, so a
fix published to PyPI needs a patch release here to reach installer users. In return, users get the versions
that the release was tested with, and an older installer puts its own versions back (not the installers of
v2.1.0 and earlier: they use `>=` and keep a newer library). `ladybug-rhino` and `plotly`
stay on `>=`: other Grasshopper tools use them too, and the installer must not downgrade them.

---

## One-Time Setup (per repo)

These steps need to be done once when migrating to the new system:

### For PyPI libraries

1. **Configure OIDC Trusted Publishing on PyPI:**
   - Go to pypi.org → your package → Settings → Publishing
   - Add a new "GitHub Actions" trusted publisher
   - Set: Owner = `PH-Tools`, Repository = `<repo-name>`, Workflow = `ci.yml`, Environment = `pypi`

2. **Create a GitHub Environment:**
   - Go to repo Settings → Environments → New environment → name it `pypi`

3. **Create GitHub Labels:**
   - Create labels `bump:minor` and `bump:major` in the repo

4. **Delete old files** (after verifying new CI works):
   - `setup.py`
   - `setup.cfg`
   - `deploy.sh`
   - `.releaserc.json`
   - `MANIFEST.in`
   - `.github/workflows/ci.yaml` (replaced by `ci.yml`)

### For Grasshopper repos

1. **Delete old workflow** (honeybee_grasshopper_ph only):
   - `.github/workflows/hugo.yml` can stay (docs deployment)
   - Delete `.github/workflows/ci.yaml` if it existed

---

## File Reference

### PyPI library repos — key files

```
pyproject.toml           # Single source of truth: build config, metadata,
                         # version, tool config, bump-my-version config
.github/workflows/ci.yml # Test → bump → build → publish to PyPI
```

### honeybee_grasshopper_ph — key files

```
pyproject.toml                           # bump-my-version config + code quality tools
honeybee_ph_rhino/_component_info_.py    # RELEASE_VERSION (auto-bumped by orchestrator)
requirements.txt                         # Version pins (auto-updated by orchestrator)
hbph_installer.ghx                       # Installer (auto-updated by orchestrator)
scripts/update_requirements.py           # Helper: updates requirements.txt
scripts/update_installer_ghx.py          # Helper: updates .ghx version pins and release tags
.github/scripts/find_sibling_releases.py # Helper: finds the Honeybee-PH+ and PH_GH_Component_IO tags
.github/scripts/find_library_versions.py # Helper: finds the library versions on PyPI
.github/scripts/push_release.sh         # Helper: pushes the release commit and tag with the deploy key
.github/workflows/ci.yml                # Lint and test pushes and PRs
.github/workflows/release.yml           # Release orchestrator (manual trigger)
```

### honeybee_grasshopper_ph_plus — key files

```
pyproject.toml                                # bump-my-version config
honeybee_ph_plus_rhino/_component_info_.py    # RELEASE_VERSION
.github/workflows/ci.yml                     # Lint and test pushes and PRs
.github/workflows/release.yml                # Release (manual or dispatched)
```

---

## Troubleshooting

**CI fails on "Publish to PyPI":**
Check that OIDC trusted publishing is configured on PyPI and that the
`pypi` GitHub environment exists in the repo settings.

**Version not bumping correctly:**
Run `bump-my-version show current_version` locally to verify the config.
Check that `[tool.bumpversion]` in `pyproject.toml` matches the actual
version string in the source file.

**Installer not updating:**
Run `python3 scripts/update_installer_ghx.py --honeybee-ph=X.Y.Z` locally
to test. The script looks for a Panel with NickName "requirements" in the
GHX XML.

**Infinite CI loop:**
The bump commit includes `[skip ci]` in the message. If CI is still
triggering, check that the commit message format in `pyproject.toml`
includes `[skip ci]`.
