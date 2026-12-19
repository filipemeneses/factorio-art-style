"""Rope and ribbon solver: cables and ammo belts that hang, drape and twist between anchors.

The core is plain numpy, so tests run it without Blender. `bvh_collider` is the one Blender
piece: it turns the objects already built into the callable the solver pushes nodes out with.

Position-based dynamics (Mueller et al. 2007), run quasi-statically to rest:
    distance constraints at a rest length the path's length x (1 + slack) gives,
    bending as a pull toward the neighbours' midpoint (0 = limp, 1 = stiff),
    gravity, pinned ends and pinned mid-anchors, collision through a callable.
The step count is fixed, so a spec builds the same rope every time; the only randomness (a
sideways nudge for a vertical span, where gravity gives no sag direction) is seeded from
zlib.crc32, as parts._rng is.

Frames: a rotation-minimising frame (double reflection, Wang et al. 2008) carried along the rope,
then turned about the tangent toward a target: the contact surface's normal where the rope lies
on a part, straight up elsewhere (a hanging belt keeps its cartridges level). The turn is
smoothed along the rope (a twist stiffness), so the ribbon twists gradually between the two.
"""
import math
import zlib

import numpy as np

GRAVITY = (0.0, 0.0, -9.81)
UP = np.array((0.0, 0.0, 1.0))


def seed_of(key):
    """Seed for a string key: crc32, not hash(), which Python salts per process."""
    return zlib.crc32(str(key).encode())


def _norm(v, axis=-1):
    n = np.linalg.norm(v, axis=axis, keepdims=True)
    return v / np.maximum(n, 1e-12)


def _polyline_length(pts):
    return float(np.linalg.norm(np.diff(pts, axis=0), axis=1).sum())


def _resample(pts, n):
    """n + 1 points equally spaced by arc length along the polyline pts."""
    seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    s = np.concatenate(([0.0], np.cumsum(seg)))
    t = np.linspace(0.0, s[-1], n + 1)
    return np.stack([np.interp(t, s, pts[:, k]) for k in range(3)], axis=1)


class Rope:
    """A solved rope: nodes with arc length, ribbon frames, curvature and contacts.

    points (N, 3)     node positions
    s (N,)            arc length from the first node
    tangent (N, 3)    unit direction along the rope
    normal (N, 3)     ribbon face normal (up, or out of the surface it lies on)
    width (N, 3)      across the ribbon: normal x tangent (a cartridge's axis)
    curvature (N,)    |dT/ds| in 1/m
    bend (N,)         dT/ds . normal: > 0 where the ribbon curls toward its face (that face is
                      the concave, creased side), < 0 where it bends over something
    contact (N,)      True where the node rests on a collider
    pinned (N,)       True for anchored nodes
    anchor_nodes      node index of each path anchor
    rest_length       the length the rope was solved at
    """

    def __init__(self, points, pinned, anchor_nodes, contact, contact_normal, rest_length, up=UP,
                 twist=0.0, twist_length=0.08, start_normal=None):
        self.points = points
        self.pinned = pinned
        self.anchor_nodes = anchor_nodes
        self.contact = contact
        self.contact_normal = contact_normal
        self.rest_length = rest_length
        seg = np.linalg.norm(np.diff(points, axis=0), axis=1)
        self.s = np.concatenate(([0.0], np.cumsum(seg)))
        self.length = float(self.s[-1])
        self.tangent = _tangents(points)
        self.normal = _ribbon_normals(points, self.tangent, self.s, contact, contact_normal, up, twist,
                                      twist_length, start_normal)
        self.width = _norm(np.cross(self.normal, self.tangent))
        self.curvature, self.bend = _curvature(self.tangent, self.normal, self.s)

    def sample(self, s):
        """Position and frame (point, tangent, normal, width) at arc lengths s (array)."""
        s = np.clip(np.asarray(s, float), 0.0, self.length)
        i = np.clip(np.searchsorted(self.s, s, side="right") - 1, 0, len(self.s) - 2)
        f = ((s - self.s[i]) / np.maximum(self.s[i + 1] - self.s[i], 1e-12))[:, None]
        p = self.points[i] * (1 - f) + self.points[i + 1] * f
        t = _norm(self.tangent[i] * (1 - f) + self.tangent[i + 1] * f)
        n = self.normal[i] * (1 - f) + self.normal[i + 1] * f
        n = _norm(n - (n * t).sum(1, keepdims=True) * t)
        return p, t, n, _norm(np.cross(n, t))

    def smooth(self, sub=3):
        """Centripetal Catmull-Rom through the nodes, sub points a span: a smooth drawn path."""
        P = self.points
        if len(P) < 3 or sub <= 1:
            return P.copy()
        ext = np.vstack([2 * P[0] - P[1], P, 2 * P[-1] - P[-2]])
        out = [P[0]]
        for i in range(1, len(ext) - 2):
            p0, p1, p2, p3 = ext[i - 1], ext[i], ext[i + 1], ext[i + 2]
            t0 = 0.0
            t1 = t0 + max(np.linalg.norm(p1 - p0), 1e-9) ** 0.5
            t2 = t1 + max(np.linalg.norm(p2 - p1), 1e-9) ** 0.5
            t3 = t2 + max(np.linalg.norm(p3 - p2), 1e-9) ** 0.5
            for k in range(1, sub + 1):
                t = t1 + (t2 - t1) * k / sub
                a1 = (t1 - t) / (t1 - t0) * p0 + (t - t0) / (t1 - t0) * p1
                a2 = (t2 - t) / (t2 - t1) * p1 + (t - t1) / (t2 - t1) * p2
                a3 = (t3 - t) / (t3 - t2) * p2 + (t - t2) / (t3 - t2) * p3
                b1 = (t2 - t) / (t2 - t0) * a1 + (t - t0) / (t2 - t0) * a2
                b2 = (t3 - t) / (t3 - t1) * a2 + (t - t1) / (t3 - t1) * a3
                out.append((t2 - t) / (t2 - t1) * b1 + (t - t1) / (t2 - t1) * b2)
        return np.array(out)

    def strain(self):
        """Largest relative stretch or squash of a segment against its rest length."""
        return float(np.abs(np.diff(self.s) / self._rest_seg - 1).max())


def _tangents(P):
    T = np.empty_like(P)
    T[1:-1] = P[2:] - P[:-2]
    T[0] = P[1] - P[0]
    T[-1] = P[-1] - P[-2]
    return _norm(T)


def _rmf(P, T, r0):
    """Rotation-minimising frame normals by double reflection."""
    R = np.empty_like(P)
    R[0] = r0
    for i in range(len(P) - 1):
        v1 = P[i + 1] - P[i]
        c1 = v1 @ v1
        if c1 < 1e-18:
            R[i + 1] = R[i]
            continue
        rL = R[i] - (2 / c1) * (v1 @ R[i]) * v1
        tL = T[i] - (2 / c1) * (v1 @ T[i]) * v1
        v2 = T[i + 1] - tL
        c2 = v2 @ v2
        R[i + 1] = rL if c2 < 1e-18 else rL - (2 / c2) * (v2 @ rL) * v2
    return _norm(R - (R * T).sum(1, keepdims=True) * T)


def _ribbon_normals(P, T, s, contact, contact_normal, up, twist, twist_length, start_normal):
    up = _norm(np.asarray(up, float))
    target = np.where(contact[:, None], contact_normal, up[None, :])
    target = target - (target * T).sum(1, keepdims=True) * T
    w = np.linalg.norm(target, axis=1) * np.where(contact, 3.0, 1.0)
    target = _norm(target)
    # start the transported frame on the first node's target (or the given start normal)
    r0 = np.asarray(start_normal, float) if start_normal is not None else target[int(np.argmax(w > 0.2))]
    r0 = r0 - (r0 @ T[0]) * T[0]
    if np.linalg.norm(r0) < 1e-6:                    # tangent along up: any perpendicular will do
        r0 = np.cross(T[0], (1.0, 0.0, 0.0) if abs(T[0][0]) < 0.9 else (0.0, 1.0, 0.0))
    R = _rmf(P, T, _norm(r0))
    B = np.cross(T, R)
    phi_t = np.unwrap(np.arctan2((target * B).sum(1), (target * R).sum(1)))
    # minimise sum w ds (phi - phi_t)^2 + k sum (dphi)^2 / ds: a tridiagonal solve
    n = len(P)
    ds = np.maximum(np.gradient(s), 1e-6)
    k = twist_length ** 2
    A = np.diag(w * ds + 1e-6)
    seg = np.maximum(np.diff(s), 1e-6)
    for i in range(n - 1):
        c = k / seg[i]
        A[i, i] += c
        A[i + 1, i + 1] += c
        A[i, i + 1] -= c
        A[i + 1, i] -= c
    phi = np.linalg.solve(A, w * ds * phi_t)
    if twist:
        phi = phi + 2 * math.pi * twist * s / max(s[-1], 1e-9)
    N = R * np.cos(phi)[:, None] + B * np.sin(phi)[:, None]
    return _norm(N)


def _curvature(T, N, s):
    dT = np.gradient(T, s, axis=0) if len(s) > 2 else np.zeros_like(T)
    return np.linalg.norm(dT, axis=1), (dT * N).sum(1)


def solve(anchors, slack=0.05, spacing=0.025, pin="all", stiffness=0.3, collide=None, radius=0.02,
          gravity=GRAVITY, steps=80, sweeps=4, friction=0.6, twist=0.0, twist_length=0.08, up=UP,
          start_normal=None, seed=0):
    """Solve a rope through `anchors` (K x 3) to rest.

    slack      extra length over the anchors' polyline, as a fraction (0.05 = 5 % longer)
    spacing    target node spacing in metres
    pin        "all" (every anchor holds the rope, which sags between them), "ends" (the inner
               anchors only shape the first guess and the rope settles free of them), or a list
               of anchor indices to hold
    stiffness  bending stiffness 0..1
    collide    f(points (M, 3), radius) -> (points, normals, hit): pushes points out of solids
    gravity    acceleration vector (m/s^2); its direction is the sag direction
    """
    A = np.asarray(anchors, float)
    if A.ndim != 2 or A.shape[1] != 3 or len(A) < 2:
        raise ValueError("a rope needs at least two [x, y, z] anchors")
    K = len(A)
    if pin == "all":
        held = list(range(K))
    elif pin == "ends":
        held = [0, K - 1]
    else:
        held = sorted({0, K - 1, *(int(i) % K for i in pin)})
    g = np.asarray(gravity, float)
    gdir = _norm(g) if np.linalg.norm(g) > 0 else -UP
    rng = np.random.default_rng(seed)

    # first guess: each held span resampled by arc length, sagged into a parabola of its rest length
    pts, pinned, anchor_nodes, rest = [A[0]], [True], [0], []
    for a, b in zip(held, held[1:]):
        guide = A[a:b + 1]
        P = _polyline_length(guide)
        L = P * (1 + max(slack, 0.0))
        n = max(2, int(math.ceil(L / spacing)))
        seg = _resample(guide, n)
        chord = seg[-1] - seg[0]
        c = np.linalg.norm(chord)
        dirs = _norm(np.gradient(seg, axis=0))
        sag = gdir[None, :] - (dirs @ gdir)[:, None] * dirs
        if np.linalg.norm(sag, axis=1).max() < 0.2:     # a vertical span: nudge it sideways
            side = rng.normal(size=3)
            sag = side - (dirs @ side)[:, None] * dirs
        sag = _norm(sag)
        h = math.sqrt(max(3 * P * (L - P) / 8, 0.0)) if c > 1e-6 else 0.0
        t = np.linspace(0, 1, n + 1)[:, None]
        seg = seg + sag * h * 4 * t * (1 - t)
        first = len(pts) - 1
        pts.extend(seg[1:])
        pinned.extend([False] * (n - 1) + [True])
        rest.extend([L / n] * n)
        for k in range(a + 1, b + 1):                   # inner guides of the span: nearest node
            if k == b:
                anchor_nodes.append(len(pts) - 1)
            else:
                anchor_nodes.append(first + int(round(_polyline_length(A[a:k + 1]) / max(P, 1e-9) * n)))
    x = np.array(pts)
    pinned = np.array(pinned)
    rest = np.array(rest)
    w = np.where(pinned, 0.0, 1.0)
    fixed = x[pinned].copy()
    N = len(x)
    inner = np.arange(1, N - 1)
    # bending: each triplet's middle node toward its neighbours' midpoint, the correction shared by
    # inverse mass, so a held node turns its neighbours instead of kinking. Three sets of triplets
    # that share no node, so each set updates at once.
    bend_sets = [inner[inner % 3 == k] for k in range(3)]
    k_bend = float(np.clip(stiffness, 0.0, 1.0))
    bend_passes = 1 + int(round(4 * k_bend))            # a stiff belt settles its bends in step
    free = ~pinned
    j = np.arange(N - 1)

    def lengths(x):
        """Fast projection (Goldenthal et al. 2007) of the distance constraints: a few Newton steps
        on all of them at once. J W J^T is tridiagonal for a chain, so each step is one small solve
        and the lengths come out exact, where local Gauss-Seidel sweeps leave a long chain stretched
        under its own weight."""
        for _ in range(3):
            d = x[1:] - x[:-1]
            L = np.linalg.norm(d, axis=1)
            n = d / np.maximum(L, 1e-12)[:, None]
            C = L - rest
            if np.abs(C).max() < 1e-7:
                break
            M = np.zeros((N - 1, N - 1))
            M[j, j] = w[:-1] + w[1:] + 1e-12
            off = -w[1:-1] * (n[:-1] * n[1:]).sum(1)
            M[j[:-1], j[:-1] + 1] = off
            M[j[:-1] + 1, j[:-1]] = off
            lam = np.linalg.solve(M, -C)
            f = n * lam[:, None]                    # Jt lambda: node i gets f[i-1] - f[i]
            dx = np.zeros_like(x)
            dx[1:] += f
            dx[:-1] -= f
            x = x + w[:, None] * dx
        return x

    dt = 1 / 60
    damp = 0.6
    v = np.zeros_like(x)
    contact = np.zeros(N, bool)
    cnorm = np.tile(-gdir, (N, 1))

    def push(x):
        if collide is None:
            return x
        q, nrm, hit = collide(x[free], radius)
        x[free] = q
        idx = np.flatnonzero(free)[hit]
        contact[idx] = True
        cnorm[idx] = np.asarray(nrm)[hit]
        return x

    def project(x, bend=True):
        for idx in (bend_sets * bend_passes if bend and k_bend > 0 else ()):
            C = x[idx] - (x[idx - 1] + x[idx + 1]) / 2
            ws = w[idx] + (w[idx - 1] + w[idx + 1]) / 4
            ok = ws > 0
            idx, d = idx[ok], (k_bend * C[ok] / ws[ok][:, None])
            x[idx] -= w[idx][:, None] * d
            x[idx - 1] += w[idx - 1][:, None] * d / 2
            x[idx + 1] += w[idx + 1][:, None] * d / 2
        x = push(x)
        x = lengths(x)
        x[pinned] = fixed
        return x

    for step in range(steps):
        x_prev = x.copy()
        x += (v * dt * damp + g * dt * dt) * w[:, None]
        contact[:] = False
        for _ in range(sweeps):
            x = project(x)
        v = (x - x_prev) / dt
        v[contact] *= 1 - friction
    for _ in range(sweeps):                       # settle without bending, ending on the colliders
        x = project(x, bend=False)
    x = push(x)
    x[pinned] = fixed
    if collide is not None:                       # contacts as the rope finally lies
        q, nrm, hit = collide(x[free].copy(), radius * 1.15)
        contact = np.zeros(N, bool)
        contact[np.flatnonzero(free)[hit]] = True
        cnorm = np.tile(-gdir, (N, 1))
        cnorm[np.flatnonzero(free)[hit]] = np.asarray(nrm)[hit]
    rope = Rope(x, pinned, anchor_nodes, contact, cnorm, float(rest.sum()), up=-gdir if up is None else up,
                twist=twist, twist_length=twist_length, start_normal=start_normal)
    rope._rest_seg = rest
    return rope


# ---------------------------------------------------------------------------------------------
# Colliders: f(points (M, 3), radius) -> (pushed points, outward normals, hit mask)
# ---------------------------------------------------------------------------------------------
def sphere_collider(center, r):
    c = np.asarray(center, float)

    def f(P, radius):
        d = P - c
        L = np.linalg.norm(d, axis=1)
        n = _norm(d)
        hit = L < r + radius
        P = P.copy()
        P[hit] = c + n[hit] * (r + radius)
        return P, n, hit
    return f


def plane_collider(z=0.0):
    def f(P, radius):
        hit = P[:, 2] < z + radius
        P = P.copy()
        P[hit, 2] = z + radius
        return P, np.tile(UP, (len(P), 1)), hit
    return f


def union(*colliders):
    def f(P, radius):
        P = P.copy()
        n = np.tile(UP, (len(P), 1))
        hit = np.zeros(len(P), bool)
        for c in colliders:
            P, ni, hi = c(P, radius)
            n[hi] = ni[hi]
            hit |= hi
        return P, n, hit
    return f


def bvh_collider(objects, exclude_inside=None):
    """A collider over Blender objects (meshes and curves, in world space), or None if they hold
    no faces. Normals are recalculated per object, so a lathed mesh with inward faces still pushes
    out. A point is inside when it lies behind the nearest face."""
    import bmesh
    import bpy
    from mathutils.bvhtree import BVHTree

    dg = bpy.context.evaluated_depsgraph_get()
    bm = bmesh.new()
    for o in objects:
        if o.type not in ("MESH", "CURVE"):
            continue
        ev = o.evaluated_get(dg)
        try:
            me = ev.to_mesh()
        except RuntimeError:
            continue
        if me is None or not me.polygons:
            ev.to_mesh_clear()
            continue
        part = bmesh.new()
        part.from_mesh(me)
        part.transform(o.matrix_world)
        bmesh.ops.recalc_face_normals(part, faces=part.faces)
        tmp = bpy.data.meshes.new("_rope_tmp")
        part.to_mesh(tmp)
        part.free()
        bm.from_mesh(tmp)
        bpy.data.meshes.remove(tmp)
        ev.to_mesh_clear()
    if not bm.faces:
        bm.free()
        return None
    tree = BVHTree.FromBMesh(bm)
    bm.free()

    def f(P, radius):
        P = np.array(P, float)
        n = np.tile(UP, (len(P), 1))
        hit = np.zeros(len(P), bool)
        for i, p in enumerate(P):
            loc, nrm, _, dist = tree.find_nearest(p.tolist(), radius * 4 + 0.5)
            if loc is None:
                continue
            loc, nrm = np.array(loc), np.array(nrm)
            inside = (p - loc) @ nrm < 0
            if inside or dist < radius:
                P[i] = loc + nrm * radius
                n[i] = nrm
                hit[i] = True
        return P, n, hit
    return f
