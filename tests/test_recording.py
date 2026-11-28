import copy
import json
from pathlib import Path
import tempfile
import unittest
import warnings
from helpers import sample
from xmon import export
from xmon.recording import private_output, samples, validate, write_sample


class RecordingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def record(self, name="run.jsonl", records=None):
        path = self.root / name
        with private_output(path) as stream:
            for record in records or [sample(1, 0), sample(2, None), sample(3, 90)]:
                write_sample(stream, record)
        return path

    def test_round_trip_gzip_zero_missing_and_private_mode(self):
        for name in ("run.jsonl", "run.jsonl.gz"):
            path = self.record(name)
            data = list(samples(path))
            self.assertEqual(len(data), 3)
            self.assertEqual(data[0]["metrics"][0]["value"], 0)
            self.assertIsNone(data[1]["metrics"][0]["value"])
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            with self.assertRaises(FileExistsError):
                with private_output(path):
                    pass
            self.assertEqual(len(list(samples(path))), 3)

    def test_interrupted_plain_file_recovers_complete_records_with_warning(self):
        path = self.record()
        with path.open("a") as stream:
            stream.write('{"type":')
        with warnings.catch_warnings(record=True) as caught:
            self.assertEqual(len(list(samples(path))), 3)
        self.assertIn("incomplete final record", str(caught[0].message))

    def test_bad_middle_record_is_not_silently_ignored(self):
        path = self.record()
        with path.open("a") as stream:
            stream.write("{bad json}\n")
        with self.assertRaisesRegex(ValueError, "invalid JSON"):
            list(samples(path))

    def test_schema_and_duplicate_metrics_are_rejected(self):
        for mutate in ("schema", "duplicate", "nan"):
            record = sample()
            if mutate == "schema":
                record["schema"] = "future/9"
            elif mutate == "duplicate":
                record["metrics"] *= 2
            else:
                record["metrics"][0]["value"] = float("nan")
            with self.assertRaises(ValueError):
                validate(record)

    def test_nmon_field_order_and_missing_are_preserved(self):
        path, output = self.record(), self.root / "nmon.json"
        self.assertEqual(export.nmon(path, output), 3)
        data = json.loads(output.read_text())
        self.assertEqual(data["types"][0]["fields"], ["gpu_busy [%]"])
        self.assertEqual([r["t0"] for r in data["data"]], [[0], [None], [90]])
        self.assertTrue(data["data"][0]["when"].endswith("+00:00"))

    def test_html_is_offline_and_untrusted_strings_are_safe(self):
        host = "</script><script>alert(1)</script>"
        path = self.record(records=[sample(hostname=host)])
        output = self.root / "report.html"
        export.html(path, output)
        text = output.read_text()
        self.assertNotIn(host, text)
        self.assertIn("\\u003c/script\\u003e", text)
        self.assertNotIn("/*XMON_DATA*/null", text)
        self.assertNotIn("https://", text)
        self.assertIn("textContent", text)

    def test_mixed_hosts_and_empty_export_fail_before_creating_output(self):
        output = self.root / "report.html"
        for records in ([sample(), sample(2, hostname="other")], []):
            path = self.root / ("mixed.jsonl" if records else "empty.jsonl")
            with private_output(path) as stream:
                for record in records:
                    write_sample(stream, record)
            with self.assertRaises(ValueError):
                export.html(path, output)
            self.assertFalse(output.exists())

    def test_html_size_limit_is_explicit(self):
        from unittest.mock import patch
        path, output = self.record(), self.root / "large.html"
        with patch("xmon.export.HTML_MAX_BYTES", 1):
            with self.assertRaisesRegex(ValueError, "32 MiB"):
                export.html(path, output)
        self.assertFalse(output.exists())
