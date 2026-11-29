import unittest
from types import SimpleNamespace
from unittest.mock import Mock
from xmon.canvas import Canvas
from xmon.core import metric
from xmon.dashboard import Dashboard
from xmon.ui import Display
from test_cpu_display import snapshot


class DisplayFixTests(unittest.TestCase):
    def test_vertical_dashed_curve_is_not_erased_by_its_x_column(self):
        for column in range(12):
            c = Canvas(20, 20)
            stamp = column / 39
            c.curve((0, 0, 20, 20), [(stamp, 0), (stamp, 100)],
                    0, 1, 100, 1, dashed=True)
            occupied = sum(any(0x2800 < ord(ch) <= 0x28ff for ch, _ in row)
                           for row in c.cells)
            self.assertGreater(occupied, 10, column)

    def test_missing_disk_samples_keep_a_gap(self):
        c = Canvas(40, 20)
        c.curve((0, 0, 40, 20), [(0, 10), (10, None), (20, 80)],
                0, 20, 100, 1, dashed=True)
        self.assertTrue(all(ch == " " for row in c.cells for ch, _ in row[4:36]))

    def test_memory_axis_is_decimal_and_disk_keeps_small_rates(self):
        d = Dashboard(["memory"])
        d.update(snapshot([metric("memory", "RAM", "total", 1024*1024**3, "B"),
                           metric("memory", "RAM", "used", 300*1024**3, "B")]))
        text = d.frame(120, 40).text()
        self.assertIn("1,250.0", text)
        self.assertNotRegex(text, r"\d[eE][+-]?\d")
        d = Dashboard(["disk"])
        d.update(snapshot([metric("disk", "sda", name, .05*1024**2, "B/s")
                           for name in ("read_bytes_per_s", "write_bytes_per_s")]))
        text = d.frame(120, 40).text()
        self.assertIn("R 0.050 W 0.050", text)
        self.assertIn("R solid / W dashed", text)
        self.assertNotIn("RX solid", text)
        self.assertNotRegex(text, r"\d[eE][+-]?\d")

    def test_shift_tab_reverses_focus_in_normal_and_expanded_views(self):
        d = Dashboard()
        d.frame(160, 48)
        first = d.focus
        d.key("TAB")
        next_panel = d.focus
        d.key("SHIFT_TAB")
        self.assertEqual(d.focus, first)
        d.key("SHIFT_TAB")
        self.assertNotEqual(d.focus, first)
        d.key("TAB")
        self.assertEqual(d.focus, first)
        d.key("ENTER")
        d.key("TAB")
        d.key("SHIFT_TAB")
        self.assertEqual((d.focus, d.expanded), (first, first))
        self.assertNotEqual(next_panel, first)

    def test_curses_backtab_maps_to_reverse_navigation(self):
        display = Display.__new__(Display)
        display.curses = SimpleNamespace(KEY_DOWN=258, KEY_UP=259,
                                         KEY_NPAGE=338, KEY_PPAGE=339, KEY_BTAB=353)
        display.screen = Mock()
        display.screen.getch.side_effect = [353, ord("q")]
        display.dashboard = Mock()
        display.dashboard.key.side_effect = [True, False]
        display.draw = Mock()
        self.assertFalse(display.wait(1))
        self.assertEqual(display.dashboard.key.call_args_list[0].args, ("SHIFT_TAB",))
