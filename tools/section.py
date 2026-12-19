#!/usr/bin/env python3
"""Print one section of a Markdown doc, so a link's target is read without the whole file.

    python tools/section.py docs/SPEC.md#frozen-patch    # that heading and its subsections
    python tools/section.py docs/SPEC.md "Frozen patch"   # the same, by heading text
    python tools/section.py docs/SPEC.md                  # outline: line, ~tokens, heading

A link copied from a skill reference (../../../../docs/SPEC.md#...) works too: a path that does
not exist from here is looked up in docs/.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def slug(heading):
    """The anchor GitHub gives a heading."""
    return re.sub(r"[^\w\- ]", "", heading.strip().lower()).replace(" ", "-")


def headings(lines):
    """(line index, level, text) of each heading outside code fences."""
    out, fence = [], False
    for i, line in enumerate(lines):
        if line.lstrip().startswith(("```", "~~~")):
            fence = not fence
        elif not fence:
            m = re.match(r"(#{1,6})\s+(.*?)\s*#*\s*$", line)
            if m:
                out.append((i, len(m.group(1)), m.group(2)))
    return out


def _end(hs, k, total):
    level = hs[k][1]
    return next((i for i, lv, _ in hs[k + 1:] if lv <= level), total)


def section(text, name):
    """The section whose heading or anchor is `name`, with its subsections, or None."""
    lines = text.splitlines()
    hs = headings(lines)
    want = slug(name.lstrip("#"))
    for k, (i, _, title) in enumerate(hs):
        if slug(title) == want:
            return "\n".join(lines[i:_end(hs, k, len(lines))]).rstrip() + "\n"
    return None


def outline(text):
    lines = text.splitlines()
    hs = headings(lines)
    return "\n".join(f"{i + 1:5} {len(chr(10).join(lines[i:_end(hs, k, len(lines))])) // 4:6} "
                     f"{'#' * lv} {title}" for k, (i, lv, title) in enumerate(hs))


def find(path):
    p = Path(path)
    return p if p.exists() else ROOT / "docs" / p.name


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not 1 <= len(argv) <= 2:
        sys.exit(__doc__)
    path, _, anchor = argv[0].partition("#")
    name = argv[1] if len(argv) == 2 else anchor
    text = find(path).read_text(encoding="utf-8")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if not name:
        print(outline(text))
        return
    found = section(text, name)
    if found is None:
        sys.exit(f"{path}: no heading '{name}'. Outline (line, ~tokens, heading):\n{outline(text)}")
    sys.stdout.write(found)


if __name__ == "__main__":
    main()
