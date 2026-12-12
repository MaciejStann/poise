# SPDX-License-Identifier: GPL-3.0-or-later
"""Poise: put any mesh - scans, photogrammetry, AI meshes, imports, kitbash - on the mirror axis,
standing on the floor, at real size."""

bl_info = {
    "name": "Poise",
    "author": "Maciej Stankiewicz",
    "version": (0, 3, 0),
    "blender": (4, 2, 0),
    "location": "3D Viewport > Sidebar (N) > Poise",
    "description": "Put any mesh on the mirror axis and the floor: scans, AI meshes, imports, kitbash",
    "doc_url": "https://github.com/MaciejStann/poise",
    "tracker_url": "https://github.com/MaciejStann/poise/issues",
    "category": "Mesh",
}

import bpy
from bpy.props import (BoolProperty, CollectionProperty, EnumProperty, FloatProperty, FloatVectorProperty,
                       IntProperty, PointerProperty, StringProperty)
from bpy.types import Panel, PropertyGroup

from . import ops

VERSION = "0.3.0"


class POISE_Candidate(PropertyGroup):
    matrix: FloatVectorProperty(size=16)
    error: FloatProperty()
    share: FloatProperty()


class POISE_Settings(PropertyGroup):
    ignore_floor: BoolProperty(name="Ignore Floor", default=True,
                               description="Leave a floor or turntable the model was scanned on out of the "
                                           "search (only a big flat plane with the whole model on one side)")
    last_match: FloatProperty(default=-1.0)
    candidates: CollectionProperty(type=POISE_Candidate)
    candidate: IntProperty(default=0)
    map_prev_colour: StringProperty()
    bake: BoolProperty(name="Into the Mesh", default=True,
                       description="Move the vertices and leave the object transform clean (location 0, rotation "
                                   "0, scale 1). Off: only the object transform changes")
    drop_after: BoolProperty(name="Floor & Centre After", default=True,
                             description="After an alignment, stand the model on Z = 0 and centre it on Y")
    longest: EnumProperty(name="Longest Side", default="Y",
                          items=[("X", "X", ""), ("Y", "Y", "Front to back, as a car"), ("Z", "Z", "Upright")])
    last_error: FloatProperty(default=-1.0)
    last_error_rel: FloatProperty(default=-1.0)


class POISE_PT_main(Panel):
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Poise"
    bl_label = f"Poise {VERSION}"

    def draw(self, context):
        layout = self.layout
        s = context.scene.poise
        edit = context.mode == "EDIT_MESH"

        box = layout.box()
        box.label(text="1  Mirror plane  ->  X = 0", icon="MOD_MIRROR")
        row = box.row(align=True)
        row.operator("poise.auto_mirror", icon="AUTO")
        row.operator("poise.refine_mirror", text="Refine", icon="MOD_SMOOTH")
        box.prop(s, "ignore_floor")
        if s.last_match >= 0 and s.candidates:
            row = box.row()
            row.alert = s.last_match < 0.6
            row.label(text=f"Match {s.last_match * 100:.0f}% - {ops.quality(s.last_match)}",
                      icon="CHECKMARK" if s.last_match >= 0.85 else "INFO")
            if len(s.candidates) > 1:
                row = box.row(align=True)
                row.label(text="Candidates:")
                for i, c in enumerate(s.candidates):
                    op = row.operator("poise.use_candidate", text=f"{c.share * 100:.0f}%", depress=i == s.candidate)
                    op.index = i
        elif s.last_error >= 0:
            row = box.row()
            row.alert = s.last_error_rel > 0.02
            row.label(text=f"Error {ops.length_text(context, s.last_error)} ({s.last_error_rel * 100:.2f}%)",
                      icon="CHECKMARK" if s.last_error_rel < 0.005 else "INFO")
        row = box.row(align=True)
        row.operator("poise.preview", icon="HIDE_OFF", depress=bpy.data.objects.get(ops.PREVIEW) is not None)
        obj = context.active_object
        on = obj is not None and obj.type == "MESH" and obj.data.color_attributes.get(ops.MAP_ATTR) is not None
        row.operator("poise.symmetry_map", icon="COLOR", depress=on)
        row = box.row()
        row.enabled = edit
        row.operator("poise.mirror_from_selection", icon="RESTRICT_SELECT_OFF")

        box = layout.box()
        box.label(text="2  Floor  ->  Z = 0", icon="AXIS_TOP")
        row = box.row()
        row.enabled = edit
        row.operator("poise.floor_from_selection", icon="FACESEL")
        box.operator("poise.drop", icon="ANCHOR_BOTTOM")

        box = layout.box()
        box.label(text="No mirror (one-sided parts)", icon="ORIENTATION_GLOBAL")
        row = box.row(align=True)
        row.prop(s, "longest", expand=True)
        box.operator("poise.principal_axes", icon="EMPTY_ARROWS")

        box = layout.box()
        box.label(text="Fix the direction", icon="FILE_REFRESH")
        row = box.row(align=True)
        for axis, label in (("Z", "Face back"), ("X", "Upside down")):
            op = row.operator("poise.turn", text=label)
            op.axis, op.angle = axis, 3.141592653589793
        row = box.row(align=True)
        for axis in "XYZ":
            op = row.operator("poise.turn", text=f"{axis} +90")
            op.axis, op.angle = axis, 1.5707963267948966

        box = layout.box()
        box.label(text="Real size", icon="DRIVER_DISTANCE")
        row = box.row()
        row.enabled = edit
        row.operator("poise.scale_by_points")

        col = layout.column(align=True)
        col.prop(s, "bake")
        col.prop(s, "drop_after")
        layout.operator("poise.reset", icon="LOOP_BACK")
        if not edit:
            r = layout.row()
            r.active = False
            r.label(text="Picking tools work in Edit Mode")


classes = (POISE_Candidate, POISE_Settings, POISE_PT_main) + ops.classes


def register():
    for c in classes:
        bpy.utils.register_class(c)
    bpy.types.Scene.poise = PointerProperty(type=POISE_Settings)


def unregister():
    del bpy.types.Scene.poise
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
