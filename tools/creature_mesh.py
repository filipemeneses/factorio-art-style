"""Turn image-to-3D output (Hunyuan3D-2 and the like) into creature parts the kit can rig.

    python tools/creature_mesh.py shell GEN.glb OUT.ply [--head +x]
    python tools/creature_mesh.py mound GEN.glb OUT.ply

shell: a generated creature becomes its rigid body. Thin parts (legs, hairs, antennae) go by a
morphological opening of the voxelized mesh, the original surface detail near the thick core
stays, a flat floor is cut just under the plate skirts (no leg stubs, no sagging belly) and the
result is rebuilt watertight. The kit adds rigged legs, whiskers, eyes and antennae on top.

mound: a generated heap (the nest). Floating debris goes. Relief at three scales labels the
surface: small bumps in hollows are beads, the hollows and the ground skirt are resin, the rest
is egg shell (whose material paints its own membrane veins). The labels are vertex colours
(G resin, B bead) that the kit's materials mix by. The egg tips, the strongest large bumps, go
to OUT.json: the kit seats its copper caps there and runs arcs and cracks between them.

Both write PLY in the creature frame: head toward +Y (shell) or the reference view from -Y
(mound: the view the image showed faces the game camera), up +Z, floor at z = 0, centred on x and y. Scale is left
alone: the spec fits it. Sizes below are in the generator's units (Hunyuan3D-2 fills [-1, 1]).

Needs the optional packages in requirements-mesh.txt (trimesh, scipy, scikit-image,
fast-simplification); rendering does not.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

try:
    import scipy.sparse as sp
    import scipy.sparse.csgraph as cg
    import trimesh
    from scipy import ndimage
    from scipy.spatial import cKDTree
    from skimage import measure
    from trimesh import smoothing
except ImportError as e:                                    # pragma: no cover
    sys.exit(f"{e}: pip install -r requirements-mesh.txt")


def load(path):
    m = trimesh.load(path, force="mesh", process=True)
    m.visual = trimesh.visual.ColorVisuals()
    return m


def to_creature(m, head):
    """glTF axes (y up, the image's viewer at +z) to the kit's (z up). With head set, the body
    axis goes to +Y; otherwise the image's viewer ends up at -Y, where the game camera is."""
    v = m.vertices
    if head in ("+x", "-x"):
        s = 1.0 if head == "+x" else -1.0
        out = np.c_[s * v[:, 2], s * v[:, 0], v[:, 1]]
    elif head in ("+z", "-z"):                 # facing the image's viewer, or away
        s = 1.0 if head == "+z" else -1.0
        out = np.c_[-s * v[:, 0], s * v[:, 2], v[:, 1]]
    else:
        out = np.c_[v[:, 0], -v[:, 2], v[:, 1]]
    return trimesh.Trimesh(out, m.faces, process=False)


def ground(m):
    lo, hi = m.bounds
    m.apply_translation([-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, -lo[2]])
    return m


def voxels(m, pitch):
    """Solid occupancy: dense surface samples, sealed by a small dilation, filled, eroded back."""
    lo = m.bounds[0] - 6 * pitch
    shape = np.ceil((m.bounds[1] - m.bounds[0]) / pitch).astype(int) + 13
    pts = m.sample(int(m.area / pitch ** 2 * 6))
    idx = np.floor((pts - lo) / pitch).astype(int)
    surf = np.zeros(shape, bool)
    surf[idx[:, 0], idx[:, 1], idx[:, 2]] = True
    seal = max(2, int(round(0.016 / pitch)))
    filled = ndimage.binary_fill_holes(ndimage.binary_dilation(surf, iterations=seal))
    return ndimage.binary_erosion(filled, iterations=seal, border_value=0) | surf, lo


def largest(mask):
    lab, n = ndimage.label(mask)
    if n <= 1:
        return mask
    return lab == (np.argmax(np.bincount(lab.ravel())[1:]) + 1)


def rebuild(occ, lo, pitch, source=None, above=None, reach=None):
    """Marching cubes over the occupancy. With `source`, every vertex within two voxels of the
    original surface (and higher than `above`) is moved onto it, which brings back detail the
    voxels blurred: plate seams, pits, the rims of the eyes. `reach` caps how far a vertex may
    move (a despiked shell: no pulling the stubs back out)."""
    vol = ndimage.gaussian_filter(occ.astype(np.float32), 0.6)
    v, f, _, _ = measure.marching_cubes(np.pad(vol, 1), 0.5)
    v = (v - 1) * pitch + lo + 0.5 * pitch
    m = trimesh.Trimesh(v, f[:, ::-1], process=True)
    smoothing.filter_taubin(m, lamb=0.5, nu=-0.53, iterations=4)
    if source is not None:
        # move along the normal only, by the height of the nearest original surface point:
        # depth comes back (seams, pits) and no two vertices can land on one point
        pts = source.sample(max(len(source.faces) * 4, len(m.vertices) * 8))
        dist, idx = cKDTree(pts).query(m.vertices)
        snap = dist < 2 * pitch
        if above is not None:
            snap &= m.vertices[:, 2] > above + pitch
        n = m.vertex_normals
        h = np.einsum("ij,ij->i", pts[idx] - m.vertices, n)
        if reach is not None:
            h = np.clip(h, -reach, reach)
        v = m.vertices.copy()
        v[snap] += n[snap] * h[snap, None]
        m = trimesh.Trimesh(v, m.faces, process=True)
        smoothing.filter_taubin(m, lamb=0.5, nu=-0.53, iterations=2)
        print(f"snapped {snap.mean():.0%} of the rebuilt surface back onto the original")
    return m


def decimate(m, faces):
    if len(m.faces) <= faces:
        return m
    import fast_simplification
    v, f = fast_simplification.simplify(m.vertices.astype(np.float32), m.faces.astype(np.int32),
                                        target_reduction=1.0 - faces / len(m.faces))
    return trimesh.Trimesh(v, f, process=True)


# ------------------------------------------------------------------------------------ shell
def shell(a):
    m = load(a.src)
    m = max(m.split(only_watertight=False), key=lambda p: len(p.faces))
    m = to_creature(m, a.head)
    occ, lo = voxels(m, a.pitch)
    inside = ndimage.distance_transform_edt(occ) * a.pitch
    opened = largest(ndimage.distance_transform_edt(~(inside > a.radius)) * a.pitch <= a.radius)
    near = ndimage.distance_transform_edt(~opened) * a.pitch <= a.margin
    core = occ & near | opened
    # the skirt line: in each cross-section along the body (y), the lowest voxel of its widest row
    zs = lo[2] + (np.arange(core.shape[2]) + 0.5) * a.pitch
    skirt = []
    for j in range(core.shape[1]):
        sl = core[:, j, :]
        if sl.sum() < 50:
            continue
        xx, zz = np.nonzero(sl)
        w = np.abs(xx - np.median(xx))
        skirt.append(zs[zz[w >= w.max() - 1].min()])
    floor = float(np.percentile(skirt, 25)) - a.drop
    core[:, :, zs < floor] = False
    core = ndimage.binary_fill_holes(largest(core))
    if a.despike > 0.0:
        # a second, finer opening: stubs of hair the margin kept (thinner than twice despike)
        # go, the plate rims and the hood stay
        inner = ndimage.distance_transform_edt(core) * a.pitch > a.despike
        core = largest(ndimage.distance_transform_edt(~inner) * a.pitch <= a.despike)
    out = rebuild(core, lo, a.pitch, source=m, above=floor, reach=a.despike if a.despike > 0.0 else None)
    if a.relief > 0.0:
        # deepen what the generator drew shallow: plate seams, the hood's rim, the face's lobes
        r = relief(out, 10)
        # grooves deepen fully; bumps (stubs the despike left) barely grow
        r = np.clip(np.where(r < 0, r, 0.25 * r), -3 * a.pitch, 3 * a.pitch)
        out = trimesh.Trimesh(out.vertices + out.vertex_normals * (r * a.relief)[:, None], out.faces, process=True)
        smoothing.filter_taubin(out, lamb=0.5, nu=-0.53, iterations=1)
    out = ground(decimate(out, a.faces))
    out.export(a.dst)
    d = out.extents
    print(f"{a.dst}: {len(out.faces)} faces, watertight {out.is_watertight}, "
          f"length {d[1]:.3f} width {d[0]:.3f} height {d[2]:.3f}")


# ------------------------------------------------------------------------------------ mound
def relief(m, iterations):
    """How far each vertex stands out of the surface smoothed by `iterations` Taubin passes:
    positive on bumps of about that size, negative in hollows."""
    s = m.copy()
    smoothing.filter_taubin(s, lamb=0.6, nu=-0.61, iterations=iterations)
    return np.einsum("ij,ij->i", m.vertices - s.vertices, m.vertex_normals)


def components(m, mask, min_size):
    e = m.edges_unique
    nv = len(m.vertices)
    keep = mask[e[:, 0]] & mask[e[:, 1]]
    g = sp.coo_matrix((np.ones(keep.sum()), (e[keep, 0], e[keep, 1])), shape=(nv, nv))
    _, lab = cg.connected_components(g, directed=False)
    out = []
    for c in np.unique(lab[mask]):
        mem = np.nonzero((lab == c) & mask)[0]
        if len(mem) >= min_size:
            out.append(mem)
    return out


def mound(a):
    m = load(a.src)
    parts = m.split(only_watertight=False)
    main = max(parts, key=lambda p: len(p.faces))
    floor_g = main.bounds[0][1]
    keep = [p for p in parts if p is main or (len(p.faces) > 200 and p.bounds[0][1] < floor_g + a.float)]
    m = ground(decimate(to_creature(trimesh.util.concatenate(keep), None), a.faces))
    print(f"kept {len(keep)} of {len(parts)} pieces, {len(m.faces)} faces")
    z, H = m.vertices[:, 2], m.extents[2]
    small, mid, large = relief(m, 15), relief(m, 60), relief(m, 200)
    # egg tips (where the caps sit): seen from above, each egg is a dome with its cap on top, so
    # a tip is the highest point within an egg's radius in plan, high on the heap and on an
    # egg-sized bump; then one per egg, highest first
    up = np.nonzero((m.vertex_normals[:, 2] > 0.3) & (z > a.tip_height * H))[0]
    plan = cKDTree(m.vertices[up, :2])
    tips = []
    for j in np.argsort(-z[up]):
        i = up[j]
        if mid[i] <= 0 or any(np.linalg.norm(m.vertices[i, :2] - m.vertices[t, :2]) < a.egg_gap for t in tips):
            continue
        near = up[plan.query_ball_point(m.vertices[i, :2], a.egg_gap * 0.5)]
        if z[i] >= z[near].max() - 1e-6:
            tips.append(i)
    # beads: small bumps that sit in hollows; resin: the hollows and the ground skirt
    lab = np.zeros((len(m.vertices), 4))
    beads = components(m, (small > np.percentile(small, 92)) & (large < np.percentile(large, 55)) & (z < 0.85 * H), 8)
    for b in beads:
        lab[b, 2] = 1.0
    lab[((mid < np.percentile(mid, 30)) | (z < 0.06 * H)) & (lab[:, 2] == 0), 1] = 1.0
    e = m.edges_unique
    nv = len(m.vertices)
    A = sp.coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), shape=(nv, nv)).tocsr()
    A = A + A.T + sp.identity(nv, format="csr")
    deg = np.asarray(A.sum(axis=1)).ravel()
    for _ in range(a.soften):
        lab = (A @ lab) / deg[:, None]
    cols = np.clip(np.round(lab * 255), 0, 255).astype(np.uint8)
    cols[:, 3] = 255
    m.visual = trimesh.visual.ColorVisuals(m, vertex_colors=cols)
    m.export(a.dst)
    n = m.vertex_normals
    meta = {"tips": [{"at": m.vertices[i].round(4).tolist(), "normal": n[i].round(4).tolist()} for i in tips],
            "extent": m.extents.round(4).tolist()}
    Path(a.dst).with_suffix(".json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    shares = (lab > 0.5).mean(axis=0)
    print(f"{a.dst}: {len(tips)} egg tips, {len(beads)} beads; resin on {shares[1]:.0%} of vertices")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("shell", help="a generated creature -> its rigid body shell")
    s.add_argument("src")
    s.add_argument("dst")
    s.add_argument("--head", choices=("+x", "-x", "+z", "-z"), default="+x",
                   help="where the head points in the glTF (+z: at the image's viewer, from a front or 3/4 view)")
    s.add_argument("--radius", type=float, default=0.07, help="parts thinner than twice this go")
    s.add_argument("--margin", type=float, default=0.05, help="original detail kept this close to the core")
    s.add_argument("--pitch", type=float, default=0.005, help="voxel size")
    s.add_argument("--drop", type=float, default=0.03, help="floor this far under the skirt line")
    s.add_argument("--faces", type=int, default=40000)
    s.add_argument("--relief", type=float, default=0.0,
                   help="deepen the generated detail (seams, rims) by this share of its relief (0: off)")
    s.add_argument("--despike", type=float, default=0.0,
                   help="a finer second opening: stubs of hair thinner than twice this go (0: off)")
    s.set_defaults(fn=shell)
    s = sub.add_parser("mound", help="a generated nest -> labelled mound and egg tips")
    s.add_argument("src")
    s.add_argument("dst")
    s.add_argument("--faces", type=int, default=90000)
    s.add_argument("--float", type=float, default=0.06, help="pieces starting higher than this go")
    s.add_argument("--tip-height", type=float, default=0.3, help="egg tips are higher than this share of the heap")
    s.add_argument("--egg-gap", type=float, default=0.3, help="egg tips are this far apart in plan, at least")
    s.add_argument("--soften", type=int, default=2, help="label smoothing passes")
    s.set_defaults(fn=mound)
    a = p.parse_args(argv)
    a.fn(a)


if __name__ == "__main__":
    main()
