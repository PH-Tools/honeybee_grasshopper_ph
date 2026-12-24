# planning/bugs/ — reproduced defects awaiting a fix

One file per defect, flat by slug. **Issue-only is the default**: most defects live entirely in their
GitHub issue (report, root cause, fix, acceptance criteria) and never get a doc here. A doc lands here
only when the reproduced-and-root-caused evidence is too heavy for the issue or cannot be public. A
suspicion belongs in an issue either way. Each doc must carry enough evidence that the next agent can go
straight to the fix without re-deriving the diagnosis.

This README is the index — scan or grep it instead of opening every file.

No open bug docs. Fixed defects are listed in [`../archive/README.md`](../archive/README.md); open ones are
in [GitHub issues](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues).

## Conventions

- **Flat by slug:** `planning/bugs/<slug>.md`. Do not nest by date or by area.
- **Index here:** every defect with a doc gets one row above (item, component, status, issue, doc).
- Required sections: defect, evidence, root cause, proposed correction, verification.
- Record what was **ruled out**, with the evidence that ruled it out. Half the cost of a defect like this is
  the second engineer re-investigating a dead end.
- When fixed: fold the outcome into `context/`, then move the file to `planning/archive/<slug>/` and add a
  row to `planning/archive/README.md`.
