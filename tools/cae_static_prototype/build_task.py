#!/usr/bin/env python3
"""Build a validated linear-static CAE task from a SolidCraft face snapshot."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any


class TaskError(ValueError):
    """A model or case cannot be converted into a safe CAE task."""


def _finite_number(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TaskError(f"{field} must be a finite number")
    number = float(value)
    if not math.isfinite(number):
        raise TaskError(f"{field} must be a finite number")
    return number


def _positive(value: Any, field: str) -> float:
    number = _finite_number(value, field)
    if number <= 0:
        raise TaskError(f"{field} must be greater than zero")
    return number


def _unit_vector(value: Any, field: str) -> list[float]:
    if not isinstance(value, list) or len(value) != 3:
        raise TaskError(f"{field} must contain three numbers")
    vector = [_finite_number(component, f"{field}[{index}]") for index, component in enumerate(value)]
    length = math.sqrt(sum(component * component for component in vector))
    if length <= 0:
        raise TaskError(f"{field} must not be the zero vector")
    return vector


def _load_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise TaskError(f"cannot read {path}: {error}") from error
    if not isinstance(value, dict):
        raise TaskError(f"{path} must contain a JSON object")
    return value


def _face_index(body: dict[str, Any], face_name: str, role: str) -> int:
    faces = body.get("faces")
    if not isinstance(faces, list):
        raise TaskError(f"body {body.get('name', '<unnamed>')} has no faces list")
    matches = [face for face in faces if isinstance(face, dict) and face.get("name") == face_name]
    if not matches:
        raise TaskError(f"{role} face {face_name!r} does not exist on body {body.get('name', '<unnamed>')!r}")
    if len(matches) != 1:
        raise TaskError(f"{role} face {face_name!r} is ambiguous on body {body.get('name', '<unnamed>')!r}")
    index = matches[0].get("index")
    if isinstance(index, bool) or not isinstance(index, int) or index < 0:
        raise TaskError(f"face {face_name!r} has an invalid model.faces index")
    return index


def _body(model: dict[str, Any], name: str) -> dict[str, Any]:
    bodies = model.get("bodies")
    if not isinstance(bodies, list):
        raise TaskError("model must contain a bodies list")
    matches = [body for body in bodies if isinstance(body, dict) and body.get("name") == name]
    if not matches:
        raise TaskError(f"model has no body {name!r}")
    if len(matches) != 1:
        raise TaskError(f"model body {name!r} is ambiguous")
    return matches[0]


def build_task(model: dict[str, Any], case: dict[str, Any]) -> dict[str, Any]:
    analysis = case.get("analysis")
    if not isinstance(analysis, dict) or analysis.get("type") != "linear_static":
        raise TaskError("analysis.type must be linear_static")

    material = case.get("material")
    if not isinstance(material, dict):
        raise TaskError("case must contain one material object")
    material_name = material.get("name")
    if not isinstance(material_name, str) or not material_name.strip():
        raise TaskError("material.name must be a non-empty string")
    material_out = {
        "name": material_name,
        "youngs_modulus_mpa": _positive(material.get("youngs_modulus_mpa"), "material.youngs_modulus_mpa"),
        "poisson_ratio": _finite_number(material.get("poisson_ratio"), "material.poisson_ratio"),
    }
    if not 0 <= material_out["poisson_ratio"] < 0.5:
        raise TaskError("material.poisson_ratio must be at least zero and less than 0.5")
    if "density_kg_m3" in material:
        material_out["density_kg_m3"] = _positive(material["density_kg_m3"], "material.density_kg_m3")

    body_name = case.get("body")
    if not isinstance(body_name, str) or not body_name.strip():
        raise TaskError("case.body must be a non-empty default body name")
    fixed_body_name = case.get("fixed_body", body_name)
    load_body_name = case.get("load_body", body_name)
    if not isinstance(fixed_body_name, str) or not fixed_body_name.strip():
        raise TaskError("case.fixed_body must be a non-empty body name")
    if not isinstance(load_body_name, str) or not load_body_name.strip():
        raise TaskError("case.load_body must be a non-empty body name")
    fixed_body = _body(model, fixed_body_name)
    load_body = _body(model, load_body_name)

    fixed_face = case.get("fixed_face")
    load_face = case.get("load_face")
    if not isinstance(fixed_face, str) or not fixed_face.strip():
        raise TaskError("case.fixed_face must be a non-empty persistent face name")
    if not isinstance(load_face, str) or not load_face.strip():
        raise TaskError("case.load_face must be a non-empty persistent face name")
    if fixed_face == load_face:
        raise TaskError("fixed_face and load_face must identify different faces")

    fixed_index = _face_index(fixed_body, fixed_face, "fixed")
    load_index = _face_index(load_body, load_face, "load")

    force = case.get("force")
    if not isinstance(force, dict):
        raise TaskError("case must contain one force object")
    vector = _unit_vector(force.get("vector_n"), "force.vector_n")
    magnitude = _positive(force.get("magnitude_n"), "force.magnitude_n")
    direction_length = math.sqrt(sum(component * component for component in vector))
    unit_direction = [component / direction_length for component in vector]

    mesh = case.get("mesh", {})
    if not isinstance(mesh, dict):
        raise TaskError("mesh must be an object")
    mesh_out = {
        "element_size_mm": _positive(mesh.get("element_size_mm"), "mesh.element_size_mm"),
        "order": mesh.get("order", "second"),
    }
    if mesh_out["order"] not in {"first", "second"}:
        raise TaskError("mesh.order must be first or second")

    source = model.get("source", {})
    if not isinstance(source, dict):
        raise TaskError("model.source must be an object when provided")
    task_name = analysis.get("name", "linear-static")
    if not isinstance(task_name, str) or not task_name.strip():
        raise TaskError("analysis.name must be a non-empty string")

    return {
        "schema": "innotitan.cae.linear_static.task/v1",
        "status": "prepared",
        "analysis": {"name": task_name, "type": "linear_static", "units": "mm-N-MPa"},
        "source": {"design": source.get("design", "<unnamed>"), "revision": source.get("revision")},
        "geometry": {
            "body": body_name,
            "bodies": sorted({fixed_body_name, load_body_name}),
            "face_reference_source": source.get("face_name_source", "persistent_model_faces_name"),
            "named_faces": {
                "fixed": {"body": fixed_body_name, "name": fixed_face, "model_faces_index": fixed_index},
                "load": {"body": load_body_name, "name": load_face, "model_faces_index": load_index},
            },
        },
        "materials": [material_out],
        "boundary_conditions": [{"type": "fixed", "body": body_name, "face": fixed_face}],
        "loads": [{
            "type": "force",
            "body": load_body_name,
            "face": load_face,
            "magnitude_n": magnitude,
            "direction": unit_direction,
            "vector_n": [component * magnitude for component in unit_direction],
        }],
        "mesh": mesh_out,
        "solver": {"type": "linear_static", "large_deformation": False},
        "result": {"state": "awaiting_solver"},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True, type=Path)
    parser.add_argument("--case", required=True, type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        task = build_task(_load_json(args.model), _load_json(args.case))
    except TaskError as error:
        parser.error(str(error))
    rendered = json.dumps(task, indent=2, ensure_ascii=False) + "\n"
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    else:
        print(rendered, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
