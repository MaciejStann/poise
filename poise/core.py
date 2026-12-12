"""Math for Poise: no bpy here, only numpy and mathutils, so it can be tested on its own.

Points are (N, 3) float arrays in world space. A plane is (n, d): unit normal n and offset d,
the points p with n.p = d.
"""
import numpy as np
from mathutils import Matrix
from mathutils.kdtree import KDTree

TRIM = 0.7  # share of best matches kept: a scan with a missing side still finds its mirror


def sample(points, count, seed=0):
    if len(points) <= count:
        return points
    rng = np.random.default_rng(seed)
    return points[rng.choice(len(points), count, replace=False)]


def diagonal(points):
    return float(np.linalg.norm(points.max(0) - points.min(0))) or 1.0


def pca(points):
    """(centre, axes): axes are rows, largest spread first."""
    c = points.mean(0)
    w, v = np.linalg.eigh(np.cov((points - c).T))
    order = np.argsort(w)[::-1]
    return c, v[:, order].T


def fit_plane(points):
    """Best plane through the points: normal = direction of least spread."""
    c, axes = pca(points)
    n = axes[2] / np.linalg.norm(axes[2])
    return n, float(n @ c)


def build_tree(points):
    kd = KDTree(len(points))
    for i, p in enumerate(points):
        kd.insert(p, i)
    kd.balance()
    return kd


def reflect(points, n, d):
    return points - 2.0 * ((points @ n) - d)[:, None] * n[None, :]


def _matches(points, tree, ref, n, d):
    """Nearest original point for each mirrored one: (mirrored, matched, distances)."""
    mirrored = reflect(points, n, d)
    found = [tree.find(p) for p in mirrored]
    matched = np.array([f[0] for f in found])
    dist = np.array([f[2] for f in found])
    return mirrored, matched, dist


def score(points, tree, ref, n, d):
    """Trimmed mean distance between the points and their mirror image (lower = more symmetric)."""
    _m, _q, dist = _matches(points, tree, ref, n, d)
    keep = np.sort(dist)[: max(1, int(len(dist) * TRIM))]
    return float(keep.mean())


def relative_score(points, tree, ref, n, d):
    """Mirror error divided by how far the mirror moves the points. A thin plate is almost
    symmetric about its own mid-surface (the mirror only swaps top and bottom), which is not
    the plane anyone wants: there the points barely move, so the ratio stays high."""
    err = score(points, tree, ref, n, d)
    moved = np.median(np.abs(points @ n - d)) * 2.0
    return err / max(moved, 1e-12), err


def spacing(points, tree):
    """Typical distance between neighbouring sample points."""
    probe = sample(points, 300, seed=7)
    return float(np.median([tree.find_n(p, 2)[1][2] for p in probe]))


def _kabsch(a, b):
    """Rotation r and shift t with r @ a_i + t closest to b_i."""
    ca, cb = a.mean(0), b.mean(0)
    u, _s, vt = np.linalg.svd((a - ca).T @ (b - cb))
    flip = np.sign(np.linalg.det(vt.T @ u.T)) or 1.0
    r = vt.T @ np.diag([1.0, 1.0, flip]) @ u.T
    return r, cb - r @ ca


def refine(points, tree, ref, n, d, steps=25, floor=0.0):
    """Trimmed ICP between the scan and its mirror image: the mirrored copy is moved rigidly
    until it lies on the scan; mirroring + that move is a reflection about the true plane.
    The worst matches are left out, so a missing side or loose bits do not pull the plane."""
    n = n / np.linalg.norm(n)
    h = np.eye(3) - 2.0 * np.outer(n, n)
    lin, shift = h, 2.0 * d * n  # current map: x -> lin @ x + shift (a reflection)
    moved = points @ lin.T + shift
    for _ in range(steps):
        found = [tree.find(p) for p in moved]
        q = np.array([f[0] for f in found])
        dist = np.array([f[2] for f in found])
        # leave out the worst matches (a missing side), but never ones closer than 'floor':
        # on flat parts only the outline and the holes show a small turn of the plane
        cut = max(np.sort(dist)[max(0, int(len(dist) * TRIM) - 1)], floor)
        sel = dist <= cut
        r, t = _kabsch(moved[sel], q[sel])
        moved = moved @ r.T + t
        lin, shift = r @ lin, r @ shift + t
        if np.abs(r - np.eye(3)).max() < 1e-8 and np.abs(t).max() < 1e-9 * diagonal(points):
            break
    # nearest pure reflection to the map found: normal = direction it flips
    w, v = np.linalg.eigh((lin + lin.T) * 0.5)
    n = v[:, np.argmin(w)]
    n /= np.linalg.norm(n)
    return n, float(shift @ n) * 0.5


def _sphere(count):
    """Directions spread over a half sphere (a plane and its flip are the same plane)."""
    i = np.arange(count) + 0.5
    z = i / count  # 0..1: upper half
    phi = np.pi * (1 + 5 ** 0.5) * i
    r = np.sqrt(1 - z * z)
    return np.stack([r * np.cos(phi), r * np.sin(phi), z], 1)


def _nelder_mead(f, x0, step, iters=80):
    pts = [np.array(x0, float)] + [np.array(x0, float) + np.eye(len(x0))[i] * step[i] for i in range(len(x0))]
    vals = [f(p) for p in pts]
    for _ in range(iters):
        order = np.argsort(vals)
        pts, vals = [pts[i] for i in order], [vals[i] for i in order]
        c = np.mean(pts[:-1], 0)
        r = c + (c - pts[-1]); fr = f(r)
        if fr < vals[0]:
            e = c + 2 * (c - pts[-1]); fe = f(e)
            pts[-1], vals[-1] = (e, fe) if fe < fr else (r, fr)
        elif fr < vals[-2]:
            pts[-1], vals[-1] = r, fr
        else:
            k = c + 0.5 * (pts[-1] - c); fk = f(k)
            if fk < vals[-1]:
                pts[-1], vals[-1] = k, fk
            else:
                pts = [pts[0] + 0.5 * (p - pts[0]) for p in pts]
                vals = [vals[0]] + [f(p) for p in pts[1:]]
    i = int(np.argmin(vals))
    return pts[i]


def polish(points, tree, n, d, cap):
    """Last fine-tuning: maximise how much of the scan its mirror image covers (distances capped,
    so the outline and holes of a flat part steer the plane and a missing side does not)."""
    u = np.cross(n, [1.0, 0.0, 0.0] if abs(n[0]) < 0.9 else [0.0, 1.0, 0.0])
    u /= np.linalg.norm(u)
    v = np.cross(n, u)

    def plane(x):
        m = n + x[0] * u + x[1] * v
        m /= np.linalg.norm(m)
        return m, d + x[2]

    def cost(x):
        m, e = plane(x)
        _a, _b, dist = _matches(points, tree, None, m, e)
        return float(np.minimum(dist, cap).mean())

    x = _nelder_mead(cost, [0.0, 0.0, 0.0], [0.004, 0.004, cap * 0.5])
    return plane(x)


def judge(points, tree, n, d, tau):
    """(share of points whose mirror image lands on the scan, how far the mirror moves points).
    Share of matches - not a mean distance - tells the real mirror from a plane that only folds a
    flat part onto itself: there most points still overlap, but the outline and holes do not."""
    _m, _q, dist = _matches(points, tree, None, n, d)
    return float((dist < tau).mean()), float(np.median(np.abs(points @ n - d)) * 2.0)


def clean_points(points, ignore_floor=True, seed=11, keep=30000):
    """Leave out what is not the object: stray specks (loose bits of a scan) and, if asked, the floor
    or turntable it was scanned on. Works on a sample of 'keep' points (the search samples anyway).
    Returns (points, notes)."""
    notes = []
    pts = sample(points, keep, seed=seed)
    if len(pts) > 200:
        tree = build_tree(pts)
        k = min(6, len(pts) - 1)
        mean_nn = np.array([np.mean([f[2] for f in tree.find_n(p, k + 1)[1:]]) for p in pts])
        good = mean_nn <= np.median(mean_nn) * 5.0
        share = 1.0 - good.mean()
        if share > 0 and good.sum() > 50:
            pts = pts[good]
            if share >= 0.01:
                notes.append(f"{share * 100:.0f}% stray points left out")
    if ignore_floor and len(pts) > 500:
        plane = _floor_plane(pts, seed=seed)
        if plane is not None:
            n, d, tol = plane
            pts = pts[np.abs(pts @ n - d) > tol * 2.0]
            notes.append("floor left out")
    return pts, notes


def _floor_plane(points, iters=150, seed=0):
    """A big flat plane with (nearly) the whole object on one side: the floor or turntable."""
    rng = np.random.default_rng(seed)
    pts = sample(points, 4000, seed=seed)
    size = diagonal(pts)
    tol = 0.006 * size
    best = None
    for _ in range(iters):
        a, b, c = pts[rng.choice(len(pts), 3, replace=False)]
        n = np.cross(b - a, c - a)
        ln = np.linalg.norm(n)
        if ln < 1e-12:
            continue
        n /= ln
        d = float(n @ a)
        dist = pts @ n - d
        inl = np.abs(dist) < tol
        if best is None or inl.sum() > best[0]:
            best = (int(inl.sum()), n, d, dist, inl)
    if best is None:
        return None
    count, n, d, dist, inl = best
    if count < 0.15 * len(pts):
        return None
    rest = dist[~inl]
    if not len(rest):
        return None
    side = max((rest > 0).mean(), (rest < 0).mean())
    if side < 0.97:  # object on both sides: a flat face of the object, not the floor
        return None
    # the plane must span wider than a face of the object would: compare to the rest's extent
    span = np.ptp(pts[inl] - np.outer(pts[inl] @ n, n), axis=0).max()
    other = np.ptp(pts[~inl] - np.outer(pts[~inl] @ n, n), axis=0).max()
    if span < 1.05 * other:
        return None
    return n, d, tol


def symmetry_search(points, fine=10000, directions=90, offsets=7, keep=5, candidates_out=3):
    """Generator: yields progress 0..1 and returns [(n, d, error, match share)] best first: up to
    'candidates_out' different mirror planes, so a wrong first guess has alternatives."""
    fine_pts = sample(points, fine, seed=1)
    tree = build_tree(fine_pts)
    probe = sample(fine_pts, 400, seed=2)
    mid = sample(fine_pts, 2000, seed=4)
    size = diagonal(fine_pts)
    gap = spacing(fine_pts, tree)
    tau, floor = 2.5 * gap, 2.0 * gap
    cap = 0.05 * size
    _c, axes = pca(fine_pts)
    candidates = [a / np.linalg.norm(a) for a in axes] + list(_sphere(directions))
    total = len(candidates) + keep + candidates_out
    yield 0.02

    def capped(pts, n, d):
        _m, _q, dist = _matches(pts, tree, None, n, d)
        return float(np.minimum(dist, cap).mean())

    # Each direction: best of several offsets (with a missing side the middle of the scan is off
    # the mirror plane), two ICP steps to settle, then judged by how much of it mirrors onto itself.
    starts = []
    for i, n0 in enumerate(candidates):
        proj = probe @ n0
        offs = np.linspace(np.percentile(proj, 25), np.percentile(proj, 75), offsets)
        d0 = float(min(offs, key=lambda d: capped(probe, n0, float(d))))
        n, d = refine(probe, tree, fine_pts, n0, d0, steps=2, floor=floor)
        share, moved = judge(probe, tree, n, d, tau)
        if moved >= 0.05 * size:  # else it only swaps the two faces of a thin part
            starts.append((share, n, d))
        yield (i + 1) / total
    starts.sort(key=lambda t: -t[0])
    found, tried = [], []
    for _s, n0, d0 in starts:
        if len(tried) >= keep:
            break
        if _same_plane(n0, d0, tried, size):
            continue  # same plane as one already tried
        tried.append((n0, d0))
        n, d = refine(mid, tree, fine_pts, n0, d0, steps=40, floor=floor)
        n, d = refine(fine_pts, tree, fine_pts, n, d, steps=15, floor=floor)
        share, moved = judge(fine_pts, tree, n, d, tau)
        yield (len(candidates) + len(tried)) / total
        if moved < 0.05 * size or _same_plane(n, d, [(f[0], f[1]) for f in found], size):
            continue
        found.append((n, d, share))
    found.sort(key=lambda t: -t[2])
    out = []
    for j, (n, d, share) in enumerate(found[:candidates_out]):
        if share > 0 and j == 0:  # the best gets the fine polish; the others are alternatives
            n, d = polish(sample(fine_pts, 4000, seed=5), tree, n, d, 3.0 * gap)
            share = judge(fine_pts, tree, n, d, tau)[0]
        out.append((n, d, score(fine_pts, tree, fine_pts, n, d), share))
        yield (len(candidates) + keep + j + 1) / total
    if not out:  # nothing but a thin flat part: fall back to the best start
        _s, n, d = starts[0] if starts else (0, candidates[0], 0.0)
        out = [(n, d, score(fine_pts, tree, fine_pts, n, d), 0.0)]
    out.sort(key=lambda t: -t[3])
    yield 1.0
    return out


def _same_plane(n0, d0, planes, size):
    return any(abs(n0 @ m) > 0.98 and abs(d0 - e * np.sign(n0 @ m)) < 0.03 * size for m, e in planes)


def run(gen):
    """Run a search generator to the end; its return value."""
    while True:
        try:
            next(gen)
        except StopIteration as stop:
            return stop.value


def find_symmetry(points, **kw):
    """Mirror plane of the shape: (n, d, error). error: mean distance between the scan and
    its mirror image, in the same units as the points."""
    return run(symmetry_search(points, **kw))[0][:3]


def symmetry_map(points, voxel):
    """Per point, how well its mirror across X = 0 lands on the shape: 0 on it (within a cell),
    1 within two cells, 2 within three, 3 off (cells of size 'voxel'). Vectorised: fine for
    millions of vertices."""
    def keys(cells):
        cells = cells.astype(np.int64) + (1 << 20)
        return (cells[:, 0] << 42) | (cells[:, 1] << 21) | cells[:, 2]
    cells = np.floor(points / voxel).astype(np.int64)
    occ = np.unique(keys(cells))
    mirrored = cells.copy()
    mirrored[:, 0] = np.floor(-points[:, 0] / voxel).astype(np.int64)
    level = np.full(len(points), 3, np.int8)
    for lv, ring in ((2, 3), (1, 2), (0, 1)):  # one cell of slack: scan noise is not asymmetry
        r = range(-ring, ring + 1)
        grown = np.unique(np.concatenate([occ + ((dx << 42) + (dy << 21) + dz)
                                          for dx in r for dy in r for dz in r])) if ring else occ
        hit = np.isin(keys(mirrored), grown, assume_unique=False)
        level[hit] = lv
    return level


def refine_near(points, n, d, fine=30000):
    """Fine-tune a plane that is already close (picked by hand, or after the automatic search)
    on more points: (n, d, error)."""
    pts = sample(points, fine, seed=6)
    tree = build_tree(pts)
    gap = spacing(pts, tree)
    n, d = refine(sample(pts, 6000, seed=8), tree, pts, np.asarray(n, float), float(d), steps=30, floor=2.0 * gap)
    n, d = polish(sample(pts, 8000, seed=9), tree, n, d, 3.0 * gap)
    return n, d, score(pts, tree, pts, n, d)


# ---------------------------------------------------------------------------
# Building the transform
# ---------------------------------------------------------------------------

def _unit(v):
    v = np.asarray(v, float)
    length = np.linalg.norm(v)
    return v / length if length > 1e-12 else v


def basis_to_world(x_axis, z_hint):
    """Rotation (3x3) that turns x_axis into +X and the part of z_hint across it into +Z."""
    x = _unit(x_axis)
    z = np.asarray(z_hint, float) - (np.asarray(z_hint, float) @ x) * x
    if np.linalg.norm(z) < 1e-6:  # hint along the mirror normal: take any perpendicular
        z = np.cross(x, [0.0, 1.0, 0.0] if abs(x[1]) < 0.9 else [1.0, 0.0, 0.0])
    z = _unit(z)
    y = np.cross(z, x)
    return np.stack([x, y, z])  # rows: new axes in old space -> new = R @ old


def to_matrix(rot3, offset=(0.0, 0.0, 0.0)):
    m = Matrix.Identity(4)
    for i in range(3):
        for j in range(3):
            m[i][j] = float(rot3[i][j])
        m[i][3] = float(offset[i])
    return m


def mirror_to_x(n, d, up_hint=(0.0, 0.0, 1.0)):
    """World matrix that puts the plane (n, d) on X = 0, keeping 'up' as close to Z as it can."""
    r = basis_to_world(n, up_hint)
    return to_matrix(r, (-d, 0.0, 0.0))  # n.p = d  ->  x = d  ->  shift by -d


def rotate_normal_to(normal, target, keep_axis=None):
    """Rotation (4x4) taking 'normal' to 'target'. keep_axis: turn only around this axis
    (so the mirror plane on X = 0 stays where it is)."""
    a, b = _unit(normal), _unit(target)
    if keep_axis is not None:
        k = _unit(keep_axis)
        a = _unit(a - (a @ k) * k)
        b = _unit(b - (b @ k) * k)
        angle = np.arctan2(np.cross(a, b) @ k, a @ b)
        return Matrix.Rotation(float(angle), 4, tuple(k))
    axis = np.cross(a, b)
    s, c = np.linalg.norm(axis), float(a @ b)
    if s < 1e-9:
        if c > 0:
            return Matrix.Identity(4)
        perp = np.cross(a, [1.0, 0.0, 0.0] if abs(a[0]) < 0.9 else [0.0, 1.0, 0.0])
        return Matrix.Rotation(np.pi, 4, tuple(_unit(perp)))
    return Matrix.Rotation(float(np.arctan2(s, c)), 4, tuple(axis / s))


def apply_matrix(points, m):
    a = np.array(m, float)
    return points @ a[:3, :3].T + a[:3, 3]


def pca_matrix(points, longest="Y"):
    """Line the shape's own axes up with the world: longest along 'longest', flattest along Z
    (or along Y when longest is Z)."""
    c, axes = pca(points)
    long_, mid, short = axes
    if longest == "X":
        rows = [long_, np.cross(short, long_), short]
    elif longest == "Z":
        rows = [mid, np.cross(long_, mid), long_]
    else:  # Y
        rows = [np.cross(long_, short), long_, short]
    r = np.stack([_unit(v) for v in rows])
    if np.linalg.det(r) < 0:
        r[0] = -r[0]
    t = -(r @ c)
    return to_matrix(r, t)
