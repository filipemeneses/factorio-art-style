import sys, trimesh, numpy as np
from trimesh import smoothing
src, dst, it = sys.argv[1], sys.argv[2], int(sys.argv[3])
m = trimesh.load(src, process=True)
# keep the largest connected piece: TripoSR leaves floating specks
parts = m.split(only_watertight=False)
m = max(parts, key=lambda p: len(p.faces))
m.visual = trimesh.visual.ColorVisuals()
smoothing.filter_taubin(m, lamb=0.5, nu=-0.53, iterations=it)
m.export(dst)
print(len(parts), 'pieces ->', len(m.faces), 'faces', m.bounds.round(2).tolist())
