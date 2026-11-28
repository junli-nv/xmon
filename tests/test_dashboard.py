import copy
import unittest
from demo_data import demo_samples
from xmon.canvas import Canvas
from xmon.dashboard import Dashboard
from xmon.history import DEFAULT, KEYS, PANELS, layout


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.dashboard = Dashboard()
        for sample in demo_samples():
            self.dashboard.update(sample)

    def test_default_gpu_vram_rdma_power_with_eight_distinct_gpu_colors(self):
        d = self.dashboard
        self.assertEqual(d.enabled, set(DEFAULT))
        self.assertEqual(len(d.history.series("gpu")), 8)
        self.assertEqual(len({s["color"] for s in d.history.series("gpu")}), 8)
        self.assertEqual(d.history.series("vram")[0]["capacity"], 186)
        self.assertEqual(len(d.history.series("rdma")), 16)
        text = d.frame(160, 48).text()
        for title in ("GPU utilization", "GPU memory", "IB / RoCE bandwidth", "GPU power", "-60s", "Gb/s"):
            self.assertIn(title, text)
        self.assertNotIn("System memory 60s", text)
        self.assertTrue(any(0x2800 <= ord(c) <= 0x28ff for c in text))

    def test_every_panel_including_primary_panels_toggles_independently(self):
        d = self.dashboard
        for key, panel in KEYS.items():
            before = set(d.enabled)
            d.key(key)
            self.assertEqual(panel in d.enabled, panel not in before)
            d.key(key)
            self.assertEqual(d.enabled, before)
        for key, panel in KEYS.items():
            if panel not in DEFAULT:
                continue
            d.key(key)
        self.assertFalse(d.enabled)
        self.assertIn("All panels hidden", d.frame().text())

    def test_narrow_screen_keeps_gpu_and_ib_on_first_page(self):
        d = self.dashboard
        panels, pages, _ = layout(d.enabled, 80, 24)
        self.assertEqual({p for p, _ in panels}, {"gpu", "rdma"})
        self.assertEqual(pages, 2)
        d.frame(80, 24)
        d.key("PGDN")
        self.assertIn("GPU memory", d.frame(80, 24).text())

    def test_layout_rectangles_do_not_overlap_or_escape_terminal(self):
        for width, height in ((80, 24), (120, 30), (160, 48)):
            _, pages, _ = layout(PANELS, width, height)
            for page in range(pages):
                panels, _, _ = layout(PANELS, width, height, page)
                occupied = set()
                for _, (x, y, w, h) in panels:
                    cells = {(xx, yy) for xx in range(x, x+w) for yy in range(y, y+h)}
                    self.assertFalse(cells & occupied)
                    self.assertTrue(all(0 <= xx < width and 2 <= yy < height-3 for xx, yy in cells))
                    occupied |= cells

    def test_zoom_expand_scope_and_missing_do_not_change_native_sample(self):
        d = self.dashboard
        snapshot = copy.deepcopy(d.sample)
        d.key("+")
        self.assertEqual(d.window, 30)
        d.key("ENTER")
        self.assertEqual(len(d.panels()[0]), 1)
        d.key("p")
        self.assertEqual(d.scope, "physical")
        self.assertEqual(len(d.history.series("rdma", scope="physical")), 16)
        self.assertEqual(d.sample, snapshot)

    def test_missing_value_is_a_break_not_a_zero_or_interpolated_bridge(self):
        canvas = Canvas(20, 10)
        canvas.curve((0, 0, 20, 10), [(0, 100), (30, None), (60, 100)], 0, 60, 100, 1)
        self.assertTrue(all(ch == " " for row in canvas.cells for ch, _ in row[2:18]))

    def test_freeze_uses_fixed_chart_end_and_process_sort_is_independent(self):
        d = self.dashboard
        d.key(" ")
        end = d.frozen_end
        next_sample = next(demo_samples(1))
        next_sample["monotonic"] = 100
        d.update(next_sample)
        self.assertEqual(d.frozen_end, end)
        d.key("t")
        self.assertIn("top", d.enabled)
        d.key("M")
        self.assertEqual(d.sort, "memory")

    def test_wide_default_has_three_gpu_charts_above_full_width_rdma(self):
        for width, height in ((120, 40), (160, 48)):
            panels, pages, page = layout(DEFAULT, width, height)
            rects = dict(panels)
            self.assertEqual(set(rects), set(DEFAULT))
            self.assertEqual({rects[p][1] for p in ("gpu", "vram", "power")}, {2})
            self.assertEqual(rects["rdma"][0], 0)
            self.assertEqual(rects["rdma"][2], width)
            self.assertGreater(rects["rdma"][1], 2)
            self.assertEqual((pages, page), (1, 0))
            extra = set(DEFAULT)|{"temperature", "tensor"}
            first, total, _ = layout(extra, width, height)
            self.assertEqual({p for p, _ in first}, extra)
            self.assertEqual(total, 1)

    def test_nvlink_toggle_splits_ib_without_replacing_gpu_panels(self):
        d = self.dashboard
        d.frame(160, 48)
        before = dict(d.panels()[0])
        d.key("l")
        after = dict(d.panels()[0])
        self.assertEqual(set(after), set(DEFAULT)|{"nvlink"})
        for panel in ("gpu", "vram", "power"):
            self.assertEqual(after[panel], before[panel])
        self.assertEqual(after["rdma"][2], 80)
        self.assertEqual(after["nvlink"], (80, after["rdma"][1], 80, after["rdma"][3]))
        self.assertIsNone(d.expanded)
        self.assertEqual(d.panels()[1], 1)
        d.key("l")
        self.assertEqual(dict(d.panels()[0]), before)

    def test_six_tile_limit_keeps_gpu_row_and_ib_when_paging(self):
        panels, pages, _ = layout(PANELS, 160, 48)
        self.assertEqual(len(panels), 6)
        self.assertGreater(pages, 1)
        seen = set()
        anchor = dict(layout(DEFAULT, 160, 48)[0])
        for page in range(pages):
            visible = dict(layout(PANELS, 160, 48, page)[0])
            self.assertLessEqual(len(visible), 6)
            self.assertTrue(set(DEFAULT).issubset(visible))
            for panel in ("gpu", "vram", "power"):
                self.assertEqual(visible[panel], anchor[panel])
            seen.update(visible)
        self.assertEqual(seen, set(PANELS))
