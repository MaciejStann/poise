import math

import bmesh
import bpy
import numpy as np
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty
from bpy.types import Operator
from mathutils import Matrix, Vector

from . import core

PREVIEW = "Poise Mirror Preview"
MAX_POINTS = 200_000  # read at most this many vertices per object for the maths


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def targets(context):
    """Meshes to move: the selection (a scan in several pieces moves as one), active first."""
    objs = [o for o in context.selected_objects if o.type == "MESH" and o.name != PREVIEW]
    act = context.active_object
    if act in objs:
        objs.remove(act)
        objs.insert(0, act)
    return objs


def world_points(objs, limit=MAX_POINTS):
    parts = []
    for o in objs:
        me = o.data
        n = len(me.vertices)
        if not n:
            continue
        co = np.empty(n * 3, np.float32)
        me.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3).astype(np.float64)
        if n > limit:
            co = core.sample(co, limit, seed=3)
        m = np.array(o.matrix_world, float)
        parts.append(co @ m[:3, :3].T + m[:3, 3])
    return np.concatenate(parts) if parts else np.zeros((0, 3))


def selected_world_points(context):
    """Vertices selected in Edit Mode on the edited objects, in world space."""
    pts = []
    for o in context.objects_in_mode or [context.edit_object]:
        if o is None or o.type != "MESH":
            continue
        bm = bmesh.from_edit_mesh(o.data)
        m = o.matrix_world
        pts += [tuple(m @ v.co) for v in bm.verts if v.select]
    return np.array(pts, float)


TOTAL = "poise_total"  # on each object: everything Poise moved it by, so Reset can undo it all


def _get_matrix(values):
    return Matrix([values[i * 4:(i + 1) * 4] for i in range(4)])


def _flat(m):
    return [float(m[i][j]) for i in range(4) for j in range(4)]


def apply_world(context, objs, m, bake, track=True):
    """Move the objects by the world matrix m. bake: into the mesh (object transform reset to
    identity, as asked for scans), else only the object transform."""
    was_edit = context.mode == "EDIT_MESH"
    if was_edit:
        bpy.ops.object.mode_set(mode="OBJECT")
    skipped = []
    for o in objs:
        if track:
            total = _get_matrix(list(o[TOTAL])) if TOTAL in o else Matrix.Identity(4)
            o[TOTAL] = _flat(m @ total)
        new = m @ o.matrix_world
        if bake and o.data.users == 1 and o.parent is None:
            o.data.transform(new)
            o.matrix_world = Matrix.Identity(4)
            o.data.update()
        else:
            if bake:
                skipped.append(o.name)
            o.matrix_world = new
    update_preview(context)
    if was_edit:
        bpy.ops.object.mode_set(mode="EDIT")
    return skipped


def finish(op, context, objs, m, msg, keep_candidates=False):
    if not keep_candidates:
        context.scene.poise.candidates.clear()
    skipped = apply_world(context, objs, m, context.scene.poise.bake)
    if skipped:
        msg += f" - moved as objects (shared mesh or parented): {', '.join(skipped[:3])}"
    op.report({"INFO"}, msg)
    return {"FINISHED"}


def length_text(context, value):
    unit = context.scene.unit_settings
    metres = value * (unit.scale_length or 1.0)
    return f"{metres * 1000:.2f} mm" if unit.system != "NONE" else f"{value:.4f}"


def update_preview(context):
    prev = bpy.data.objects.get(PREVIEW)
    if prev is None:
        return
    src = prev.get("poise_source")
    obj = bpy.data.objects.get(src) if src else None
    if obj is None:
        bpy.data.objects.remove(prev)
        return
    prev.data = obj.data
    prev.matrix_world = Matrix.Scale(-1.0, 4, (1.0, 0.0, 0.0)) @ obj.matrix_world


class _MeshOp:
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return any(o.type == "MESH" for o in context.selected_objects) or (
            context.mode == "EDIT_MESH" and context.edit_object is not None)


# ---------------------------------------------------------------------------
# Mirror plane
# ---------------------------------------------------------------------------

def quality(share):
    """Words for the match share."""
    if share >= 0.85:
        return "good"
    if share >= 0.6:
        return "fair - check the preview"
    return "weak - try another candidate or pick the middle line"


class POISE_OT_auto_mirror(_MeshOp, Operator):
    bl_idname = "poise.auto_mirror"
    bl_label = "Find Mirror Plane"
    bl_description = ("Find the plane the model is symmetric about and put it on X = 0, where Blender's and "
                      "ZBrush's mirror work. Works with missing or noisy parts. Esc cancels")

    def _start(self, context):
        self.objs = targets(context)
        raw = world_points(self.objs)
        if len(raw) < 10:
            return "Not enough vertices"
        pts, self.notes = core.clean_points(raw, ignore_floor=context.scene.poise.ignore_floor)
        if len(pts) < 10:
            pts, self.notes = raw, []
        self.pts = pts
        self.gen = core.symmetry_search(pts)
        return ""

    def _finish(self, context, found):
        s = context.scene.poise
        s.candidates.clear()
        mats = []
        for n, d, err, share in found:
            m = after(context, self.objs, core.mirror_to_x(n, d, up_hint=(0.0, 0.0, 1.0)))
            c = s.candidates.add()
            c.matrix = _flat(m)
            c.error, c.share = err, share
            mats.append(m)
        s.candidate = 0
        best = found[0]
        s.last_error, s.last_error_rel, s.last_match = best[2], best[2] / core.diagonal(self.pts), best[3]
        extra = f" ({', '.join(self.notes)})" if self.notes else ""
        more = f" - {len(found) - 1} other candidate(s) in the panel" if len(found) > 1 else ""
        return finish(self, context, self.objs, mats[0],
                      f"Mirror plane on X = 0 - match {best[3] * 100:.0f}%, {quality(best[3])}{extra}{more}",
                      keep_candidates=True)

    def execute(self, context):  # scripts and tests: all in one go
        err = self._start(context)
        if err:
            self.report({"ERROR"}, err)
            return {"CANCELLED"}
        return self._finish(context, core.run(self.gen))

    def invoke(self, context, event):
        err = self._start(context)
        if err:
            self.report({"ERROR"}, err)
            return {"CANCELLED"}
        wm = context.window_manager
        self.timer = wm.event_timer_add(0.01, window=context.window)
        wm.progress_begin(0, 100)
        wm.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def _end(self, context):
        wm = context.window_manager
        wm.event_timer_remove(self.timer)
        wm.progress_end()
        if context.area:
            context.area.header_text_set(None)

    def modal(self, context, event):
        if event.type == "ESC":
            self._end(context)
            self.report({"INFO"}, "Cancelled - nothing moved")
            return {"CANCELLED"}
        if event.type != "TIMER":
            return {"PASS_THROUGH"}
        import time
        until = time.time() + 0.08
        try:
            while time.time() < until:
                frac = next(self.gen)
                context.window_manager.progress_update(int(frac * 100))
                if context.area:
                    context.area.header_text_set(f"Poise: looking for the mirror plane {int(frac * 100)}%  (Esc cancels)")
        except StopIteration as stop:
            self._end(context)
            return self._finish(context, stop.value)
        return {"RUNNING_MODAL"}


class POISE_OT_use_candidate(_MeshOp, Operator):
    bl_idname = "poise.use_candidate"
    bl_label = "Use Candidate"
    bl_description = "Switch to this mirror plane instead (the search found more than one)"

    index: IntProperty()

    def execute(self, context):
        s = context.scene.poise
        if not (0 <= self.index < len(s.candidates)) or self.index == s.candidate:
            return {"CANCELLED"}
        objs = targets(context)
        cur = _get_matrix(list(s.candidates[s.candidate].matrix))
        new = _get_matrix(list(s.candidates[self.index].matrix))
        c = s.candidates[self.index]
        s.candidate = self.index
        s.last_error, s.last_match = c.error, c.share
        return finish(self, context, objs, new @ cur.inverted(),
                      f"Candidate {self.index + 1}: match {c.share * 100:.0f}%, {quality(c.share)}",
                      keep_candidates=True)


class POISE_OT_reset(_MeshOp, Operator):
    bl_idname = "poise.reset"
    bl_label = "Original Position"
    bl_description = "Undo everything Poise did to the selected objects, even after saving and reopening"

    @classmethod
    def poll(cls, context):
        return any(TOTAL in o for o in context.selected_objects)

    def execute(self, context):
        objs = [o for o in targets(context) if TOTAL in o]
        bake = context.scene.poise.bake
        for o in objs:
            inv = _get_matrix(list(o[TOTAL])).inverted()
            apply_world(context, [o], inv, bake, track=False)
            del o[TOTAL]
        context.scene.poise.candidates.clear()
        clear_map(context, objs)
        self.report({"INFO"}, f"{len(objs)} object(s) back where they were")
        return {"FINISHED"}


MAP_ATTR = "Poise_Symmetry"
MAP_COLOURS = np.array([(0.10, 0.75, 0.30, 1.0), (0.85, 0.80, 0.15, 1.0),
                        (0.95, 0.45, 0.10, 1.0), (0.90, 0.10, 0.10, 1.0)], np.float32)


def clear_map(context, objs):
    for o in objs:
        attr = o.data.color_attributes.get(MAP_ATTR) if o.type == "MESH" else None
        if attr is not None:
            o.data.color_attributes.remove(attr)
    shading = getattr(getattr(context, "space_data", None), "shading", None)
    prev = context.scene.poise.map_prev_colour
    if shading is not None and prev:
        try:
            shading.color_type = prev
        except TypeError:
            pass
        context.scene.poise.map_prev_colour = ""


class POISE_OT_symmetry_map(_MeshOp, Operator):
    bl_idname = "poise.symmetry_map"
    bl_label = "Symmetry Colours"
    bl_description = ("Colour the model by how well its left and right match across X = 0: green on the "
                      "mirror, yellow / orange a little off, red where the two sides differ. Click again to hide")

    def execute(self, context):
        objs = targets(context)
        if any(o.data.color_attributes.get(MAP_ATTR) for o in objs):
            clear_map(context, objs)
            return {"FINISHED"}
        pts_all = world_points(objs, limit=10 ** 9)
        if len(pts_all) < 10:
            return {"CANCELLED"}
        voxel = core.diagonal(core.sample(pts_all, 20000)) * 0.008
        off = 0
        counts = []
        for o in objs:
            n = len(o.data.vertices)
            counts.append((o, n))
        level = core.symmetry_map(pts_all, voxel)
        for o, n in counts:
            lv = level[off:off + n]
            off += n
            attr = o.data.color_attributes.new(MAP_ATTR, "BYTE_COLOR", "POINT")
            attr.data.foreach_set("color", MAP_COLOURS[lv].ravel())
            o.data.color_attributes.active_color = attr
        shading = getattr(getattr(context, "space_data", None), "shading", None)
        if shading is not None:
            context.scene.poise.map_prev_colour = shading.color_type
            if shading.type == "SOLID":
                shading.color_type = "VERTEX"
        green = float((level == 0).mean())
        self.report({"INFO"}, f"{green * 100:.0f}% of the surface sits on its mirror image")
        return {"FINISHED"}


class POISE_OT_refine_mirror(_MeshOp, Operator):
    bl_idname = "poise.refine_mirror"
    bl_label = "Refine Mirror"
    bl_description = ("The mirror plane is close to X = 0 already: fine-tune it on more points "
                      "(after Find Mirror Plane, or after placing it by hand)")

    def execute(self, context):
        objs = targets(context)
        pts = world_points(objs)
        if len(pts) < 10:
            return {"CANCELLED"}
        n, d, err = core.refine_near(pts, (1.0, 0.0, 0.0), 0.0)
        if n[0] < 0:  # same side as before: no half turn
            n, d = -n, -d
        s = context.scene.poise
        s.last_error, s.last_error_rel = err, err / core.diagonal(pts)
        m = core.mirror_to_x(n, d, up_hint=(0.0, 0.0, 1.0))
        m = after(context, objs, m)
        return finish(self, context, objs, m, f"Refined - symmetry error {length_text(context, err)}")


class POISE_OT_mirror_from_selection(Operator):
    bl_idname = "poise.mirror_from_selection"
    bl_label = "Mirror from Selection"
    bl_description = ("Edit Mode: select 3+ vertices on the middle line (e.g. nose, chin, a car's centre "
                      "line) - they become the mirror plane on X = 0")
    bl_options = {"REGISTER", "UNDO"}

    refine: BoolProperty(name="Refine", default=False,
                         description="Start from the picked plane and let the symmetry search fine-tune it")

    @classmethod
    def poll(cls, context):
        return context.mode == "EDIT_MESH"

    def execute(self, context):
        sel = selected_world_points(context)
        if len(sel) < 3:
            self.report({"ERROR"}, "Select at least 3 vertices on the middle line")
            return {"CANCELLED"}
        n, d = core.fit_plane(sel)
        bpy.ops.object.mode_set(mode="OBJECT")
        objs = targets(context) or [context.active_object]
        if self.refine:
            n, d, _err = core.refine_near(world_points(objs), n, d)
        m = core.mirror_to_x(n, d, up_hint=(0.0, 0.0, 1.0))
        m = after(context, objs, m)
        bpy.ops.object.mode_set(mode="EDIT")
        return finish(self, context, objs, m, "Picked line is the mirror plane on X = 0")


# ---------------------------------------------------------------------------
# Floor / up
# ---------------------------------------------------------------------------

class POISE_OT_floor_from_selection(Operator):
    bl_idname = "poise.floor_from_selection"
    bl_label = "Floor from Selection"
    bl_description = ("Edit Mode: select 3+ vertices or faces on what should stand flat (base, flange, "
                      "mounting face) - it becomes the floor, facing up")
    bl_options = {"REGISTER", "UNDO"}

    keep_mirror: BoolProperty(name="Keep Mirror Plane", default=True,
                              description="Turn only around X, so a mirror plane already on X = 0 stays there")

    @classmethod
    def poll(cls, context):
        return context.mode == "EDIT_MESH"

    def execute(self, context):
        sel = selected_world_points(context)
        if len(sel) < 3:
            self.report({"ERROR"}, "Select at least 3 vertices on the floor face")
            return {"CANCELLED"}
        n, d = core.fit_plane(sel)
        bpy.ops.object.mode_set(mode="OBJECT")
        objs = targets(context) or [context.active_object]
        pts = world_points(objs, 50_000)
        if ((pts @ n) - d).mean() < 0:  # the model sits on top of its floor
            n = -n
        m = core.rotate_normal_to(n, (0.0, 0.0, 1.0), keep_axis=(1.0, 0.0, 0.0) if self.keep_mirror else None)
        pts = core.apply_matrix(pts, m)
        m = Matrix.Translation((0.0, 0.0, -float(core.apply_matrix(sel, m)[:, 2].mean()))) @ m
        bpy.ops.object.mode_set(mode="EDIT")
        return finish(self, context, objs, m, "Picked face is the floor (Z = 0)")


class POISE_OT_principal_axes(_MeshOp, Operator):
    bl_idname = "poise.principal_axes"
    bl_label = "Align Principal Axes"
    bl_description = ("For parts with no mirror (one side of a car, a bracket): line the shape's own length, "
                      "width and thickness up with the world axes")

    def execute(self, context):
        objs = targets(context)
        pts = world_points(objs)
        if len(pts) < 4:
            return {"CANCELLED"}
        m = core.pca_matrix(pts, context.scene.poise.longest)
        m = after(context, objs, m)
        return finish(self, context, objs, m, f"Longest side along {context.scene.poise.longest}")


# ---------------------------------------------------------------------------
# Small fixes after an alignment
# ---------------------------------------------------------------------------

class POISE_OT_turn(_MeshOp, Operator):
    bl_idname = "poise.turn"
    bl_label = "Turn"
    bl_description = "Turn the model around a world axis (keeps a mirror plane on X = 0 for X and Z turns)"

    axis: EnumProperty(items=[("X", "X", ""), ("Y", "Y", ""), ("Z", "Z", "")], default="Z")
    angle: FloatProperty(name="Angle", default=math.pi, subtype="ANGLE")

    def execute(self, context):
        objs = targets(context)
        m = Matrix.Rotation(self.angle, 4, self.axis)
        m = after(context, objs, m, centre=False)
        return finish(self, context, objs, m, f"Turned {math.degrees(self.angle):.0f} deg around {self.axis}")


class POISE_OT_drop(_MeshOp, Operator):
    bl_idname = "poise.drop"
    bl_label = "Floor & Centre"
    bl_description = "Stand the model on Z = 0 and centre it on Y (X stays on the mirror plane)"

    def execute(self, context):
        objs = targets(context)
        m = after(context, objs, Matrix.Identity(4), force=True)
        return finish(self, context, objs, m, "On the floor, centred")


class POISE_OT_scale_by_points(Operator):
    bl_idname = "poise.scale_by_points"
    bl_label = "Real Size from 2 Points"
    bl_description = "Edit Mode: select 2 vertices whose real distance you know (a hole spacing, wheel base) "
    bl_options = {"REGISTER", "UNDO"}

    distance: FloatProperty(name="Real Distance", default=0.1, min=1e-6, subtype="DISTANCE",
                            description="What the distance between the 2 selected vertices should be")

    @classmethod
    def poll(cls, context):
        return context.mode == "EDIT_MESH"

    def invoke(self, context, event):
        sel = selected_world_points(context)
        if len(sel) == 2:
            self.distance = float(np.linalg.norm(sel[0] - sel[1]))
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        sel = selected_world_points(context)
        if len(sel) != 2:
            self.report({"ERROR"}, "Select exactly 2 vertices")
            return {"CANCELLED"}
        now = float(np.linalg.norm(sel[0] - sel[1]))
        if now < 1e-12:
            self.report({"ERROR"}, "The 2 vertices are in the same place")
            return {"CANCELLED"}
        f = self.distance / now
        bpy.ops.object.mode_set(mode="OBJECT")
        objs = targets(context) or [context.active_object]
        m = Matrix.Scale(f, 4)  # around the world origin: the mirror plane on X = 0 stays
        bpy.ops.object.mode_set(mode="EDIT")
        return finish(self, context, objs, m, f"Scaled x{f:.4f}")


def after(context, objs, m, centre=True, force=False):
    """The 'Floor & Centre' step after an alignment, when it is switched on."""
    s = context.scene.poise
    if not (force or (centre and s.drop_after)):
        return m
    pts = core.apply_matrix(world_points(objs, 100_000), m)
    if not len(pts):
        return m
    lo, hi = pts.min(0), pts.max(0)
    return Matrix.Translation((0.0, -float(lo[1] + hi[1]) / 2, -float(lo[2]))) @ m


class POISE_OT_preview(Operator):
    bl_idname = "poise.preview"
    bl_label = "Mirror Preview"
    bl_description = ("Show a wire mirror image of the active object across X = 0: where it matches the "
                      "scan, the symmetry is right")
    bl_options = {"REGISTER"}

    @classmethod
    def poll(cls, context):
        return bpy.data.objects.get(PREVIEW) is not None or (
            context.active_object is not None and context.active_object.type == "MESH")

    def execute(self, context):
        prev = bpy.data.objects.get(PREVIEW)
        if prev is not None:
            bpy.data.objects.remove(prev)
            return {"FINISHED"}
        obj = context.active_object
        prev = bpy.data.objects.new(PREVIEW, obj.data)  # shares the mesh: no copy of a big scan
        prev["poise_source"] = obj.name
        prev.display_type = "WIRE"
        prev.show_in_front = True
        prev.hide_select = True
        prev.hide_render = True
        context.scene.collection.objects.link(prev)
        update_preview(context)
        return {"FINISHED"}


classes = (POISE_OT_auto_mirror, POISE_OT_use_candidate, POISE_OT_reset, POISE_OT_symmetry_map, POISE_OT_refine_mirror, POISE_OT_mirror_from_selection, POISE_OT_floor_from_selection,
           POISE_OT_principal_axes, POISE_OT_turn, POISE_OT_drop, POISE_OT_scale_by_points,
           POISE_OT_preview)
