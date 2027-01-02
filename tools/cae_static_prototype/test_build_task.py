import copy
import json
import unittest
from pathlib import Path

from build_task import TaskError, build_task


ROOT = Path(__file__).parent


class BuildTaskTests(unittest.TestCase):
    def setUp(self):
        self.model = json.loads((ROOT / "example_model.json").read_text())
        self.case = json.loads((ROOT / "example_case.json").read_text())

    def test_builds_prepared_task_without_changing_inputs(self):
        before = copy.deepcopy(self.model)
        task = build_task(self.model, self.case)

        self.assertEqual(task["status"], "prepared")
        self.assertEqual(task["geometry"]["named_faces"]["fixed"]["model_faces_index"], 0)
        self.assertEqual(task["geometry"]["named_faces"]["load"]["name"], "F2:load")
        self.assertEqual(task["loads"][0]["vector_n"], [0.0, 0.0, -100.0])
        self.assertEqual(self.model, before)

    def test_rejects_unknown_named_face(self):
        case = copy.deepcopy(self.case)
        case["fixed_face"] = "F99:missing"
        with self.assertRaisesRegex(TaskError, "does not exist"):
            build_task(self.model, case)

    def test_rejects_same_fixed_and_load_face(self):
        case = copy.deepcopy(self.case)
        case["load_face"] = case["fixed_face"]
        with self.assertRaisesRegex(TaskError, "different faces"):
            build_task(self.model, case)

    def test_rejects_invalid_material_and_zero_direction(self):
        case = copy.deepcopy(self.case)
        case["material"]["poisson_ratio"] = 0.5
        with self.assertRaisesRegex(TaskError, "poisson_ratio"):
            build_task(self.model, case)

        case = copy.deepcopy(self.case)
        case["force"]["vector_n"] = [0, 0, 0]
        with self.assertRaisesRegex(TaskError, "zero vector"):
            build_task(self.model, case)

    def test_keeps_fixed_and_load_parts_separate(self):
        model = copy.deepcopy(self.model)
        model["bodies"].append({"name": "Cradle", "faces": [{"index": 8, "name": "F8:load"}]})
        case = copy.deepcopy(self.case)
        case.update({"fixed_body": "Bracket", "load_body": "Cradle", "load_face": "F8:load"})
        task = build_task(model, case)

        self.assertEqual(task["geometry"]["bodies"], ["Bracket", "Cradle"])
        self.assertEqual(task["loads"][0]["body"], "Cradle")


if __name__ == "__main__":
    unittest.main()
