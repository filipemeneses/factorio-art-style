"""Guard the tracked images against line-ending rewrites.

A byte-level CRLF pass over the repo corrupts every PNG and GIF: the PNG signature itself holds
CR LF. Git leaves them alone (.gitattributes marks them binary), but a script or editor does not.
"""
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
PNG_END = b"\x00\x00\x00\x00IEND\xaeB`\x82"


def tracked(*patterns):
    if not shutil.which("git"):
        raise unittest.SkipTest("git is not on PATH")
    out = subprocess.run(["git", "ls-files", "-z", "--", *patterns], cwd=ROOT, capture_output=True)
    if out.returncode:
        raise unittest.SkipTest("not a git checkout")
    return [ROOT / p for p in out.stdout.decode("utf-8").split("\0") if p]


class TrackedImages(unittest.TestCase):
    def test_png_signature_and_end(self):
        bad = []
        for p in tracked("*.png"):
            data = p.read_bytes()
            if not data.startswith(PNG_SIGNATURE) or not data.endswith(PNG_END):
                bad.append(p.relative_to(ROOT).as_posix())
        self.assertEqual(bad, [], "PNG files with a broken signature or end: line endings rewritten?")

    def test_gif_signature_and_end(self):
        bad = []
        for p in tracked("*.gif"):
            data = p.read_bytes()
            if data[:6] not in (b"GIF87a", b"GIF89a") or not data.endswith(b";"):
                bad.append(p.relative_to(ROOT).as_posix())
        self.assertEqual(bad, [], "GIF files with a broken signature or end: line endings rewritten?")

    def test_git_treats_images_as_binary(self):
        if not shutil.which("git"):
            self.skipTest("git is not on PATH")
        out = subprocess.run(["git", "check-attr", "text", "diff", "--", "a.png", "a.gif", "a.ply"],
                             cwd=ROOT, capture_output=True, text=True).stdout
        self.assertEqual(out.count(": unset"), 6, out)


if __name__ == "__main__":
    unittest.main()
