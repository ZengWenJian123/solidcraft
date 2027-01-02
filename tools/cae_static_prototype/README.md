# Linear static CAE prototype

This prototype turns a read-only SolidCraft geometry snapshot into a validated
linear-static analysis task. It is deliberately outside the application command
registry so it does not add a new editing mode or solver integration.

The input geometry follows the fields returned by `model.faces` and contains
the persistent face names that the CAD model exposes. The case file assigns
engineering roles to those names, such as `fixed` and `load`. Use `fixed_body`
and `load_body` when the roles belong to different assembly parts.

Run it with:

```text
python3 tools/cae_static_prototype/build_task.py \
  --model tools/cae_static_prototype/example_model.json \
  --case tools/cae_static_prototype/example_case.json \
  --output /tmp/bracket-static-task.json
```

The generated task has `status: "prepared"`. It does not claim that a solver
has run. A CAE adapter can consume the task and add a separate result record.

The builder is read-only with respect to the model and case files. It validates
that every named face exists on the selected body, rejects duplicate or
ambiguous role assignments, and refuses non-finite or physically invalid
material, load, and mesh values.

When an imported STEP file has no persistent face labels, a local test may use
provisional component-and-index references. The generated task keeps that
provenance in `geometry.face_reference_source` so a solver adapter can require
confirmation before production use.
