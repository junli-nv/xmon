import argparse
from contextlib import redirect_stderr, redirect_stdout
import io
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from helpers import sample
from xmon import cli
from xmon.recording import private_output, write_sample


class CLITests(unittest.TestCase):
    def test_every_help_scope_has_debug_and_parseable_examples(self):
        root = cli.parser()
        sub = next(a for a in root._actions if isinstance(a, argparse._SubParsersAction))
        for parser in [root, *sub.choices.values()]:
            self.assertIn("-x", parser._option_string_actions)
            self.assertIn("--debug", parser._option_string_actions)
            text = parser.format_help()
            self.assertEqual(text.count("\nExamples\n"), 1)
            self.assertGreater(text.index("\nExamples\n"), text.index("options:"))
            commands = 0
            for line in parser.epilog.splitlines()[1:]:
                words = shlex.split(line, comments=True)
                if not words:
                    continue
                self.assertEqual(words[0], "xmon")
                root.parse_args(words[1:])
                commands += 1
            self.assertGreater(commands, 0)
        for argv in (["-x", "replay", "f"], ["replay", "f", "-x"]):
            self.assertTrue(root.parse_args(argv).debug)

    def test_initial_trend_window_in_live_and_replay(self):
        parser = cli.parser()
        self.assertEqual(parser.parse_args([]).window, 60)
        self.assertEqual(parser.parse_args(["--window", "5m"]).window, 300)
        self.assertEqual(parser.parse_args(["replay", "f", "--window", "90s"]).window, 90)
        self.assertEqual(parser.parse_args(["--window", "10m", "replay", "f"]).window, 600)
        for value in ("9s", "601", "11m", "2h", "-1", "nan"):
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                parser.parse_args(["--window", value])

    def test_invalid_intervals_fail_before_operations(self):
        for value in ("0", "-1", "nan", "inf"):
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                cli.main(["--interval", value])

    def test_replay_uses_recorded_time_and_never_collects(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "record.jsonl"
            with private_output(path) as stream:
                write_sample(stream, sample(1))
                write_sample(stream, sample(7))
            with patch("xmon.ui.Display.wait", return_value=True) as wait, \
                 patch("xmon.sampler.Sampler", side_effect=AssertionError("hardware access")), \
                 redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                self.assertEqual(cli.main(["replay", str(path), "--speed", "2", "-x", "--plain"]), 0)
            wait.assert_called_once_with(3)

    def test_curses_pty_starts_switches_and_restores_terminal(self):
        import fcntl
        import pty
        import select
        import struct
        import termios
        import time
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        before = termios.tcgetattr(slave)
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 120, 0, 0))
        root = Path(__file__).resolve().parents[1]
        process = subprocess.Popen([sys.executable, str(root / "xmon"), "--interval", ".1", "--count", "3", "--window", "5m"],
            stdin=slave, stdout=slave, stderr=slave, env=dict(os.environ, TERM="xterm-256color"))
        output, deadline, sent = b"", time.monotonic()+6, False
        try:
            while process.poll() is None and time.monotonic() < deadline:
                if select.select([master], [], [], .1)[0]:
                    output += os.read(master, 65536)
                    if b"xmon" in output and not sent:
                        os.write(master, b"gicadn")
                        sent = True
            self.assertEqual(process.wait(timeout=2), 0, output.decode(errors="replace"))
            self.assertNotIn(b"Traceback", output)
            self.assertIn(b"xmon", output)
            self.assertIn(b"300s", output)
            self.assertEqual(termios.tcgetattr(slave), before)
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
