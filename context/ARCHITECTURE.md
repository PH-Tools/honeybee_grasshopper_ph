---
DATE: 2026-07-15
STATUS: CANONICAL
---

# honeybee_grasshopper_ph — Architecture

## How a component works — two files plus a registry entry

Each Grasshopper component is:

1. **Worker class** — `honeybee_ph_rhino/gh_compo_io/<name>.py`, class `GHCompo_<Name>`. Pure-ish, testable Python that holds all the logic. Its constructor takes `_IGH` (the Grasshopper interface) plus the component's inputs; it exposes `.run()` returning the outputs. **This is where you edit logic.**

2. **GHPython wrapper** — `honeybee_grasshopper_ph/src/HBPH - <Name>.py`. A thin GPL-licensed shim that runs *inside* the canvas: sets `ghenv.Component.Name`, builds `IGH = gh_io.IGH(...)`, instantiates the worker, calls `.run()`, assigns outputs. The `DEV` flag (`set_component_params(ghenv, dev=...)`) toggles a `reload()` of the worker module for live iteration.

3. **Registry entry** — `honeybee_ph_rhino/_component_info_.py` holds `RELEASE_VERSION`, `CATEGORY` (`HB-PH`), `SUB_CATEGORIES`, and `COMPONENT_PARAMS` (per-component NickName / Message / SubCategory). `set_component_params()` reads this to style the component. **Adding or renaming a component requires an entry here.** Nothing raises without one: it loads with no nickname or version message, on the `01 | Model` tab.

`gh_compo_io/__init__.py` re-exports every `GHCompo_*` class so wrappers can `from honeybee_ph_rhino import gh_compo_io`.

## The `gh_io.IGH` seam

`honeybee_ph_rhino/gh_io.py` defines `IGH` — the single interface object that hides **all** Rhino/Grasshopper API calls. Workers talk to `IGH`, never to Rhino APIs directly, which is what makes them testable (mock the `IGH`). This is a hard rule: route GH/Rhino calls through `IGH`.

## Subpackage map

Domain subpackages under `gh_compo_io/` group related workers:

- `apertures/` — windows / frames / glazing
- `hvac/` — mechanical systems
- `shw/` — hot water & piping
- `shading/` — shading
- `program/` — loads / schedules
- `cert/` — PHI / Phius certification
- `openph/` — OpenPH

`make_spaces/` builds the PH space / volume / floor-segment geometry model from Honeybee rooms.

## `.ghuser` files and the export step

`honeybee_grasshopper_ph/user_objects/*.ghuser` are the compiled binaries users install; `src/*.py` is a human-readable scrape of the code embedded in those components, overwritten on every export, so editing it changes nothing in Grasshopper. **You cannot edit `.ghuser` from here** — they are regenerated *inside Grasshopper* by running the export util, `__HBPH__Util_Update_GHCompos`. The util does not export what is on the canvas: it instantiates every `.ghuser` from the **installed** `UserObjects/honeybee_grasshopper_ph/` folder, copies those files into `user_objects/`, and writes each component's embedded code to `src/*.py`. A changed component must first be saved over its installed `.ghuser` (File → Create User Object, same Name, Category `HB-PH`, and SubCategory as the existing file).

The util is a maintainer's tool with paths to the maintainer's computer, so it is not in this repo or the installer. It sits at the **top level** of the Grasshopper `UserObjects` folder there, and it also exports Honeybee-PH+ and HB-REVIVE to their repos. `tests/test_component_export.py` reads the script inside each `.ghuser` and fails if `src/*.py` does not match it, or if the util is released again. It also fails if a component calls a class that `gh_compo_io` does not export, or is released with `DEV` on. To retire a component, delete it from the installed folder as well, or the next export adds it again.

A component whose input groups are built at runtime (`gh_io.setup_component_inputs`) only needs a rebuilt `.ghuser` when a group's largest index exceeds the saved node count; renamed or retyped inputs need no rebuild. A component that is already placed in a saved file keeps its old number of nodes. If its type has more inputs, the component shows a warning that names the missing ones and says to replace it (#186). In those groups `ComponentInput.name` is the key that looks up the value, and the optional `_nickname` is the label shown on the canvas.

When the type changes, a wire stays on its node while the node becomes another input. The value is then not used, and the component shows a warning until the user connects it again (#169). `gh_io` records the input of each connection at the end of the node's description, so saved files and copies keep it. The record holds the `name`, and files from v2.1.1 and earlier hold only the canvas label. So when you rename an input, add the old name to `_former_names`, and the old label too if it was different. Without them the wire stays, but its value is not used and the warning shows.

Some inputs keep their name while the value means something else: a `fuel` of 2 is oil for a gas/oil boiler and logs for a wood boiler. Give such an input a `_meaning` for each type (#173). The record then holds `fuel (wood boiler)`, and the value asks to be connected again when the meaning changes. The label on the canvas does not change. Saved files hold the meaning, so when you change its text, add the old `<name> (<meaning>)` to `_former_names`. Do not add a meaning where the codes of the types never overlap and the worker refuses the wrong one: there, a new value in the same panel is enough. `tests/test_changing_inputs.py` fails when the help text of an input changes with the type and nobody decided about its meaning.

A component runs once for each item or branch, and `gh_io.get_component_input_values` returns the values of the current run, from `ghenv.DataAccessManager` (#124). Do not read `VolatileData` for this: it holds the items of every run. A null is `None`, the same as a blank input. In a list input it keeps its place, so a worker that matches lists by position has to refuse it (`check_monthly_points`).

Create PH Equipment takes these functions from `ph_gh_component_io`, the other components from `honeybee_ph_rhino` (#55): change both copies. `tests/test_changing_inputs.py` runs each component on the copy its script imports.

The round-trip:

```
edit worker in gh_compo_io/  →  (if the node count must grow) add nodes on the canvas
  →  Create User Object over the installed .ghuser  →  run the export util
  →  commit regenerated src/*.py + user_objects/*.ghuser
```

## Where the boundary is

This repo is UI only. Model logic → `honeybee_ph`; serialization/export → `PHX`; units → `PH_units`. See `PRD.md`.
