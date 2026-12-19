"""Drop floating specks from a generated mesh: keep components with >= MIN of the largest one's faces."""
import sys, trimesh
src, dst = sys.argv[1], sys.argv[2]; keep = float(sys.argv[3]) if len(sys.argv) > 3 else 0.02
m = trimesh.load(src, force="mesh")
parts = m.split(only_watertight=False)
big = max(len(p.faces) for p in parts)
kept = [p for p in parts if len(p.faces) >= keep * big]
out = trimesh.util.concatenate(kept)
out.visual = trimesh.visual.ColorVisuals()
out.export(dst)
print(f"{len(parts)} pieces -> {len(kept)} kept, {len(m.faces)} -> {len(out.faces)} faces")
