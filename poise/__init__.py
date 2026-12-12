# SPDX-License-Identifier: GPL-3.0-or-later
"""Poise: put any mesh - scans, photogrammetry, imports, kitbash - on the mirror axis,
standing on the floor, at real size."""

bl_info = {
    "name": "Poise",
    "author": "Maciej Stankiewicz",
    "version": (0, 4, 0),
    "blender": (4, 2, 0),
    "location": "3D Viewport > Sidebar (N) > Poise",
    "description": "Align any mesh to its mirror axis and the floor: scans, photogrammetry, imports, kitbash",
    "doc_url": "https://github.com/MaciejStann/poise",
    "tracker_url": "https://github.com/MaciejStann/poise/issues",
    "category": "Mesh",
}

import bpy
from bpy.props import (BoolProperty, CollectionProperty, EnumProperty, FloatProperty, FloatVectorProperty,
                       IntProperty, PointerProperty, StringProperty)
from bpy.types import Panel, PropertyGroup

from . import ops

VERSION = "0.4.0"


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


class _Base:
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Poise"


def _card(layout):
    col = layout.box().column(align=True)
    return col


class POISE_PT_main(_Base, Panel):
    bl_label = "Poise"

    def draw_header_preset(self, context):
        row = self.layout.row()
        row.active = False
        row.label(text=VERSION)

    def draw(self, context):
        layout = self.layout
        s = context.scene.poise

        # primary action
        row = layout.row(align=True)
        row.scale_y = 1.6
        row.operator("poise.auto_mirror", text="Find Mirror", icon="MOD_MIRROR")
        sub = row.row(align=True)
        sub.scale_x = 1.2
        sub.operator("poise.refine_mirror", text="", icon="MOD_SMOOTH")

        # result card
        if s.last_match >= 0 and s.candidates:
            col = _card(layout)
            good, fair = s.last_match >= 0.85, s.last_match >= 0.6
            row = col.row()
            row.alert = not fair
            row.label(text=f"{s.last_match * 100:.0f}% match", icon="CHECKMARK" if good else ("INFO" if fair else "ERROR"))
            word = row.row()
            word.alignment = "RIGHT"
            word.active = False
            word.label(text="good" if good else ("fair" if fair else "weak"))
            col.separator(factor=0.5)
            col.progress(factor=max(0.0, min(1.0, s.last_match)), type="BAR",
                         text=ops.length_text(context, s.last_error) + " off")
            if len(s.candidates) > 1:
                col.separator(factor=0.5)
                row = col.row(align=True)
                for i, c in enumerate(s.candidates):
                    op = row.operator("poise.use_candidate", text=f"{c.share * 100:.0f}%", depress=i == s.candidate)
                    op.index = i
        elif s.last_error >= 0:
            col = _card(layout)
            row = col.row()
            row.alert = s.last_error_rel > 0.02
            row.label(text=f"{ops.length_text(context, s.last_error)} off ({s.last_error_rel * 100:.2f}%)",
                      icon="CHECKMARK" if s.last_error_rel < 0.005 else "INFO")

        row = layout.row(align=True)
        row.operator("poise.preview", text="Preview", icon="HIDE_OFF",
                     depress=bpy.data.objects.get(ops.PREVIEW) is not None)
        obj = context.active_object
        on = obj is not None and obj.type == "MESH" and obj.data.color_attributes.get(ops.MAP_ATTR) is not None
        row.operator("poise.symmetry_map", text="Colours", icon="COLOR", depress=on)

        row = layout.row(align=True)
        row.operator("poise.drop", text="Floor & Centre", icon="ANCHOR_BOTTOM")
        row.operator("poise.reset", text="", icon="LOOP_BACK")


class POISE_PT_hand(_Base, Panel):
    bl_label = "Pick by Hand"
    bl_parent_id = "POISE_PT_main"

    def draw_header(self, context):
        self.layout.label(text="", icon="RESTRICT_SELECT_OFF")

    def draw(self, context):
        layout = self.layout
        edit = context.mode == "EDIT_MESH"
        col = layout.column(align=True)
        col.enabled = edit
        col.operator("poise.mirror_from_selection", text="Middle Line", icon="MOD_MIRROR")
        col.operator("poise.floor_from_selection", text="Floor Face", icon="FACESEL")
        col.operator("poise.scale_by_points", text="Real Size (2 points)", icon="DRIVER_DISTANCE")
        if not edit:
            row = layout.row()
            row.active = False
            row.label(text="Select vertices in Edit Mode", icon="EDITMODE_HLT")


class POISE_PT_turn(_Base, Panel):
    bl_label = "Turn & No Mirror"
    bl_parent_id = "POISE_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header(self, context):
        self.layout.label(text="", icon="FILE_REFRESH")

    def draw(self, context):
        layout = self.layout
        s = context.scene.poise
        row = layout.row(align=True)
        for axis, label in (("Z", "Face Back"), ("X", "Upside Down")):
            op = row.operator("poise.turn", text=label)
            op.axis, op.angle = axis, 3.141592653589793
        row = layout.row(align=True)
        for axis in "XYZ":
            op = row.operator("poise.turn", text=f"{axis} 90")
            op.axis, op.angle = axis, 1.5707963267948966
        layout.separator()
        col = layout.column(align=True)
        col.label(text="One-sided parts: longest side along")
        col.row(align=True).prop(s, "longest", expand=True)
        col.operator("poise.principal_axes", icon="EMPTY_ARROWS")


class POISE_PT_options(_Base, Panel):
    bl_label = "Options"
    bl_parent_id = "POISE_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header(self, context):
        self.layout.label(text="", icon="PREFERENCES")

    def draw(self, context):
        layout = self.layout
        s = context.scene.poise
        col = layout.column(align=True)
        col.prop(s, "ignore_floor")
        col.prop(s, "bake")
        col.prop(s, "drop_after")


classes = (POISE_Candidate, POISE_Settings, POISE_PT_main, POISE_PT_hand, POISE_PT_turn, POISE_PT_options) + ops.classes


def register():
    for c in classes:
        bpy.utils.register_class(c)
    bpy.types.Scene.poise = PointerProperty(type=POISE_Settings)


def unregister():
    del bpy.types.Scene.poise
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
