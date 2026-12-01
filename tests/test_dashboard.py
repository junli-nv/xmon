import copy
import unittest
from demo_data import demo_samples
from xmon.canvas import Canvas
from xmon.dashboard import Dashboard
from xmon.history import DEFAULT, KEYS, METRIC_VIEWS, PANELS, layout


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

    def test_panel_shortcuts_appear_inside_their_own_borders(self):
        d = self.dashboard
        d.enabled = set(PANELS)
        expected = {panel: "s metric" for panel in METRIC_VIEWS}
        expected.update(rdma="p scope", nvlink="b view", top="↑↓ scroll")
        for width, height in ((80, 24), (120, 30)):
            d.frame(width, height)
            found = set()
            for page in range(d.panels()[1]):
                d.page = page
                canvas = d.frame(width, height).text().splitlines()
                for panel, (x, y, w, h) in d.panels()[0]:
                    if panel in expected:
                        border = canvas[y+h-1][x:x+w]
                        self.assertIn(expected[panel], border)
                        self.assertTrue(border.startswith("└") and border.endswith("┘"))
                        found.add(panel)
            self.assertEqual(found, set(expected))

    def test_narrow_screen_keeps_gpu_ib_and_tensor_on_first_page(self):
        d = self.dashboard
        panels, pages, _ = layout(d.enabled, 80, 24)
        self.assertEqual({p for p, _ in panels}, {"gpu", "rdma", "tensor"})
        self.assertEqual(pages, 3)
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

    def test_wide_default_has_three_gpu_charts_above_rdma_tensor_and_nvlink(self):
        for width, height in ((120, 40), (160, 48)):
            panels, pages, page = layout(DEFAULT, width, height)
            rects = dict(panels)
            self.assertEqual(set(rects), set(DEFAULT))
            self.assertEqual({rects[p][1] for p in ("gpu", "vram", "power")}, {2})
            self.assertEqual(rects["rdma"][0], 0)
            self.assertEqual(rects["rdma"][2], width//3)
            self.assertEqual(rects["tensor"][0], width//3)
            self.assertEqual(rects["nvlink"][0], width*2//3)
            self.assertGreater(rects["rdma"][1], 2)
            self.assertEqual((pages, page), (1, 0))
            extra = set(DEFAULT)|{"temperature", "network"}
            first, total, _ = layout(extra, width, height)
            self.assertEqual({p for p, _ in first}, set(DEFAULT))
            second, _, _ = layout(extra, width, height, page=1)
            self.assertEqual({p for p, _ in second}, {"temperature", "network"})
            self.assertEqual(total, 2)

    def test_nvlink_toggle_splits_ib_without_replacing_gpu_panels(self):
        d = self.dashboard
        d.frame(160, 48)
        before = dict(d.panels()[0])
        d.key("l")
        self.assertNotIn("nvlink", dict(d.panels()[0]))
        d.key("l")
        after = dict(d.panels()[0])
        self.assertEqual(set(after), set(DEFAULT)|{"nvlink"})
        for panel in ("gpu", "vram", "power"):
            self.assertEqual(after[panel], before[panel])
        self.assertEqual(after["rdma"][2], 53)
        self.assertEqual(after["nvlink"], (106, after["rdma"][1], 54, after["rdma"][3]))
        self.assertIsNone(d.expanded)
        self.assertEqual(d.panels()[1], 1)
        self.assertEqual(dict(d.panels()[0]), before)

    def test_pages_cover_each_enabled_panel_once(self):
        for width, height in ((72, 24), (80, 24), (120, 30), (160, 48)):
            with self.subTest(size=(width, height)):
                first, pages, _ = layout(PANELS, width, height)
                if width >= 110:
                    self.assertEqual({p for p, _ in first}, set(DEFAULT))
                    self.assertEqual(pages, 3)
                seen = []
                for page in range(pages):
                    visible = layout(PANELS, width, height, page)[0]
                    self.assertLessEqual(len(visible), 6)
                    seen.extend(panel for panel, _ in visible)
                self.assertCountEqual(seen, PANELS.keys())

    def test_reopened_window_stays_on_the_current_page(self):
        d = self.dashboard
        d.frame(120, 40)
        for key in ("e", "n", "n", "e"):
            d.key(key)
        first_page = [panel for panel, _ in d.panels()[0]]
        self.assertEqual(first_page, ["gpu", "vram", "power", "rdma", "nvlink", "tensor"])

        for key in ("c", "m", "d", "n"):
            d.key(key)
        second_page = ["cpu", "memory", "disk", "network"]
        self.assertEqual(d.page, 1)
        self.assertEqual(d.focus, "network")
        self.assertIn("Network throughput", d.frame(120, 40).text())
        self.assertNotIn("Tensor activity", d.frame(120, 40).text())
        self.assertEqual([panel for panel, _ in d.panels()[0]], second_page)

        d.key("PGUP")
        self.assertEqual([panel for panel, _ in d.panels()[0]], first_page)
        d.key("PGDN")
        d.key("e")
        self.assertEqual(d.page, 1)
        self.assertEqual([panel for panel, _ in d.panels()[0]], second_page)
        d.key("a")
        self.assertEqual(d.page, 0)
        self.assertEqual([panel for panel, _ in d.panels()[0]],
                         ["gpu", "vram", "power", "rdma", "tensor", "nvlink"])

    def test_opening_panel_from_full_page_preserves_another_full_page(self):
        d = self.dashboard
        d.frame(120, 40)
        for key in ("n", "c", "m", "d", "h", "f"):
            d.key(key)
        original_second = [panel for panel, _ in d.panels()[0]]
        d.key("PGUP")
        d.key("j")
        self.assertEqual(d.page, 1)
        self.assertEqual([panel for panel, _ in d.panels()[0]], ["errors"])
        d.key("PGDN")
        self.assertEqual([panel for panel, _ in d.panels()[0]], original_second)
        d.key("j")
        self.assertEqual(d.page, 1)
        self.assertEqual([panel for panel, _ in d.panels()[0]], original_second)

    def test_assigned_windows_reflow_with_focus_on_resize(self):
        d = self.dashboard
        d.frame(120, 40)
        for key in ("n", "c", "m", "d"):
            d.key(key)
        d.frame(80, 24)
        self.assertEqual(d.focus, "disk")
        self.assertIn("Disk I/O", d.frame(80, 24).text())
        seen = []
        for page in range(d.panels()[1]):
            d.page = page
            seen.extend(panel for panel, _ in d.panels()[0])
        self.assertCountEqual(seen, d.enabled)

    def test_page_down_and_up_show_distinct_charts(self):
        d = self.dashboard
        d.frame(160, 48)
        d.enabled.update({"clock", "temperature"})
        d.key("PGDN")
        self.assertEqual({panel for panel, _ in d.panels()[0]}, {"clock", "temperature"})
        self.assertIn("page 2/2", d.frame(160, 48).text())
        d.key("PGUP")
        self.assertEqual({panel for panel, _ in d.panels()[0]}, set(DEFAULT))
        self.assertIn("page 1/2", d.frame(160, 48).text())
        d.focus = "nvlink"
        d.key("ENTER")
        d.key("TAB")
        self.assertEqual(d.expanded, "temperature")
        d.key("ENTER")
        self.assertEqual(d.page, 1)
        self.assertEqual(d.focus, "temperature")

    def test_ethernet_footer_and_chart_share_rolling_average(self):
        from xmon.core import metric

        dashboard = Dashboard((set(DEFAULT) - {"tensor"}) | {"network"})
        names = ("eth0", "eth1", "eth2", "gid-rdma", "physical-rdma", "eth-down", "virtual")
        for tick, rate in ((1, 1e9), (8, 3e9), (9, 5e9)):
            rows = []
            for name in names:
                if name != "virtual":
                    rows.append(metric("netdev", name, "physical_ethernet_up", int(name != "eth-down"), "bool"))
                rows.extend(metric("netdev", name, f"{direction}_bytes_per_s", rate, "B/s")
                            for direction in ("rx", "tx"))
            dashboard.update(dict(monotonic=tick, timestamp="test", sequence=tick,
                                  hostname="SYNTHETIC", metrics=rows, issues=["SYNTHETIC warning"],
                                  topology={"devices": [{"netdevs": [{"name": "gid-rdma"}]}],
                                            "physical_ports": [{"netdev": "physical-rdma"}]}))
        text = dashboard.frame(72, 24).text()
        self.assertIn("Ethernet/OS 5s avg GB/s | eth0 RX 4.0 TX 4.0 | +4 more", text)
        self.assertIn("SYNTHETIC warning", text)
        self.assertIn("IB / RoCE bandwidth", text)
        self.assertIn("gid-rdma RX 4.0 TX 4.0", dashboard.summary())
        self.assertIn("physical-rdma RX 4.0 TX 4.0", dashboard.summary())
        series = dashboard.history.series("network")
        self.assertEqual({s["points"][-1] for s in series}, {(9, 4.0)})
        dashboard.focus, dashboard.expanded = "network", "network"
        chart = dashboard.frame(120, 40).text()
        self.assertIn("5s avg", chart)
        self.assertIn("eth0 RX 4.0 TX 4.0", chart)
        self.assertIn("Network throughput", dashboard.frame(80, 24).text())
        self.assertIn("Network throughput", dashboard.frame(120, 40).text())
        dashboard.key("n")
        self.assertNotIn("Network throughput", dashboard.frame(120, 40).text())
        dashboard.key("a")
        self.assertIn("Tensor activity", dashboard.frame(120, 40).text())
        self.assertNotIn("Network throughput", dashboard.frame(120, 40).text())

    def test_sm_clock_is_an_optional_per_gpu_mhz_chart(self):
        d = self.dashboard
        self.assertNotIn("clock", d.enabled)
        d.key("f")
        text = d.frame(160, 48).text()
        self.assertIn("GPU SM clock", text)
        self.assertIn("MHz", text)
        series = d.history.series("clock")
        self.assertEqual([row["label"] for row in series], [f"GPU{i}" for i in range(8)])
        self.assertTrue(all(row["points"][-1][1] > 1000 for row in series))
        d.key("f")
        self.assertNotIn("GPU SM clock", d.frame(160, 48).text())

        old = Dashboard(["clock"])
        sample = next(demo_samples(1))
        sample["metrics"] = [row for row in sample["metrics"] if row["name"] != "sm_clock"]
        old.update(sample)
        self.assertIn("N/A (no telemetry)", old.summary())

    def test_each_gpu_detail_view_plots_its_own_metric(self):
        from xmon.core import metric
        from xmon.history import GPU_VIEWS

        for panel, views in GPU_VIEWS.items():
            d = Dashboard([panel])
            sample = next(demo_samples(1))
            sample["metrics"].extend(metric("gpu", "GPU-fixture", field, 82, "fixture",
                                            source="NVML GPU9") for field, _ in views)
            d.update(sample)
            d.frame(120, 40)
            for field, title in views:
                d.key("s")
                self.assertIn(title, d.frame(120, 40).text())
                self.assertTrue(any(row["entity"] == "GPU-fixture" for row in d.history.series(field)))
                self.assertIn(title, d.summary())

    def test_continuous_trends_smooth_and_error_counts_stay_exact(self):
        from xmon.core import metric

        panels = ("gpu", "power", "vram", "cpu", "memory", "disk", "nvlink", "errors")
        d = Dashboard(panels)
        fields = (
            ("gpu", "GPU0", "gpu_busy", 1),
            ("gpu", "GPU0", "power", 1),
            ("gpu", "GPU0", "memory_used", 1024**3),
            ("cpu", "total", "busy_pct", 1),
            ("memory", "node", "used", 1024**3),
            ("disk", "nvme0", "read_bytes_per_s", 1024**2),
            ("gpu", "GPU0", "nvlink_rx", 10**9),
            ("nvlink-link", "GPU0/L0", "nvlink_rx", 10**9),
        )
        for tick, value in ((1, 0), (2, 20), (3, 40)):
            sample = dict(monotonic=tick, timestamp="test", sequence=tick,
                          hostname="SYNTHETIC", issues=[], metrics=[
                metric(group, entity, key, value * scale, "fixture")
                for group, entity, key, scale in fields
            ])
            sample["metrics"] += [
                metric(group, entity, key, 2**53 + tick, "events", kind="counter")
                for group, entity, key in (
                    ("gpu", "GPU0", "xid_errors"),
                    ("gpu", "GPU0", "ecc_corrected"),
                    ("nvlink-link", "GPU0/L0", "rx_errors"),
                )
            ]
            d.update(sample)
        for panel in panels[:-2]:
            self.assertEqual(d.history.series(panel)[0]["points"][-1], (3, 20.0), panel)
        for mode in ("node", "gpu", "link"):
            rows = d.history.series("nvlink", nvlink_mode=mode)
            self.assertTrue(any(row["points"][-1] == (3, 160.0) for row in rows), mode)
        for panel in ("errors", "ecc_corrected", "nvlink-errors"):
            self.assertEqual(d.history.series(panel)[0]["points"][-1], (3, 2**53 + 3), panel)
        self.assertIn(f"GPU0 {2**53 + 3} events", d.summary())

    def test_nvlink_uses_fixed_gigabits_and_decimal_ticks(self):
        from xmon.core import metric
        from xmon.charts import chart

        d = Dashboard(["nvlink"])
        sample = next(demo_samples(1))
        sample["metrics"] = [
            metric("gpu", "GPU0", "nvlink_rx", 5.4e12, "B/s"),
            metric("gpu", "GPU0", "nvlink_tx", 2e8, "B/s"),
        ] + [
            metric("nvlink-link", f"GPU0/L{i}", "nvlink_rx", rate, "B/s",
                   source=f"NVML GPU0 L{i}")
            for i, rate in enumerate((2e11, 3e11, 4e11, 5e11, 1.8e12))
        ]
        d.update(sample)
        text = d.frame(120, 40).text()
        self.assertIn("Gb/s auto", text)
        self.assertIn("50,000.0", text)
        self.assertIn("RX 43,200.0 TX 1.6", text)
        self.assertNotRegex(text, r"\de[+-]\d")
        self.assertIn("(Gb/s, 5s avg)", d.summary())

        d.nvlink_mode = "link"
        for label in ("GPU0 L0 RX 1,600.0", "GPU0 L4 RX 14,400.0"):
            canvas = Canvas(120, 40)
            pages = chart(canvas, "nvlink", (0, 0, 120, 40), d.history,
                          nvlink_mode="link", device_page=0)
            self.assertEqual(pages, 1)
            self.assertIn("Gb/s auto", canvas.text())
            self.assertIn("15,000.0", canvas.text())
            self.assertNotRegex(canvas.text(), r"\de[+-]\d")
            self.assertIn(label, canvas.text())
        self.assertIn("(Gb/s, 5s avg)", d.summary())
        self.assertIn("GPU0 L4 RX 14,400.0", d.summary())
        self.assertEqual(d.history.series("nvlink", nvlink_mode="link")[-1]["points"][-1][1], 14400)
        self.assertEqual(sample["metrics"][-1]["value"], 1.8e12)

    def test_nvlink_link_and_error_views_use_distinct_units(self):
        from xmon.core import metric

        d = Dashboard(["nvlink"])
        data = next(demo_samples(1))
        data["metrics"].extend((
            metric("nvlink-link", "fixture/L17", "nvlink_rx", 2e9, "B/s", source="NVML GPU2 L17"),
            metric("nvlink-link", "fixture/L17", "rx_errors", 3, "events", source="NVML GPU2 L17"),
        ))
        d.update(data)
        d.key("b")
        d.key("b")
        self.assertIn("GPU2 L17 RX 16.0", d.frame(120, 40).text())
        d.key("b")
        self.assertIn("GPU2 L17 3 events", d.frame(120, 40).text())
        self.assertIn("RX errors", d.frame(120, 40).text())
