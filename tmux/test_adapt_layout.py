import importlib.util
import json
from pathlib import Path
import unittest


MODULE_PATH = Path(__file__).with_name("adapt-layout.py")
SPEC = importlib.util.spec_from_file_location("adapt_layout", MODULE_PATH)
adapt_layout = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(adapt_layout)


class AdaptLayoutTests(unittest.TestCase):
    def test_wide_landscape_five_panes_prefers_three_by_two(self):
        # main-1 (269x65, 19x42 px cells): 3x2 gives 89-134 cols x 32 rows.
        self.assertEqual(adapt_layout.choose_grid(5, 269, 65, 19, 42), (3, 2))
        self.assertEqual(adapt_layout.choose_grid(4, 269, 65, 19, 42), (2, 2))
        self.assertEqual(adapt_layout.choose_grid(6, 269, 65, 19, 42), (3, 2))

    def test_narrow_side_split_respects_min_width(self):
        # side-top (151x60): 3 cols would drop below 60 cols/pane, so stay 2x3.
        self.assertEqual(adapt_layout.choose_grid(5, 151, 60, 19, 42), (2, 3))
        self.assertEqual(adapt_layout.choose_grid(4, 151, 60, 19, 42), (2, 2))

    def test_portrait_prefers_more_rows(self):
        # Tall portrait (151x120): 5-6 panes stack in 2 cols x 3 rows.
        self.assertEqual(adapt_layout.choose_grid(5, 151, 120, 19, 42), (2, 3))
        self.assertEqual(adapt_layout.choose_grid(6, 151, 120, 19, 42), (2, 3))

    def test_build_json_grid_exact_dimensions(self):
        panes = [(1, "%328"), (2, "%558"), (3, "%610"), (4, "%577"), (5, "%609")]
        raw = adapt_layout.build_json_grid(panes, 269, 65, rows=2)
        data = json.loads(raw)
        self.assertEqual(data["V"], 2)
        rows = data["L"]["c"]
        self.assertEqual(len(rows), 2)
        self.assertEqual([p["w"] for p in rows[0]["c"]], [89, 89, 89])
        self.assertEqual([p["w"] for p in rows[1]["c"]], [134, 134])
        self.assertEqual([r["h"] for r in rows], [32, 32])
        self.assertEqual([r["y"] for r in rows], [0, 33])
        self.assertEqual([p["I"] for r in rows for p in r["c"]], ["%328", "%558", "%610", "%577", "%609"])


if __name__ == "__main__":
    unittest.main()
