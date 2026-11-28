from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]


class DocsTests(unittest.TestCase):
    def test_chinese_is_default_and_public_docs_have_english_pairs(self):
        for relative in ("README", "AGENTS", "docs/DEVELOPMENT", "docs/METRICS", "docs/ROADMAP"):
            zh, en = ROOT / (relative+".md"), ROOT / (relative+".en.md")
            self.assertTrue(zh.is_file())
            self.assertTrue(en.is_file())
            self.assertRegex(zh.read_text(), r"[\u4e00-\u9fff]")
            self.assertIn("English", zh.read_text())
            self.assertIn("中文", en.read_text())

    def test_documentation_local_links_exist(self):
        files = [*ROOT.glob("*.md"), *(ROOT / "docs").glob("*.md")]
        for path in files:
            for target in re.findall(r"!?\[[^\]]*\]\(([^)]+)\)", path.read_text()):
                if "://" in target or target.startswith("#"):
                    continue
                local = target.split("#", 1)[0]
                self.assertTrue((path.parent / local).exists(), f"{path.name}: {target}")
