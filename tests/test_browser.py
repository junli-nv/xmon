"""Opt-in real-browser acceptance; CI installs its isolated test dependency."""
import os
from pathlib import Path
import unittest


@unittest.skipUnless(os.getenv("XMON_BROWSER_TEST") == "1", "opt-in browser test")
class BrowserTests(unittest.TestCase):
    def test_offline_report_renders_and_filters(self):
        from playwright.sync_api import sync_playwright
        report = Path(__file__).resolve().parents[1] / "examples/demo.html"
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(viewport={"width": 1280, "height": 900})
            errors, network = [], []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.on("request", lambda req: network.append(req.url) if req.url.startswith(("http:", "https:")) else None)
            page.goto(report.as_uri())
            self.assertGreater(page.locator("#metric option").count(), 0)
            self.assertIn("samples", page.locator("#meta").inner_text())
            page.locator("#start").fill("2099-01-01T00:00")
            page.locator("#start").dispatch_event("change")
            self.assertEqual(page.evaluate("points.length"), 0)
            page.locator("#reset").click()
            self.assertGreater(page.evaluate("points.length"), 0)
            self.assertFalse(errors, errors)
            self.assertFalse(network, network)
            browser.close()
