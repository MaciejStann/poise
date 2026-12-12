"""Poise on synthetic scans: Suzanne turned, moved, with a missing piece and noise."""
import math, os, sys, time
_T = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(_T))
import bpy  # noqa
import numpy as np
from mathutils import Euler, Matrix, Vector
bpy.ops.wm.read_factory_settings(use_empty=True)
import poise
poise.register()
from poise import core, ops
C = bpy.context; S = C.scene.poise
FAIL = []
def ok(c, m):
    print(("  PASS " if c else "  FAIL ") + m)
    if not c: FAIL.append(m)

def select_only(o):
    for x in C.view_layer.objects: x.select_set(x == o)
    C.view_layer.objects.active = o

def mirror_error(o):
    """Mean distance from each vertex mirrored across X = 0 to the nearest vertex (world)."""
    pts = ops.world_points([o])
    tree = core.build_tree(pts)
    m = pts * np.array([-1.0, 1, 1])
    d = np.array([tree.find(p)[2] for p in core.sample(m, 3000)])
    return float(np.sort(d)[: int(len(d) * 0.7)].mean())

def scan(name, rot, loc, cut=None, noise=0.0, subdiv=2):
    bpy.ops.mesh.primitive_monkey_add()
    o = C.active_object; o.name = name
    mod = o.modifiers.new("s", "SUBSURF"); mod.levels = subdiv
    bpy.ops.object.modifier_apply(modifier="s")
    me = o.data
    if cut is not None:  # a missing patch on one side, as in a real scan
        import bmesh
        bm = bmesh.new(); bm.from_mesh(me)
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.x > cut[0] and v.co.z > cut[1]], context="VERTS")
        bm.to_mesh(me); bm.free()
    if noise:
        rng = np.random.default_rng(5)
        for v in me.vertices:
            v.co += Vector(rng.normal(0, noise, 3))
    o.matrix_world = Matrix.Translation(loc) @ Euler(rot).to_matrix().to_4x4()
    return o

print("== Auto mirror on a turned, moved scan with a missing patch and noise")
o = scan("Head", (0.7, -0.4, 2.1), (3, -2, 1.5), cut=(0.3, 0.1), noise=0.004)
before = mirror_error(o)
select_only(o)
t = time.time()
bpy.ops.poise.auto_mirror()
took = time.time() - t
after = mirror_error(o)
ok(after < 0.01 and after < before / 5, f"symmetric across X = 0: {before:.3f} -> {after:.4f} ({took:.1f} s)")
ok(S.last_error > 0 and S.last_error_rel < 0.01, f"error shown: {S.last_error_rel * 100:.2f}%")
ok(o.matrix_world == Matrix.Identity(4), "baked into the mesh: object transform clean")
z = np.array([v.co.z for v in o.data.vertices]); y = np.array([v.co.y for v in o.data.vertices])
ok(abs(z.min()) < 1e-4 and abs(y.min() + y.max()) < 1e-4, "stands on Z = 0, centred on Y")

print("== Thin part with holes and stickers (a dash cover): not its own mid-surface")
import bmesh
def plate(asym=True, noise=0.0005):
    bm=bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=300, y_segments=300, size=0.15)
    def inside(x,y):
        # symmetric outline: rounded bottom, wings at top, holes
        if y < -0.02 and x*x/0.11**2 + (y+0.02)**2/0.13**2 > 1: return False
        if y >= -0.02 and abs(x) > 0.08 + (0.06 if 0.05 < y < 0.09 else 0): return False
        if y > 0.12: return False
        for hx,hy,r in [(0.055,-0.03,0.015),(-0.055,-0.03,0.015),(0,-0.11,0.015),(0,0.02,0.03)]:
            if (x-hx)**2+(y-hy)**2 < r*r: return False
        if -0.03<x<0.03 and -0.02<y<0.04: return False
        return True
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if not inside(*f.calc_center_median().xy)], context="FACES")
    bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=0.004)
    # rim
    if asym:  # stickers / damage on one side
        for v in bm.verts:
            if 0.02 < v.co.x < 0.06 and -0.08 < v.co.y < -0.06 and v.co.z > 0: v.co.z += 0.003
            if -0.07 < v.co.x < -0.04 and 0.0 < v.co.y < 0.03 and v.co.z > 0: v.co.z += 0.002
    rng=np.random.default_rng(2)
    for v in bm.verts: v.co += Vector(rng.normal(0,noise,3))
    me=bpy.data.meshes.new("p"); bm.to_mesh(me); o=bpy.data.objects.new("Plate",me); C.scene.collection.objects.link(o)
    return o
p = plate(); C.view_layer.update()
M = Matrix.Translation((0.02, -0.01, 0.05)) @ Euler((0.3, 0.2, 0.4)).to_matrix().to_4x4()
p.matrix_world = M
tn = np.array(M)[:3, :3] @ [1, 0, 0]
select_only(p); t = time.time(); bpy.ops.poise.auto_mirror(); took = time.time() - t
# after baking, the true mirror normal (tn, turned by what was applied) must be X
pts_loc = np.array([v.co for v in p.data.vertices])
err = mirror_error(p)
ok(err < 0.0015, f"mirror on X = 0 (error {err * 1000:.2f} mm, {took:.1f} s)")
bpy.ops.poise.refine_mirror()
ok(mirror_error(p) < 0.0015 and S.last_error >= 0, f"refine keeps it ({mirror_error(p) * 1000:.2f} mm)")
xs = np.array([v.co.x for v in p.data.vertices])
ok(np.ptp(xs) > 0.1, "the plate lies across X, not flat on it (mid-surface rejected)")

print("== Not baked: only the object moves")
o2 = scan("Head2", (0.2, 0.3, -1.0), (1, 1, 1), subdiv=1)
S.bake = False
first = o2.data.vertices[0].co.copy()
select_only(o2); bpy.ops.poise.auto_mirror()
ok(o2.data.vertices[0].co == first and o2.matrix_world != Matrix.Identity(4) and mirror_error(o2) < 0.01,
   "mesh untouched, transform aligned")
S.bake = True

print("== Floor from selection (a car part's mounting face)")
bpy.ops.mesh.primitive_cube_add(size=2)
c = C.active_object; c.scale = (2, 1, 0.3); bpy.ops.object.transform_apply(scale=True)
c.matrix_world = Matrix.Translation((0, 0, 4)) @ Euler((0.5, 0.2, 0.9)).to_matrix().to_4x4()
select_only(c)
bpy.ops.object.mode_set(mode="EDIT")
import bmesh
bm = bmesh.from_edit_mesh(c.data)
for v in bm.verts: v.select = v.co.z < 0
bmesh.update_edit_mesh(c.data)
bpy.ops.poise.floor_from_selection(keep_mirror=False)
bpy.ops.object.mode_set(mode="OBJECT")
zs = sorted(v.co.z for v in c.data.vertices)
ok(max(zs[:4]) < 1e-4 and min(zs[:4]) > -1e-4 and min(zs[4:]) > 0.5, f"bottom face flat on Z = 0 ({zs[0]:.5f}..{zs[3]:.5f})")

print("== Principal axes (one-sided part)")
bpy.ops.mesh.primitive_cube_add(size=2)
b = C.active_object; b.scale = (0.3, 3, 0.1); bpy.ops.object.transform_apply(scale=True)
b.matrix_world = Euler((1.0, 0.4, -0.7)).to_matrix().to_4x4()
select_only(b); S.longest = "Y"
bpy.ops.poise.principal_axes()
d = np.array([v.co for v in b.data.vertices]); ext = d.max(0) - d.min(0)
ok(ext[1] > 5.9 and ext[2] < 0.25 and abs(ext[0] - 0.6) < 0.01, f"length on Y, thin on Z: {ext.round(3)}")

print("== Turn, real size")
select_only(b); bpy.ops.poise.turn(axis="Z", angle=math.pi)
d2 = np.array([v.co for v in b.data.vertices]); ok(abs((d2.max(0) - d2.min(0))[1] - ext[1]) < 1e-4, "turned around Z")
bpy.ops.object.mode_set(mode="EDIT")
bm = bmesh.from_edit_mesh(b.data)
vs = sorted(bm.verts, key=lambda v: v.co.y)
for v in bm.verts: v.select = False
vs[0].select = vs[-1].select = True
bmesh.update_edit_mesh(b.data)
dist = (vs[-1].co - vs[0].co).length
bpy.ops.poise.scale_by_points(distance=dist * 2)
bpy.ops.object.mode_set(mode="OBJECT")
d3 = np.array([v.co for v in b.data.vertices])
ok(abs((d3.max(0) - d3.min(0))[1] - 2 * ext[1]) < 1e-3, "scaled to the real distance")

print("== Preview")
select_only(o); bpy.ops.poise.preview()
p = bpy.data.objects.get(ops.PREVIEW)
ok(p is not None and p.data == o.data and p.matrix_world[0][0] == -1, "wire mirror image shares the mesh")
bpy.ops.poise.preview()
ok(bpy.data.objects.get(ops.PREVIEW) is None, "off again")

print("== Match %, candidates, reset")
o3 = scan("Cand", (0.5, 0.2, 1.0), (1, 2, 0.5), noise=0.002)
orig = np.array([tuple(o3.matrix_world @ v.co) for v in o3.data.vertices])
select_only(o3); bpy.ops.poise.auto_mirror()
ok(S.last_match > 0.85 and len(S.candidates) >= 1, f"match {S.last_match * 100:.0f}%, {len(S.candidates)} candidate(s)")
if len(S.candidates) > 1:
    good = mirror_error(o3)
    bpy.ops.poise.use_candidate(index=1)
    ok(S.candidate == 1 and mirror_error(o3) > good, "candidate 2 applied (a different plane)")
    bpy.ops.poise.use_candidate(index=0)
    ok(abs(mirror_error(o3) - good) < 1e-4, "back to candidate 1")
bpy.ops.poise.turn(axis="Z", angle=0.7)
bpy.ops.poise.reset()
now = np.array([tuple(o3.matrix_world @ v.co) for v in o3.data.vertices])
ok(np.abs(now - orig).max() < 1e-4 and ops.TOTAL not in o3, "Original Position undoes every Poise step")

print("== Symmetry colours")
select_only(o3); bpy.ops.poise.auto_mirror()
bpy.ops.poise.symmetry_map()
attr = o3.data.color_attributes.get(ops.MAP_ATTR)
cols = np.empty(len(o3.data.vertices) * 4, np.float32)
attr.data.foreach_get("color", cols) if attr else None
green = attr is not None and (np.abs(cols.reshape(-1, 4)[:, 1] - ops.MAP_COLOURS[0][1]) < 0.02).mean()
ok(attr is not None and green > 0.8, f"mostly green on a symmetric model ({green * 100:.0f}%)")
lv = core.symmetry_map(np.array([[0.5, 0, 0], [-0.5, 0, 0], [0.9, 0.3, 0]]), 0.05)
ok(list(lv) == [0, 0, 3], f"map levels: {list(lv)}")
bpy.ops.poise.symmetry_map()
ok(o3.data.color_attributes.get(ops.MAP_ATTR) is None, "click again: colours gone")

print("== Floor and stray specks left out")
rng = np.random.default_rng(3)
head = ops.world_points([o3])
lo = head[:, 2].min()
gx, gy = np.meshgrid(np.linspace(-3, 3, 120), np.linspace(-3, 3, 120))
floor = np.stack([gx.ravel(), gy.ravel(), np.full(gx.size, lo - 0.01)], 1)
specks = rng.uniform(-2, 2, (40, 3)) + [0, 0, 3]
pts, notes = core.clean_points(np.concatenate([head, floor, specks]), ignore_floor=True)
ok("floor left out" in notes and abs(len(pts) - len(head)) < 0.1 * len(head), f"{notes}: {len(pts)} of {len(head)} kept")
flat_box = core.clean_points(head, ignore_floor=True)[1]
ok("floor left out" not in flat_box, "no floor: nothing taken off the model")
tilted = np.concatenate([head, floor]) @ np.array(Euler((0.4, 0.2, 0.3)).to_matrix()).T
n, d, err = core.find_symmetry(core.clean_points(tilted)[0])
ok(err < 0.02, f"mirror found on a model standing on a tilted floor (error {err:.4f})")

print("== Panel draws")
from unittest.mock import MagicMock
class Ctx:
    scene = C.scene; mode = "OBJECT"; active_object = o3
for P in (poise.POISE_PT_main, poise.POISE_PT_hand, poise.POISE_PT_turn, poise.POISE_PT_options):
    fake = type("P", (), {"layout": MagicMock()})()
    for meth in ("draw_header", "draw_header_preset", "draw"):
        if hasattr(P, meth):
            getattr(P, meth)(fake, Ctx())
ok("progress" in bpy.types.UILayout.bl_rna.functions, "layout.progress exists in this Blender")
ok(True, "panels draw")

print("== Large scan speed")
big = scan("Big", (0.3, 1.1, 0.2), (0, 0, 0), subdiv=5, noise=0.002)
print(f"   {len(big.data.vertices):,} vertices")
select_only(big); t = time.time(); bpy.ops.poise.auto_mirror(); took = time.time() - t
ok(took < 30 and mirror_error(big) < 0.01, f"auto mirror on a big scan in {took:.1f} s")

poise.unregister()
print("RESULT:", "ALL PASSED" if not FAIL else f"{len(FAIL)} FAILED: {FAIL}")
sys.exit(1 if FAIL else 0)
