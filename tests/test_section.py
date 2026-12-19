import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import section  # noqa: E402

DOC = """# Title

intro

## Kinds and what gets rendered

kinds

### Sub `part`

sub

```yaml
# not a heading
```

## Remnants (destroyed)

wreck
"""


class SectionTests(unittest.TestCase):
    def test_anchor_like_github(self):
        self.assertEqual(section.slug("Remnants (destroyed)"), "remnants-destroyed")
        self.assertEqual(section.slug("Your own model: the Blender add-on"), "your-own-model-the-blender-add-on")
        self.assertEqual(section.slug("Sub `part`"), "sub-part")

    def test_section_keeps_subsections_and_stops_at_its_level(self):
        text = section.section(DOC, "#kinds-and-what-gets-rendered")
        self.assertIn("### Sub `part`", text)
        self.assertIn("# not a heading", text)                 # fenced, so not a boundary
        self.assertNotIn("wreck", text)
        self.assertEqual(section.section(DOC, "Remnants (destroyed)"), "## Remnants (destroyed)\n\nwreck\n")
        self.assertIsNone(section.section(DOC, "missing"))

    def test_outline_lists_headings_outside_fences(self):
        lines = section.outline(DOC).splitlines()
        self.assertEqual(len(lines), 4)
        self.assertTrue(lines[1].endswith("## Kinds and what gets rendered"))

    def test_every_doc_anchor_in_the_skill_resolves(self):
        skill = ROOT / ".claude" / "skills" / "factorio-art"
        missing = []
        for md in [*skill.rglob("*.md"), ROOT / "AGENTS.md"]:
            for doc, anchor in re.findall(r"docs/(\w+\.md)#([\w-]+)", md.read_text(encoding="utf-8")):
                text = (ROOT / "docs" / doc).read_text(encoding="utf-8")
                if section.section(text, anchor) is None:
                    missing.append(f"{md.name}: {doc}#{anchor}")
        self.assertEqual(missing, [])


if __name__ == "__main__":
    unittest.main()
