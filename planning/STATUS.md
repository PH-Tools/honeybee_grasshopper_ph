# Planning Status

Master index of tracked planning work in honeybee_grasshopper_ph.

_Last updated: 2026-12-29_

## Active / current work

| Item | Kind | Status | Issue | Pointer |
|------|------|--------|-------|---------|
| Phius MF custom MEL/Lighting export `reference_quantity = 2` | Bug fix (cross-repo; **fix landed here**, packet owned by `honeybee_ph`) | **Released** (v1.32.0, PR #69) — the six MF MEL/lighting builders now construct from `ph_default_equip[...]["PHIUS"]` so `reference_quantity = 5`. Remaining: canvas re-export confirming `<ReferenceQuantity>5</ReferenceQuantity>` in the WUFI XML and `"refQ": 5` in the METr JSON. See the packet §10 for the open WUFI import question | [#76](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/76) | [`honeybee_ph/planning/archive/phius-mf-custom-load-reference-quantity/`](https://github.com/PH-Tools/honeybee_ph/blob/main/planning/archive/phius-mf-custom-load-reference-quantity/README.md) |
| Set Occupancy list padding | Bug fix | **Requested** — reproduced; not implemented | [#73](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/73) | issue-only (full evidence in #73) |
| Decouple "Dwelling" from `Room.zone` | Refactor (cross-repo) | **Released and installed**, component retired — remaining: PHX `NumberUnits` smoke test (SFH + MF), the REVIVE re-run of the affected model, and the `context/` note on `Room.zone` | [#74](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/74) | [`refactor/dwelling-zone-decoupling.md`](refactor/dwelling-zone-decoupling.md) |
| PH-Tools website consolidation | Plan (cross-repo) | **In progress** — the new site is live and this repo's old pages redirect to it (2026-04-23). Remaining: docs-hub consolidation, plus the open follow-ups in the plan | [#75](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/75) | [`features/website-consolidation.md`](features/website-consolidation.md) |

## Completed / archived work

| Item | Kind | Status | Pointer |
|------|------|--------|---------|
| The Get Phius Multi-Family components report a room without PH-Spaces | Bug fix | **Merged to main** (2026-12-29, PR [#197](https://github.com/PH-Tools/honeybee_grasshopper_ph/pull/197)), not released yet. Residential: an error names every dwelling without PH-Spaces, and the outputs are empty. Non-Residential: a warning names the rooms, and the outputs do not change. Not run in Grasshopper | issue-only ([#194](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/194)) |
| Get Phius Multi-Family Non-Residential takes a room without Lighting or Electric Equipment | Bug fix (cross-repo; `honeybee_ph` [#283](https://github.com/PH-Tools/honeybee_ph/pull/283)) | **Merged to main** (2026-12-29, PR [#198](https://github.com/PH-Tools/honeybee_grasshopper_ph/pull/198)), not released yet; the `honeybee_ph` part is in 2.0.15. A missing load counts as 0, and one warning names the rooms and the loads. Not run in Grasshopper. Open: [honeybee_ph#284](https://github.com/PH-Tools/honeybee_ph/issues/284) | issue-only ([honeybee_ph#282](https://github.com/PH-Tools/honeybee_ph/issues/282)) |
| The Phius Multi-Family components take a room without People (a corridor) | Bug fix | **Merged to main** (2026-12-29, PRs [#193](https://github.com/PH-Tools/honeybee_grasshopper_ph/pull/193), [#195](https://github.com/PH-Tools/honeybee_grasshopper_ph/pull/195)), not released yet. Such a room counts as non-residential, because Set Dwelling adds People to every room it is used on. The two residential components name these rooms: Get leaves them out, Set stops. Not run in Grasshopper. Open: [#196](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/196) | issue-only ([#190](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/190), [#192](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/192)) |
| Remove 'Get Phius Multi-Family Load Data', whose class was deleted in v1.10.00 | Bug fix | **Merged to main** (2026-12-29, PR [#189](https://github.com/PH-Tools/honeybee_grasshopper_ph/pull/189)), not released yet — two tests now check that every component calls a class that exists, and that none is released with `DEV` on. Replaced by the 'Get Phius Multi-Family Residential Room Loads' and 'Non-Residential Room Loads' components | issue-only ([#146](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/146)) |
| A component with too few nodes for its type names the inputs it cannot show | Bug (with `PH_GH_Component_IO` v0.0.12) | **Complete** — released v2.3.0 (2026-12-29). Checked in Rhino 8 on both copies of `gh_io`, with the 14-node Create PH Equipment from before #176. | issue-only ([#186](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/186)) |
| Create PH Equipment shows the `field_utilization_factor` input of the clothes dryer | Bug | **Complete** — released v2.3.0 (2026-12-29). Checked in Rhino 8: the value in the HBJSON, and from that file in the METr JSON and the WUFI XML. A component already placed in a saved file keeps its 14 nodes, and shows a warning since [#186](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/186) | issue-only ([#176](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/176)) |
| Create PV System: the hover text of `_array_size` says capacity in kW, and the input takes a size with units of power (`10 kW`) | Bug | **Complete** — released v2.3.0 (2026-12-29). Checked in Rhino 8 | issue-only ([#181](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/181), [#183](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/183)) |
| Create PV System sets the array location and the utilization method (`location_`, `onsite_utilization_`, `offsite_utilization_`) | Feature | **Complete** — released v2.3.0 (2026-12-29). Checked in Rhino 8: every option in the HBJSON, the METr JSON and the WUFI XML. No such export was opened in METr or WUFI-Passive | issue-only ([#163](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/163)) |
| An input that keeps its name asks to be connected again when its meaning changes with the type | Bug fix (with `PH_GH_Component_IO` v0.0.11) | **Complete** — released v2.2.1 (2026-12-29). Checked in Rhino 8 on Create SHW Heater, PHI Certification and Create PH Equipment, also with files saved by the older code. Open: the default norm of a cooktop ([honeybee_ph#281](https://github.com/PH-Tools/honeybee_ph/issues/281)) | issue-only ([#173](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/173)) |
| A value connected for one type is not used as another input when the type changes | Bug fix (with `PH_GH_Component_IO`) | **Complete** — released v2.2.0 (2026-12-29). Checked in Rhino 8 on all 7 components with changing inputs, also after save and load. Copy and paste was checked on Create SHW Heater. Inputs that keep their name while their meaning changes followed in [#173](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/173) | issue-only ([#169](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/169)) |
| SHW Pipe Diameter list gives real diameters, and every SHW pipe component checks its diameter | Bug fix | **Complete** — released v2.2.0 (2026-12-29). Canvas-verified: all 8 sizes in the HBJSON, the METr JSON and the WUFI XML. A size halfway between two listed ones (7/8 in) exports as the smaller one from PHX 2.1.71 ([PHX#490](https://github.com/PH-Tools/PHX/issues/490)), and the warning names only that size ([#174](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/174)) | issue-only ([#166](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/166)) |
| Create SHW Piping Method component, and `piping_method_` on Create SHW System | Feature (cross-repo; `honeybee_ph` [#135](https://github.com/PH-Tools/honeybee_ph/issues/135), PHX [#194](https://github.com/PH-Tools/PHX/issues/194)) | **Complete** — released v2.2.0 (2026-12-29). Canvas-verified: each method in the HBJSON, and Standard and Low flow in the METr JSON and the WUFI XML | issue-only ([#106](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/106)) |
| Shared collections: one object per system or Thermal Bridge, shared by the HB Rooms it serves | Refactor (cross-repo; packet owned by `honeybee_ph`) | **Complete** — released v2.0.0 (2026-12-22, PR [#144](https://github.com/PH-Tools/honeybee_grasshopper_ph/pull/144)); native replays kept in `scripts/`, see `context/TECH_STACK.md` | [`honeybee_ph/planning/archive/unified-model-registry-v2/`](https://github.com/PH-Tools/honeybee_ph/tree/main/planning/archive/unified-model-registry-v2) |
| Create Exhaust Ventilator: `_quantity` input | Feature (follow-up to [PHX#177](https://github.com/PH-Tools/PHX/issues/177)) | **Complete** — released v1.45.0 (2026-12-07, PR [#107](https://github.com/PH-Tools/honeybee_grasshopper_ph/pull/107)). A canvas export with quantity 3 was not run | issue-only |
| Installer requires `PHX[all]` | Refactor (cross-repo; packet owned by PHX) | **Complete** — released v1.44.1 (2026-12-04, PR [#102](https://github.com/PH-Tools/honeybee_grasshopper_ph/pull/102)); fresh installs confirmed on macOS and Windows. [#104](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/104) was fixed in v2.0.0; [#103](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/103) and [#105](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/105) are open | [PHX#157](https://github.com/PH-Tools/PHX/issues/157); PHX `planning/archive/optional-dependency-extras.md` §4.1 |
| Create PH Equipment: dryer type 7 + METr names in hover text | UX (cross-repo; packet owned by PHX) | **Complete** — released v1.43.1 (2026-10-24, PR [#101](https://github.com/PH-Tools/honeybee_grasshopper_ph/pull/101)) | [PHX#160](https://github.com/PH-Tools/PHX/issues/160); `PHX/planning/archive/dryer-type-metr.md` |
| Create PH Equipment: input labels and hover text | UX (no behavior change) | **Complete** — released v1.43.0 (2026-10-24, PR [#100](https://github.com/PH-Tools/honeybee_grasshopper_ph/pull/100)); canvas-verified, before/after HBJSON identical | [`archive/elec-equip-input-labels.md`](archive/elec-equip-input-labels.md) |
| Create Elec Equip: document the `quantity` input | Docs | **Complete** — released v1.42.0 (2026-09-15, PR [#99](https://github.com/PH-Tools/honeybee_grasshopper_ph/pull/99)) | issue-only ([#98](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/98)) |
| Remove deprecated 'Add PH Equipment' + 'Phius MF Res Calculator' | Refactor | **Complete** — released v1.40.0 (2026-09-12, PR [#87](https://github.com/PH-Tools/honeybee_grasshopper_ph/pull/87)) | issue-only ([#84](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/84)) |
| PH Additional Zone: PHPP v10 reduction-factor inputs | Feature (upstream `honeybee_ph` #122) | **Complete** — released v1.39.0 (2026-09-12, PR #85); five optional factor inputs, `.ghuser` rebuilt. The four load/cooling factors take effect in PHPP/WUFI only once `PHX` #65 lands (tracked there) | issue-only ([#78](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/78)) |
| Bldg Segment `mechanical_cooling_` input | Feature (cross-repo, part 3 of `honeybee_ph` #110; contributor PR) | **Complete** — released v1.40.0 (2026-09-12, PR #77); blank/None normalizes to False; `.ghuser` regenerated | issue-only ([PR #77](https://github.com/PH-Tools/honeybee_grasshopper_ph/pull/77); upstream [`honeybee_ph` #110](https://github.com/PH-Tools/honeybee_ph/issues/110)) |
| Create PH Equipment ignores a boolean `False` input (#96) | Bug fix | **Complete** (2026-09-15) — merged PR #97; `_normalize_input_value` applies boolean attributes by value. Canvas-verified: `False` injected, text `"false"`, and the Boolean Toggle all write `in_conditioned_space: false` to the HBJSON. Found during the #94 canvas check | issue-only ([#96](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/96)) |
| Create Elec Equip writes the string "None" into numeric equipment fields (#94) | Bug fix | **Complete** (2026-09-15) — released v1.41.0 (PR #95); canvas-verified: the text `"None"` is skipped, numeric text coerces. Source of the production string unresolved (the float hint blocks it on the canvas). Follow-up #96 | [`archive/create-elec-equip-none-string.md`](archive/create-elec-equip-none-string.md) |
| Foundation: PHPP 10 Ground inputs (#79) | Feature (upstream `honeybee_ph` #123 / `PHX` #121, #122) | **Complete** (2026-09-12) — released v1.38.0 (PR #80); `.ghuser` rebuilt to 14 input nodes; default corrections in the Release notes. Same release first pins `PH-units` in the installer (PR #81) | [`archive/foundation-ground-inputs/`](archive/foundation-ground-inputs/README.md) |
| Already-exported models carry inflated window-type tables | Field remediation + PHX hardening | **Complete** (2026-08-27) — only one project affected (23 artifacts, Aug 11-12); no re-export needed (clean exports post-dated the buggy ones). Detector script + quarantine marker + doc corrections merged (PR #72); PHX Components stale-row guard merged (PHX PR #100, closes PHX #99). Submission handling stays with Ed | [`archive/exported-models-inflated-window-types/`](archive/exported-models-inflated-window-types/exported-models-inflated-window-types.md) |
| Aperture-level Psi-Install (Install Types) | Refactor (cross-repo) | **Complete** (2026-08-28) — released v1.33.0; PHN per-edge client and the keyed-collection input followed (#71). Construction-count check verified at production-project scale | [`archive/aperture-psi-install.md`](archive/aperture-psi-install.md) |
| Per-aperture window construction duplication (#59) | Bug fix | **Resolved** (2026-08-28) — mechanism deleted rather than patched; 948 apertures / 79 types now yield 79 constructions. Field impact tracked separately (see Active) | [`archive/aperture-construction-duplication.md`](archive/aperture-construction-duplication.md) |
| Consume PHN per-edge Psi-Install data | Feature (in `honeybee_grasshopper_ph_plus`) | **Complete** (2026-08-28) — HBPH+ PR #10; consuming it added the keyed-collection input here (PR #71). Confirmed via METr | [`HBPH+ archive/phn-psi-install-per-edge/`](https://github.com/PH-Tools/honeybee_grasshopper_ph_plus/tree/main/planning/archive/phn-psi-install-per-edge) |
| Re-point default-space creation at upstream honeybee-ph factory | Refactor (cross-repo) | **Complete** — released v1.28.1 with generated `honeybee-ph>=1.33.36` pin; meter, foot, multi-floor, host, and round-trip canvas checks pass | [`archive/space-from-room-factory/`](archive/space-from-room-factory/README.md) |

## Cross-repo work

`aperture-psi-install` spans four repos. This repo holds the user-facing components and the
root cause of bug #59 (`duplicate_aperture_construction()`), which the refactor deletes.
Complete in every repo listed as archived below.

| Repo | Doc | Role |
|------|-----|------|
| `honeybee_ph` | `planning/archive/aperture-psi-install/` | Primary — **complete, archived** (v1.33.33) |
| `PHX` | `planning/archive/aperture-psi-install/` | **Complete, archived** (v1.56.73) — PHPP per-row write; WUFI/METr variant synthesis |
| `honeybee_grasshopper_ph` | [`archive/aperture-psi-install.md`](archive/aperture-psi-install.md) | **Complete, archived** (v1.33.0) — components; deleted the bug-#59 mechanism |
| `ph-navigator-v2` | `planning/features_v1.1/aperture-psi-install/upstream-alignment.md` | Phase-07 GH-client mapping |
| `honeybee_grasshopper_ph_plus` | `planning/archive/phn-psi-install-per-edge/` | **Complete, archived** (2026-08-28) — the PHN per-edge client |

`dwelling-zone-decoupling` spans three repos. **This repo holds the root cause** — the only
two references to `Room.zone` in the whole toolkit, both now removed. The shared helper shipped in
`honeybee_ph` 1.33.30 and `PHX` 1.56.63.

| Repo | Doc | Role |
|------|-----|------|
| `honeybee_ph` | `planning/refactor/dwelling-zone-decoupling.md` | Primary — shared helper + tests |
| `honeybee_grasshopper_ph` | [`refactor/dwelling-zone-decoupling.md`](refactor/dwelling-zone-decoupling.md) | Root cause — the two `Room.zone` references |
| `PHX` | `planning/refactor/dwelling-zone-decoupling.md` | Downstream consumer — clearance + dedup |

`space-from-room-factory` spans two repos. The `honeybee_ph` **primary** builds the SDK-level
default-space factory (pure ladybug-geometry) and ships first; this repo then rewrites
`space_create_from_hb_rooms.py` as a thin wrapper. The shared `make_spaces/` helpers remain
for their other detailed-space consumers. The common single-floor canvas behavior stays
stable; Room hosting and one-volume-per-floor behavior are intentional upstream corrections.

| Repo | Doc | Role |
|------|-----|------|
| `honeybee_ph` | `planning/archive/space-from-room-factory/` | Primary — **complete, archived; released v1.33.36** |
| `honeybee_grasshopper_ph` | [`archive/space-from-room-factory/`](archive/space-from-room-factory/README.md) | **Complete, archived; released v1.28.1** with generated `honeybee-ph>=1.33.36` pin |

## Update rule

When an item reaches `Complete`, fold its outcome into the relevant `context/` doc, then move it to `archive/<slug>/` and add a row to `archive/README.md`.
