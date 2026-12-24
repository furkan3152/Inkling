"""The signing room, built in Blender. `python art/room.py OUT --view wide|tall --state NAME` renders one picture.

Every shape and surface is made here, no outside models or pictures.
"""
import argparse
import json
import math
import random
import time
from pathlib import Path

import bpy
import bmesh
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Matrix, Vector

MARKS = {}
SIZES = {"wide": (480, 270), "tall": (240, 280)}
TOOLS = ("decode", "look", "history", "simulate")


# ---------- surfaces ----------

class Mat:
    """A few lines for the node trees that all surfaces share."""

    def __init__(self, name, rough=0.6, metal=0.0):
        self.mat = bpy.data.materials.new(name)
        self.mat.use_nodes = True
        self.tree = self.mat.node_tree
        self.skin = self.tree.nodes["Principled BSDF"]
        self.skin.inputs["Roughness"].default_value = rough
        self.skin.inputs["Metallic"].default_value = metal
        self.where = self.add("ShaderNodeTexCoord").outputs["Object"]

    def add(self, kind, **values):
        node = self.tree.nodes.new(kind)
        for key, value in values.items():
            if key in node.inputs:
                node.inputs[key].default_value = value
            else:
                setattr(node, key, value)
        return node

    def link(self, a, b):
        self.tree.links.new(a, b)

    def stretched(self, scale):
        node = self.add("ShaderNodeMapping")
        node.inputs["Scale"].default_value = scale
        self.link(self.where, node.inputs["Vector"])
        return node.outputs["Vector"]

    def noise(self, scale, detail=6.0, stretch=(1, 1, 1), twist=0.0):
        node = self.add("ShaderNodeTexNoise", Scale=scale, Detail=detail, Distortion=twist)
        self.link(self.stretched(stretch), node.inputs["Vector"])
        return node.outputs["Fac"]

    def ramp(self, fac, stops):
        node = self.add("ShaderNodeValToRGB")
        ramp = node.color_ramp
        while len(ramp.elements) < len(stops):
            ramp.elements.new(0.5)
        for element, (at, ink) in zip(ramp.elements, stops):
            element.position, element.color = at, rgb(ink)
        self.link(fac, node.inputs["Fac"])
        return node.outputs["Color"]

    def color(self, out):
        self.link(out, self.skin.inputs["Base Color"])
        return self

    def bump(self, fac, strength=0.4, distance=0.01):
        node = self.add("ShaderNodeBump", Strength=strength, Distance=distance)
        self.link(fac, node.inputs["Height"])
        self.link(node.outputs["Normal"], self.skin.inputs["Normal"])
        return self


def rgb(ink):
    ink = ink.lstrip("#")
    parts = [int(ink[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return (*[c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in parts], 1.0)


def worn(name, dark, mid, light, scale=30, rough=0.6, metal=0.0, bump=0.3, stretch=(1, 1, 1)):
    m = Mat(name, rough, metal)
    fac = m.noise(scale, 8, stretch)
    m.color(m.ramp(fac, [(0.3, dark), (0.5, mid), (0.72, light)])).bump(fac, bump)
    return m.mat


def wood(name, dark, mid, light, along="x", fine=1.0):
    m = Mat(name, 0.38)
    stretch = {"x": (0.7, 9, 9), "y": (9, 0.7, 9), "z": (9, 9, 0.7)}[along]
    fac = m.noise(3.2 * fine, 10, stretch, 1.6)
    m.color(m.ramp(fac, [(0.28, dark), (0.45, mid), (0.56, light), (0.68, mid), (0.8, dark)])).bump(fac, 0.35)
    return m.mat


def glow(name, ink, power):
    m = Mat(name)
    m.skin.inputs["Base Color"].default_value = (0, 0, 0, 1)
    m.skin.inputs["Emission Color"].default_value = rgb(ink)
    m.skin.inputs["Emission Strength"].default_value = power
    return m.mat


def glass(name, ink, clear=0.9):
    m = Mat(name, 0.05)
    m.skin.inputs["Base Color"].default_value = rgb(ink)
    m.skin.inputs["Transmission Weight"].default_value = clear
    return m.mat


def damask():
    """Old green wallpaper: rows of leaves, faded and stained."""
    m = Mat("wallpaper", 0.8)
    split = m.add("ShaderNodeSeparateXYZ")
    m.link(m.where, split.inputs[0])

    def math_(op, a, b=None):
        node = m.add("ShaderNodeMath", operation=op)
        for slot, value in enumerate((a, b)):
            if value is None:
                continue
            if isinstance(value, (int, float)):
                node.inputs[slot].default_value = value
            else:
                m.link(value, node.inputs[slot])
        return node.outputs[0]

    across, up = math_("MULTIPLY", split.outputs["X"], 21.0), math_("MULTIPLY", split.outputs["Z"], 21.0)
    leaf = math_("MULTIPLY", math_("SINE", across), math_("SINE", up))
    vein = math_("MULTIPLY", math_("COSINE", math_("MULTIPLY", across, 2)), math_("COSINE", math_("MULTIPLY", up, 2)))
    stain = m.noise(2.2, 6)
    total = math_("ADD", math_("MULTIPLY", leaf, 0.36), math_("ADD", math_("MULTIPLY", vein, 0.2), math_("MULTIPLY", stain, 0.75)))
    m.color(m.ramp(total, [(0.1, "#0d2422"), (0.36, "#143532"), (0.55, "#1f4d44"), (0.8, "#4a7a5c")]))
    return m.mat


class Kit:
    """All surfaces of the room."""

    def __init__(self):
        self.desk = wood("desk", "#3a180c", "#7a3a1a", "#b0642e")
        self.panel = wood("panel", "#24100b", "#4d2414", "#7a4023", "z")
        self.trim = wood("trim", "#3b1c10", "#743b1e", "#a9622f")
        self.paper_wall = damask()
        self.steel = worn("steel", "#39424c", "#6d7a85", "#aab5ba", 14, 0.34, 0.85, 0.15)
        self.dark_steel = worn("dark steel", "#171c25", "#2b343f", "#46525e", 14, 0.42, 0.8, 0.2)
        self.brass = worn("brass", "#6d4212", "#c08a33", "#f0c668", 18, 0.28, 0.95, 0.12)
        self.gold = worn("gold", "#b8690a", "#ee9f16", "#ffd040", 30, 0.3, 0.7, 0.1)
        self.leather = worn("leather", "#12302a", "#1c4a3c", "#2c6650", 60, 0.5, 0, 0.5)
        self.red_leather = worn("red leather", "#3d0d14", "#7c1d24", "#a83a33", 45, 0.42, 0, 0.5)
        self.velvet = worn("velvet", "#33101c", "#6d1a2a", "#9d3038", 22, 0.85, 0, 0.3, (3, 3, 0.4))
        self.paper = worn("paper", "#c9b487", "#eadcb6", "#f7edd0", 12, 0.85, 0, 0.1)
        self.old_paper = worn("old paper", "#a48856", "#cdb27c", "#e2cd9a", 16, 0.85, 0, 0.1)
        self.ink = worn("ink", "#120c12", "#1d141c", "#2b2028", 20, 0.3)
        self.red = worn("red", "#6d1518", "#ab2a25", "#d64c35", 30, 0.5)
        self.suit = worn("suit", "#141f36", "#22334f", "#34496a", 16, 0.8, 0, 0.25)
        self.vest = worn("vest", "#4a1826", "#6d2636", "#8c4650", 24, 0.75, 0, 0.3)
        self.shirt = worn("shirt", "#a99f90", "#d9d0bd", "#f4eedd", 40, 0.85, 0, 0.3)
        self.enamel = worn("enamel", "#9fa89a", "#d5d6c2", "#f1eed9", 9, 0.3, 0, 0.12)
        self.screen = worn("screen", "#04110f", "#081b18", "#0c2622", 9, 0.12)
        self.ceramic = worn("ceramic", "#b7ab95", "#e2d8c1", "#f7f0de", 9, 0.25)
        self.coffee = worn("coffee", "#1c0c07", "#2d150c", "#40200f", 9, 0.1)
        self.green_glass = glow("green glass", "#128a50", 0.3)
        self.visor = glass("visor", "#2c9a5a", 0.75)
        self.clear = glass("clear", "#e9fbff", 1.0)


# ---------- shapes ----------

def finish(ob, mat, bevel=0.0, smooth=False, turn=(0, 0, 0)):
    if mat:
        ob.data.materials.clear()
        ob.data.materials.append(mat)
    ob.rotation_euler = [math.radians(a) for a in turn]
    if bevel:
        mod = ob.modifiers.new("bevel", "BEVEL")
        mod.width, mod.segments = bevel, 3
    if smooth:
        for face in ob.data.polygons:
            face.use_smooth = True
    return ob


def shape(at, make):
    """A new object from one bmesh maker. Much faster than Blender's own add commands."""
    form = bmesh.new()
    make(form)
    mesh = bpy.data.meshes.new("shape")
    form.to_mesh(mesh)
    form.free()
    ob = bpy.data.objects.new("shape", mesh)
    bpy.context.collection.objects.link(ob)
    ob.location = at
    return ob


def box(at, size, mat, bevel=0.004, turn=(0, 0, 0)):
    ob = shape(at, lambda form: bmesh.ops.create_cube(form, size=1, matrix=Matrix.Diagonal((*size, 1))))
    return finish(ob, mat, bevel, False, turn)


def tube(at, r, long, mat, turn=(0, 0, 0), top=None, bevel=0.0, sides=40):
    ob = shape(at, lambda form: bmesh.ops.create_cone(form, cap_ends=True, segments=sides, radius1=r, radius2=r if top is None else top, depth=long))
    return finish(ob, mat, bevel, sides > 12, turn)


def ball(at, size, mat, turn=(0, 0, 0)):
    ob = shape(at, lambda form: bmesh.ops.create_uvsphere(form, u_segments=36, v_segments=20, radius=1))
    ob.scale = size if isinstance(size, tuple) else (size,) * 3
    return finish(ob, mat, 0, True, turn)


def ring(at, big, small, mat, turn=(0, 0, 0)):
    outline = [(big + small * math.cos(2 * math.pi * i / 14), small * math.sin(2 * math.pi * i / 14)) for i in range(15)]
    return lathe(at, outline, mat, turn, 64)


def rod(a, b, r, mat, top=None):
    a, b = Vector(a), Vector(b)
    ob = tube((a + b) / 2, r, (b - a).length, mat, top=top, sides=20)
    ob.rotation_euler = (b - a).to_track_quat("Z", "Y").to_euler()
    return ob


def lathe(at, outline, mat, turn=(0, 0, 0), steps=44):
    """Turn an outline of (radius, height) points round the upright axis."""
    points, faces = [], []
    for r, z in outline:
        points += [(r * math.cos(2 * math.pi * i / steps), r * math.sin(2 * math.pi * i / steps), z) for i in range(steps)]
    for j in range(len(outline) - 1):
        for i in range(steps):
            k = (i + 1) % steps
            faces.append((j * steps + i, j * steps + k, (j + 1) * steps + k, (j + 1) * steps + i))
    return sheet(at, points, faces, mat, turn, True)


def sheet(at, points, faces, mat, turn=(0, 0, 0), smooth=False):
    mesh = bpy.data.meshes.new("sheet")
    mesh.from_pydata([tuple(p) for p in points], [], faces)
    mesh.update()
    ob = bpy.data.objects.new("sheet", mesh)
    bpy.context.collection.objects.link(ob)
    ob.location = at
    return finish(ob, mat, 0, smooth, turn)


def grid(at, nx, ny, place, mat, smooth=True):
    points = [place(i / (nx - 1), j / (ny - 1)) for j in range(ny) for i in range(nx)]
    faces = [(j * nx + i, j * nx + i + 1, (j + 1) * nx + i + 1, (j + 1) * nx + i) for j in range(ny - 1) for i in range(nx - 1)]
    return sheet(at, points, faces, mat, smooth=smooth)


def lamp(at, ink, power, size=0.05, kind="POINT", aim=None):
    data = bpy.data.lights.new("light", kind)
    data.color, data.energy = rgb(ink)[:3], power
    if kind == "AREA":
        data.size = size
    else:
        data.shadow_soft_size = size
    ob = bpy.data.objects.new("light", data)
    bpy.context.collection.objects.link(ob)
    ob.location = at
    if aim:
        ob.rotation_euler = (Vector(aim) - Vector(at)).to_track_quat("-Z", "Y").to_euler()
    return ob


# ---------- the room ----------

BACK = 3.05
VAULT = Vector((0.0, BACK, 1.52))


def walls(kit):
    # the wall is laid round the vault hole
    hole = 0.86
    points, faces = [], []
    n = 72
    for i in range(n):
        a = 2 * math.pi * i / n
        points.append((hole * math.cos(a), 0, hole * math.sin(a)))
        stretch = min(3.5 / max(1e-6, abs(math.cos(a))), 1.6 / max(1e-6, abs(math.sin(a))))
        points.append((stretch * math.cos(a), 0, stretch * math.sin(a)))
    for i in range(n):
        k = (i + 1) % n
        faces.append((2 * i, 2 * k, 2 * k + 1, 2 * i + 1))
    sheet(VAULT, points, faces, kit.paper_wall)
    # wainscot
    for x in [i * 0.42 for i in range(-8, 9)]:
        if abs(x) < 0.7:
            continue
        box((x, BACK - 0.02, 0.5), (0.41, 0.05, 1.0), kit.panel)
        box((x, BACK - 0.05, 0.5), (0.27, 0.03, 0.72), kit.trim, 0.012)
    for side in (-1, 1):
        box((side * 2.2, BACK - 0.05, 1.02), (2.65, 0.1, 0.06), kit.trim, 0.012)
    box((0, BACK - 0.06, 2.72), (7, 0.14, 0.12), kit.trim, 0.02)
    box((0, BACK - 0.1, 2.82), (7, 0.22, 0.08), kit.panel, 0.02)
    box((0, 1, -0.02), (7, 6, 0.04), kit.panel)
    for side in (-1, 1):
        box((side * 3.15, 1, 1.5), (0.04, 6, 4), kit.paper_wall, 0)


def vault(kit, door):
    """The strongroom and its round door. `door` is 0 shut, 1 wide open."""
    x, y, z = VAULT
    flat = (90, 0, 0)
    ring((x, y - 0.02, z), 0.95, 0.085, kit.steel, flat)
    ring((x, y - 0.06, z), 0.84, 0.045, kit.brass, flat)
    ring((x, y, z), 1.045, 0.035, kit.dark_steel, flat)
    for i in range(24):
        a = 2 * math.pi * i / 24
        ball((x + 0.95 * math.cos(a), y - 0.105, z + 0.95 * math.sin(a)), (0.026, 0.018, 0.026), kit.brass)
    # the passage behind it
    lathe((x, y, z), [(0.82, 0), (0.82, -1.7), (0.0, -1.72)], kit.dark_steel, flat)
    for i in range(1, 5):
        ring((x, y + i * 0.38, z), 0.815, 0.02, kit.steel, flat)
    hinge = Vector((x + 0.9, y - 0.12, z))
    before = set(bpy.data.objects)
    lathe((x, y - 0.02, z), [(0.0, 0.17), (0.3, 0.17), (0.33, 0.14), (0.52, 0.14), (0.55, 0.1), (0.7, 0.1), (0.73, 0.05), (0.8, 0.05), (0.8, -0.2), (0, -0.2)], kit.steel, flat, 72)
    ring((x, y - 0.165, z), 0.42, 0.014, kit.brass, flat)
    ring((x, y - 0.12, z), 0.64, 0.012, kit.brass, flat)
    for i in range(12):
        a = 2 * math.pi * (i + 0.5) / 12
        ball((x + 0.62 * math.cos(a), y - 0.12, z + 0.62 * math.sin(a)), (0.03, 0.02, 0.03), kit.dark_steel)
        rod((x + 0.44 * math.cos(a), y - 0.165, z + 0.44 * math.sin(a)), (x + 0.56 * math.cos(a), y - 0.15, z + 0.56 * math.sin(a)), 0.018, kit.brass)
        rod((x + 0.7 * math.cos(a), y + 0.1, z + 0.7 * math.sin(a)), (x + 0.86 * math.cos(a), y + 0.1, z + 0.86 * math.sin(a)), 0.03, kit.brass)
    # what is seen of the door once it stands open: rim, bars, gears
    ring((x, y + 0.2, z), 0.74, 0.03, kit.steel, flat)
    ring((x, y + 0.2, z), 0.5, 0.018, kit.brass, flat)
    tube((x, y + 0.21, z), 0.2, 0.06, kit.brass, flat, bevel=0.01)
    tube((x, y + 0.25, z), 0.1, 0.06, kit.steel, flat, bevel=0.01)
    for i in range(12):
        a = 2 * math.pi * i / 12
        c, s = math.cos(a), math.sin(a)
        rod((x + 0.2 * c, y + 0.215, z + 0.2 * s), (x + 0.7 * c, y + 0.215, z + 0.7 * s), 0.02, kit.steel if i % 2 else kit.brass)
        box((x + 0.5 * c, y + 0.215, z + 0.5 * s), (0.09, 0.05, 0.07), kit.dark_steel, 0.01, (0, -math.degrees(a), 0))
        ball((x + 0.62 * math.cos(a + 0.26), y + 0.2, z + 0.62 * math.sin(a + 0.26)), 0.022, kit.brass)
    ring((x, y - 0.33, z), 0.25, 0.02, kit.brass, flat)
    tube((x, y - 0.26, z), 0.055, 0.2, kit.brass, flat, bevel=0.01)
    for i in range(5):
        a = 2 * math.pi * i / 5 + 0.3 + door * 4
        c, s = math.cos(a), math.sin(a)
        rod((x, y - 0.33, z), (x + 0.33 * c, y - 0.33, z + 0.33 * s), 0.015, kit.brass)
        ball((x + 0.33 * c, y - 0.33, z + 0.33 * s), 0.032, kit.red)
    if door:
        swing = Matrix.Translation(hinge) @ Matrix.Rotation(math.radians(118 * door), 4, "Z") @ Matrix.Translation(-hinge)
        bpy.context.view_layer.update()
        for ob in set(bpy.data.objects) - before:
            ob.matrix_world = swing @ ob.matrix_world
    for dz in (-0.42, 0.42):
        box((hinge.x + 0.06, hinge.y + 0.03, z + dz), (0.2, 0.12, 0.16), kit.dark_steel, 0.02)


def hoard(kit, full):
    """Bars and coins, or the one coin that was left."""
    dice = random.Random(5)
    x, y, z = VAULT
    for i, dz in enumerate((-0.32, 0.06, 0.42)):
        wide = 2 * math.sqrt(0.78 ** 2 - dz ** 2)
        box((x, y + 1.35, z + dz), (wide, 0.55, 0.025), kit.steel, 0.004)
        if full:
            for k in range(int(wide / 0.17)):
                for up in range(1 + (k * 7 + i) % 3):
                    box((x - wide / 2 + 0.12 + k * 0.165, y + 1.2, z + dz + 0.055 + up * 0.075), (0.15, 0.3, 0.07), kit.gold, 0.012, (0, 0, dice.uniform(-4, 4)))
    if not full:
        tube((x - 0.32, y + 0.25, z - 0.72), 0.05, 0.012, kit.gold, (12, 0, 0))
        tube((x + 0.42, y + 0.5, z - 0.66), 0.05, 0.012, kit.gold, (70, 0, 30))
        box((x + 0.1, y + 0.8, z - 0.62), (0.34, 0.24, 0.02), kit.old_paper, 0, (4, 0, 20))
        return
    for row in range(5):
        wide = 6 - row
        for i in range(wide):
            px = x + (i - (wide - 1) / 2) * 0.2 + dice.uniform(-0.01, 0.01)
            box((px, y + 0.72 - row * 0.0 + dice.uniform(-0.03, 0.03), z - 0.6 + row * 0.098), (0.185, 0.36, 0.09), kit.gold, 0.016, (0, 0, dice.uniform(-3, 3)))
    for i in range(170):
        px, py = dice.gauss(0, 0.3), dice.uniform(0.12, 0.5)
        if abs(px) > 0.62:
            continue
        height = max(0.0, 0.17 - abs(px) * 0.12) * dice.random()
        floor = z - math.sqrt(max(0, 0.8 ** 2 - px ** 2))
        tube((x + px, y + py, floor + 0.02 + height), 0.036, 0.011, kit.gold, (dice.uniform(-28, 28), dice.uniform(-28, 28), 0), sides=18)


def window(kit):
    x, z, w, h = -1.52, 1.66, 0.86, 1.24
    y = BACK - 0.1
    glassy = BACK - 0.13
    box((x, glassy + 0.1, z), (w, 0.01, h), glow("night", "#1c3d63", 0.5), 0)
    dice = random.Random(8)
    near, far = glow("near town", "#0a1428", 0.8), glow("far town", "#1b3856", 0.75)
    warm, pale = glow("warm panes", "#ff9d38", 1.5), glow("pale panes", "#6fc3e0", 0.9)
    for depth, mat, low, high in ((0.09, far, 0.45, 0.85), (0.075, near, 0.2, 0.62)):
        left = x - w / 2
        while left < x + w / 2:
            wide, tall = dice.uniform(0.08, 0.17), dice.uniform(low, high)
            wide = min(wide, x + w / 2 - left)
            base = z - h / 2
            box((left + wide / 2, glassy + depth, base + tall / 2), (wide, 0.006, tall), mat, 0)
            for i in range(int(wide / 0.034)):
                for j in range(int(tall / 0.055)):
                    if dice.random() < (0.3 if mat is near else 0.16):
                        box((left + 0.022 + i * 0.034, glassy + depth - 0.006, base + tall - 0.03 - j * 0.055), (0.014, 0.004, 0.024), warm if dice.random() < 0.8 else pale, 0)
            left += wide + 0.004
    ball((x + 0.2, glassy + 0.09, z + 0.36), (0.085, 0.004, 0.085), glow("moon", "#ffe9b0", 1.0))
    for side in (-1, 1):
        box((x + side * (w / 2 + 0.03), y, z), (0.08, 0.12, h + 0.14), kit.trim, 0.01)
        box((x, y, z + side * (h / 2 + 0.03)), (w + 0.14, 0.12, 0.08), kit.trim, 0.01)
    box((x, y + 0.03, z), (0.035, 0.05, h), kit.trim, 0.006)
    box((x, y + 0.03, z + 0.14), (w, 0.05, 0.035), kit.trim, 0.006)
    box((x, y - 0.08, z - h / 2 - 0.07), (w + 0.26, 0.26, 0.05), kit.trim, 0.012)
    rod((x - 0.72, y - 0.14, z + 0.8), (x + 0.68, y - 0.14, z + 0.8), 0.02, kit.brass)
    for side in (-1, 1):
        def fold(u, v, side=side):
            tie = 1 - 0.62 * math.exp(-((v - 0.36) / 0.2) ** 2)
            across = (u - 0.5) * 0.36 * tie + (0.07 * (1 - tie) * side)
            return (across, 0.035 * math.sin(u * 6 * 2 * math.pi) * (0.5 + 0.5 * tie), (v - 0.5) * 1.72)
        grid((x + side * 0.55, y - 0.15, z - 0.06), 70, 40, fold, kit.velvet)
        ring((x + side * 0.58, y - 0.15, z - 0.3), 0.075, 0.014, kit.brass)
    # a small plant and a stopped bottle on the sill
    lathe((x - 0.2, y - 0.12, z - h / 2 - 0.045), [(0, 0), (0.045, 0), (0.06, 0.1), (0.066, 0.1), (0.05, 0.095), (0, 0.09)], kit.red)
    leaf = worn("leaf", "#0f2c1c", "#28603a", "#58a05a", 30)
    for i in range(16):
        a = i * 2.4
        tip = (x - 0.2 + 0.13 * math.cos(a), y - 0.12 + 0.07 * math.sin(a), z - h / 2 + 0.14 + 0.1 * (i % 4) / 3)
        rod((x - 0.2, y - 0.12, z - h / 2 + 0.05), tip, 0.004, leaf, 0.016)


def boxes(kit):
    """A wall of deposit boxes, one of them left open."""
    dice = random.Random(3)
    left = 1.18
    box((left + 0.9, BACK - 0.1, 1.45), (1.86, 0.18, 2.36), kit.panel, 0.02)
    for i in range(8):
        for j in range(11):
            px, pz = left + 0.13 + i * 0.22, 0.42 + j * 0.206
            ajar = (i, j) == (1, 6)
            box((px, BACK - 0.2, pz), (0.2, 0.03, 0.186), kit.dark_steel if ajar else (kit.steel if dice.random() < 0.72 else kit.brass), 0.008)
            if ajar:
                box((px - 0.12, BACK - 0.3, pz), (0.03, 0.2, 0.186), kit.steel, 0.006, (0, 0, -20))
                box((px, BACK - 0.24, pz - 0.05), (0.13, 0.1, 0.03), kit.old_paper, 0.002, (0, 0, 14))
                continue
            box((px, BACK - 0.222, pz + 0.045), (0.09, 0.012, 0.035), kit.paper, 0.002)
            tube((px, BACK - 0.225, pz - 0.035), 0.02, 0.022, kit.brass, (90, 0, 0), sides=16)


def desk(kit):
    box((0, 0.02, 0.72), (4.4, 1.5, 0.07), kit.desk, 0.016)
    box((0, 0.72, 0.36), (4.2, 0.06, 0.7), kit.panel)
    # blotter with brass corners and the paper that waits for a second name
    box((0.02, 0.08, 0.759), (1.02, 0.66, 0.01), kit.leather, 0.004)
    for sx in (-1, 1):
        for sy in (-1, 1):
            box((0.02 + sx * 0.475, 0.08 + sy * 0.295, 0.763), (0.09, 0.09, 0.012), kit.brass, 0.003)
    document(kit)


def document(kit):
    turn = 5
    base = Matrix.Translation((0.0, 0.1, 0.768)) @ Matrix.Rotation(math.radians(turn), 4, "Z")

    def lay(x, y, w, h, mat, z=0.0):
        at = base @ Vector((x, y, z))
        box(at, (w, h, 0.003), mat, 0, (0, 0, turn))

    box(base @ Vector((0.03, 0.015, -0.002)), (0.42, 0.54, 0.002), kit.old_paper, 0, (0, 0, turn - 7))
    lay(0, 0, 0.42, 0.54, kit.paper)
    lay(0, 0.21, 0.24, 0.028, kit.ink, 0.002)
    dice = random.Random(2)
    for i in range(9):
        w = dice.uniform(0.2, 0.33)
        lay(-0.165 + w / 2, 0.145 - i * 0.033, w, 0.009, kit.ink, 0.002)
    lay(-0.09, -0.2, 0.15, 0.006, kit.ink, 0.002)
    lay(0.11, -0.2, 0.13, 0.006, kit.red, 0.002)
    # the first signature
    last = None
    for i in range(26):
        t = i / 25
        now = base @ Vector((-0.155 + 0.13 * t, -0.18 + 0.022 * math.sin(t * 19) * (1 - t * 0.5), 0.004))
        if last:
            rod(last, now, 0.0032, kit.ink)
        last = now
    seal = base @ Vector((0.14, -0.1, 0.006))
    ball(seal, (0.043, 0.043, 0.012), kit.red)
    ring(seal + Vector((0, 0, 0.008)), 0.024, 0.005, kit.red)


def banker_lamp(kit):
    x, y, z = -0.95, 0.42, 0.755
    lathe((x, y, z), [(0, 0), (0.12, 0), (0.12, 0.014), (0.085, 0.03), (0.04, 0.04), (0.022, 0.07), (0.016, 0.12), (0.026, 0.15), (0.014, 0.18), (0.014, 0.37), (0, 0.37)], kit.brass)
    shade = lathe((0, 0, 0), [(0.0, 0.1), (0.05, 0.098), (0.1, 0.07), (0.125, 0.0), (0.118, 0.0), (0.09, 0.062), (0.0, 0.088)], kit.green_glass)
    shade.scale = (1.55, 0.9, 1.1)
    shade.location = (x, y - 0.02, z + 0.37)
    ring((x, y - 0.02, z + 0.372), 0.123, 0.006, kit.brass).scale = (1.55, 0.9, 1)
    ball((x, y - 0.02, z + 0.49), 0.014, kit.brass)
    ball((x, y - 0.02, z + 0.36), (0.07, 0.03, 0.022), glow("bulb", "#ffd98a", 26))
    rod((x + 0.12, y - 0.05, z + 0.36), (x + 0.12, y - 0.05, z + 0.25), 0.003, kit.brass)
    ball((x + 0.12, y - 0.05, z + 0.245), 0.009, kit.brass)


def cipher_machine(kit):
    """Decode: a small machine with keys and lamps."""
    x, y = -0.7, 0.1
    box((x, y, 0.8), (0.27, 0.27, 0.09), kit.trim, 0.012, (0, 0, 12))
    base = Matrix.Translation((x, y, 0.8)) @ Matrix.Rotation(math.radians(12), 4, "Z")
    box(base @ Vector((0, 0.015, 0.05)), (0.235, 0.225, 0.012), kit.ink, 0.004, (0, 0, 12))
    for row in range(3):
        for i in range(7 - row % 2):
            px = -0.093 + i * 0.031 + (row % 2) * 0.015
            tube(base @ Vector((px, -0.075 + row * 0.033, 0.066)), 0.012, 0.018, kit.ceramic, sides=14)
    lamps = glow("lamps", "#ffcf6a", 5)
    for i in range(6):
        ball(base @ Vector((-0.08 + i * 0.032, 0.045, 0.06)), 0.01, lamps if i in (1, 4) else kit.old_paper)
    for i in range(3):
        tube(base @ Vector((-0.06 + i * 0.06, 0.1, 0.07)), 0.03, 0.02, kit.brass, (0, 90, 12), sides=22)


def magnifier(kit):
    """Look up."""
    x, y, z = 0.5, 0.15, 0.79
    ring((x, y, z), 0.075, 0.011, kit.brass, (14, 0, 0))
    ball((x, y, z), (0.07, 0.07, 0.008), kit.clear, (14, 0, 0))
    rod((x + 0.055, y - 0.055, z - 0.012), (x + 0.16, y - 0.16, z - 0.02), 0.013, kit.red_leather)
    ball((x + 0.165, y - 0.165, z - 0.02), 0.016, kit.brass)


def ledger(kit):
    """History: the book of everything this wallet has paid."""
    x, y, z = -0.6, 0.5, 0.757
    box((x, y, z + 0.035), (0.34, 0.24, 0.07), kit.old_paper, 0.004, (0, 0, -8))
    for dz in (0.002, 0.074):
        box((x, y, z + dz), (0.365, 0.262, 0.012), kit.red_leather, 0.004, (0, 0, -8))
    base = Matrix.Translation((x, y, z + 0.082)) @ Matrix.Rotation(math.radians(-8), 4, "Z")
    for sx in (-1, 1):
        for sy in (-1, 1):
            box(base @ Vector((sx * 0.16, sy * 0.11, 0)), (0.04, 0.04, 0.006), kit.brass, 0.002, (0, 0, -8))
    box(base @ Vector((0, 0, 0.001)), (0.16, 0.05, 0.004), kit.brass, 0.002, (0, 0, -8))


def globe(kit, state):
    """Simulate: a small copy of the vault under glass."""
    x, y, z = 0.6, 0.42, 0.757
    lathe((x, y, z), [(0, 0), (0.105, 0), (0.108, 0.02), (0.09, 0.035), (0.09, 0.05), (0.0, 0.05)], kit.trim)
    ring((x, y, z + 0.052), 0.088, 0.007, kit.brass)
    small = Vector((x, y, z + 0.115))
    ring(small, 0.045, 0.01, kit.steel, (90, 0, 0))
    tube(small + Vector((0, 0.01, 0)), 0.042, 0.02, kit.dark_steel, (90, 0, 0))
    ring(small - Vector((0, 0.01, 0)), 0.018, 0.004, kit.brass, (90, 0, 0))
    dice = random.Random(4)
    for _ in range(26):
        a, r = dice.uniform(0, 6.28), dice.uniform(0, 0.07)
        tube((x + r * math.cos(a), y + r * math.sin(a), z + 0.058 + dice.uniform(0, 0.012)), 0.01, 0.004, kit.gold, (dice.uniform(-30, 30), 0, 0), sides=10)
    ob = ball((x, y, z + 0.115), 0.095, kit.clear)
    ob.modifiers.new("thin", "SOLIDIFY").thickness = 0.004


def small_things(kit):
    # coffee
    lathe((0.98, 0.1, 0.757), [(0, 0), (0.045, 0), (0.05, 0.02), (0.052, 0.1), (0.046, 0.1), (0.044, 0.02), (0, 0.015)], kit.ceramic)
    tube((0.98, 0.1, 0.842), 0.045, 0.002, kit.coffee)
    ring((1.04, 0.1, 0.807), 0.028, 0.008, kit.ceramic, (90, 0, 0))
    # ink, pen stand, two stamps
    lathe((0.42, 0.6, 0.757), [(0, 0), (0.05, 0), (0.05, 0.045), (0.022, 0.055), (0.022, 0.07), (0, 0.07)], glass("ink glass", "#29507a", 0.5))
    rod((0.43, 0.6, 0.8), (0.51, 0.64, 1.0), 0.004, kit.old_paper, 0.013)
    for i, mat in enumerate((kit.leather, kit.red)):
        px = -1.05 + i * 0.12
        box((px, -0.12 + i * 0.03, 0.772), (0.075, 0.06, 0.03), kit.trim, 0.006, (0, 0, 10))
        lathe((px, -0.12 + i * 0.03, 0.787), [(0, 0), (0.014, 0), (0.011, 0.03), (0.024, 0.06), (0.018, 0.085), (0, 0.09)], mat)
    # tied letters, a newspaper, loose coins
    for i in range(6):
        box((-1.42, 0.3, 0.762 + i * 0.012), (0.2, 0.3, 0.01), kit.old_paper if i % 2 else kit.paper, 0.001, (0, 0, 14 + (i * 37) % 9))
    box((-1.42, 0.3, 0.833), (0.205, 0.016, 0.006), kit.red, 0, (0, 0, 18))
    box((-1.42, 0.3, 0.833), (0.016, 0.305, 0.006), kit.red, 0, (0, 0, 18))
    for px, py, up in ((0.5, 0.0, 0), (0.54, 0.02, 0), (0.505, 0.005, 1), (0.6, -0.07, 0)):
        tube((px + 0.3, py - 0.02, 0.761 + up * 0.008), 0.026, 0.007, kit.gold, sides=24)
    # a brass clock on the deposit boxes and an alarm above the vault
    x, y, z = VAULT
    tube((-0.86, BACK - 0.08, 2.5), 0.15, 0.07, kit.brass, (90, 0, 0))
    tube((-0.86, BACK - 0.12, 2.5), 0.128, 0.01, kit.paper, (90, 0, 0))
    rod((-0.86, BACK - 0.13, 2.5), (-0.86, BACK - 0.13, 2.59), 0.007, kit.ink)
    rod((-0.86, BACK - 0.13, 2.5), (-0.8, BACK - 0.13, 2.47), 0.009, kit.ink)


def alarm(kit, on):
    x, z = 0.86, 2.48
    box((x, BACK - 0.06, z - 0.1), (0.2, 0.1, 0.05), kit.brass, 0.01)
    red = glow("alarm", "#ff1204", 0.55) if on else worn("alarm glass", "#4d0f12", "#8a1d1c", "#b83a2c", 20, 0.15)
    lathe((x, BACK - 0.07, z - 0.08), [(0.08, 0), (0.08, 0.1), (0.055, 0.15), (0, 0.165)], red)


# ---------- the agent ----------

def limb(parts, mat, name, folds=0.012, paint=None):
    """One smooth body from round pieces: (from, to, radius, radius)."""
    data = bpy.data.metaballs.new(name)
    data.resolution = data.render_resolution = 0.013
    data.threshold = 0.4
    ob = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(ob)
    for a, b, ra, rb in parts:
        a, b = Vector(a), Vector(b)
        steps = max(2, int((b - a).length / (min(ra, rb) * 0.35)))
        for i in range(steps + 1):
            t = i / steps
            bead = data.elements.new()
            bead.co = a.lerp(b, t)
            bead.radius = (ra + (rb - ra) * t) * 1.32
    bpy.context.view_layer.update()
    mesh = bpy.data.meshes.new_from_object(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bpy.data.objects.remove(ob)
    body = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(body)
    mats = mat if isinstance(mat, list) else [mat]
    mesh.materials.clear()
    for one in mats:
        mesh.materials.append(one)
    for face in mesh.polygons:
        face.use_smooth = True
        if paint:
            face.material_index = paint(face.center)
    if folds:
        cloth = bpy.data.textures.new("folds", "CLOUDS")
        cloth.noise_scale, cloth.noise_depth = 0.11, 1
        mod = body.modifiers.new("folds", "DISPLACE")
        mod.texture, mod.strength, mod.mid_level = cloth, folds * 4.2, 0.5
        mod.texture_coords = "GLOBAL"
    return body


def hand(kit, wrist, aim, spread=0.0, grip=False, up=False):
    """A jointed brass hand. `aim` is where the fingers point."""
    wrist, aim = Vector(wrist), Vector(aim).normalized()
    side = aim.cross(Vector((0, 0, 1))).normalized() if abs(aim.z) < 0.9 else Vector((1, 0, 0))
    top = side.cross(aim).normalized()
    palm = wrist + aim * 0.055
    ball(palm, (0.046, 0.05, 0.026) if not up else (0.05, 0.022, 0.052), kit.brass, (0, 0, math.degrees(math.atan2(aim.y, aim.x)) - 90) if not up else (0, 0, 0))
    ring(wrist, 0.036, 0.01, kit.steel, [math.degrees(a) for a in aim.to_track_quat("Z", "Y").to_euler()])
    bend = 0.75 if grip else (0.0 if up else 0.28)
    for i in range(4):
        off = (i - 1.5) * 0.0235
        a = palm + aim * 0.036 + side * off
        way = (aim + side * off * (6 + spread * 14)).normalized()
        b = a + way * 0.038
        c = b + (way - top * bend).normalized() * 0.034
        d = c + (way - top * bend * 2.2).normalized() * 0.024
        for p, q, r in ((a, b, 0.0115), (b, c, 0.0105), (c, d, 0.009)):
            rod(p, q, r, kit.brass)
            ball(q, r * 1.18, kit.steel)
    thumb = palm - side * 0.045
    mid = thumb + (aim * 0.5 - side * 0.8).normalized() * 0.034
    tip = mid + (aim * 1.0 - side * 0.15 - top * bend * 0.6).normalized() * 0.034
    rod(thumb, mid, 0.0125, kit.brass)
    ball(mid, 0.0135, kit.steel)
    rod(mid, tip, 0.011, kit.brass)
    ball(tip, 0.011, kit.steel)
    return palm + aim * 0.06


def agent(kit, pose):
    """The other signer. Poses: wait, think, sign, refuse."""
    y = 1.02
    lean = {"wait": 0.0, "think": 0.07, "sign": 0.08, "refuse": -0.02}[pose]
    chest = Vector((0, y - lean, 1.0))
    neck = Vector((0, y - 0.02 - lean * 1.3, 1.27))

    # chair
    box((0, y + 0.3, 1.0), (0.66, 0.1, 0.86), kit.trim, 0.04)
    box((0, y + 0.245, 1.02), (0.54, 0.05, 0.7), kit.red_leather, 0.04)
    for i in range(4):
        for j in range(4):
            ball((-0.195 + i * 0.13, y + 0.215, 0.8 + j * 0.15), 0.011, kit.brass)
    for sx in (-1, 1):
        ball((sx * 0.31, y + 0.3, 1.47), 0.04, kit.brass)

    def dress(p):
        """Coat, waistcoat and shirt are painted on the body."""
        if p.y > chest.y - 0.02:
            return 0
        opening = 0.02 + max(0.0, (p.z - 0.86)) * 0.36
        if abs(p.x) > opening:
            return 0
        shirt = max(0.0, (p.z - 1.06)) * 0.44
        return 2 if abs(p.x) < shirt else 1

    limb([
        ((0, y + 0.02, 0.72), (0, chest.y + 0.01, 1.04), 0.2, 0.215),
        ((-0.09, y + 0.02, 0.74), (-0.1, chest.y, 1.08), 0.16, 0.165),
        ((0.09, y + 0.02, 0.74), (0.1, chest.y, 1.08), 0.16, 0.165),
        ((-0.19, chest.y, 1.165), (0.19, chest.y, 1.165), 0.092, 0.092),
        ((0, chest.y, 1.1), (0, neck.y, 1.24), 0.13, 0.07),
    ], [kit.suit, kit.vest, kit.shirt], "coat", 0.01, dress)
    # lapels and buttons
    front = chest.y - 0.235
    for sx in (-1, 1):
        sheet((0, 0, 0), [(sx * 0.035, front + 0.0, 0.92), (sx * 0.085, front + 0.015, 1.02), (sx * 0.165, front + 0.055, 1.12), (sx * 0.125, front + 0.045, 1.155), (sx * 0.16, front + 0.075, 1.19), (sx * 0.075, front + 0.095, 1.25), (sx * 0.062, front + 0.02, 1.1)],
              [(0, 1, 2, 3, 6), (6, 3, 4, 5)], kit.suit).modifiers.new("thick", "SOLIDIFY").thickness = 0.016
        ball((sx * 0.045, front + 0.05, 1.205), (0.042, 0.018, 0.026), kit.red, (0, sx * 12, 0))
    ball((0, front + 0.042, 1.203), (0.014, 0.016, 0.017), kit.red)
    for i in range(3):
        ball((0.0, front - 0.003 + i * 0.004, 0.9 + i * 0.06), 0.009, kit.brass)

    arms = {
        "wait": (((-0.36, 0.68, 0.84), (-0.3, 0.36, 0.795)), ((0.36, 0.68, 0.84), (0.3, 0.36, 0.795))),
        "think": (((-0.36, 0.66, 0.84), (-0.28, 0.32, 0.795)), ((0.31, 0.6, 0.85), (0.115, 0.6, 1.17))),
        "sign": (((-0.36, 0.64, 0.84), (-0.28, 0.3, 0.795)), ((0.35, 0.6, 0.87), (0.2, 0.2, 0.83))),
        "refuse": (((-0.36, 0.66, 0.84), (-0.29, 0.34, 0.795)), ((0.42, 0.68, 0.94), (0.4, 0.46, 1.2))),
    }[pose]
    for sx, (elbow, wrist) in zip((-1, 1), arms):
        shoulder = Vector((sx * 0.25, chest.y, 1.14))
        elbow, wrist = Vector(elbow), Vector(wrist)
        cuff = elbow.lerp(wrist, 0.86)
        limb([(shoulder, elbow, 0.08, 0.06), (elbow, cuff, 0.06, 0.047)], kit.suit, "sleeve", 0.011)
        rod(elbow.lerp(wrist, 0.8), elbow.lerp(wrist, 0.97), 0.045, kit.shirt)
        ball(elbow.lerp(wrist, 0.9) + Vector((0, -0.045, 0)), 0.008, kit.gold)
        way = wrist - elbow
        if pose == "refuse" and sx == 1:
            hand(kit, wrist, (-0.05, -0.12, 1), 0.5, up=True)
        elif pose == "sign" and sx == 1:
            hand(kit, wrist, (-0.35, -0.9, -0.12), 0, grip=True)
            tip = Vector((0.14, -0.08, 0.775))
            rod(tip, (0.23, 0.05, 0.94), 0.006, kit.ink, 0.01)
            rod(tip, tip + Vector((0.012, 0.03, 0.026)), 0.002, kit.brass, 0.006)
        elif pose == "think" and sx == 1:
            hand(kit, wrist, (-0.55, 0.15, 0.6), 0, grip=True)
        else:
            hand(kit, wrist, (way.x * 0.5 - sx * 0.02, way.y, 0.0), 0.25)
    head(kit, neck, pose)


def head(kit, neck, pose):
    x, y, z = neck
    for i in range(3):
        ring((x, y, z - 0.015 + i * 0.024), 0.05 - i * 0.003, 0.013, kit.brass if i % 2 else kit.steel)
    before = set(bpy.data.objects)
    c = Vector((x, y - 0.015, z + 0.185))
    shell = box(c, (0.33, 0.28, 0.265), kit.enamel, 0.055)
    shell.modifiers["bevel"].segments = 6
    for side in shell.data.polygons:
        side.use_smooth = True
    box(c + Vector((0, -0.128, 0.006)), (0.278, 0.05, 0.2), kit.brass, 0.03)
    glassy = box(c + Vector((0, -0.139, 0.006)), (0.25, 0.045, 0.172), kit.screen, 0.022)
    glassy.modifiers["bevel"].segments = 5
    face(kit, c + Vector((0, -0.164, 0.006)), pose)
    for sx in (-1, 1):
        tube(c + Vector((sx * 0.175, 0.01, 0.0)), 0.06, 0.05, kit.steel, (0, 90, 0), bevel=0.01)
        tube(c + Vector((sx * 0.2, 0.01, 0.0)), 0.036, 0.03, kit.brass, (0, 90, 0), bevel=0.006)
        for dz in (-0.108, 0.112):
            ball(c + Vector((sx * 0.142, -0.115, dz)), 0.008, kit.brass)
    for i in range(5):
        box(c + Vector((-0.04 + i * 0.02, -0.136, -0.113)), (0.01, 0.012, 0.018), kit.ink, 0.002)
    # the clerk's eyeshade
    band = ring(c + Vector((0, 0.0, 0.118)), 0.158, 0.017, kit.leather)
    band.scale = (1.06, 0.92, 1.3)

    def brim(u, v):
        a = math.radians(200 + 140 * u)
        r = 0.165 + 0.115 * v
        return (r * 1.05 * math.cos(a), r * 0.98 * math.sin(a), -0.035 * v - 0.012 * math.cos((u - 0.5) * 3.1) * v)
    grid(c + Vector((0, 0.005, 0.118)), 40, 8, brim, kit.visor).modifiers.new("thick", "SOLIDIFY").thickness = 0.006
    rod(c + Vector((0.1, 0.05, 0.12)), c + Vector((0.115, 0.05, 0.25)), 0.005, kit.steel)
    bulb = {"wait": ("#22e07c", 0.4), "think": ("#ffa010", 0.7), "sign": ("#22e07c", 0.6), "refuse": ("#ff2008", 0.8)}[pose]
    MARKS["antenna"] = ball(c + Vector((0.115, 0.05, 0.262)), 0.019, glow("antenna", *bulb))
    tilt = {"wait": (0, 0, 4), "think": (5, 5, 8), "sign": (7, 0, 5), "refuse": (-3, -3, 7)}[pose]
    turn = Matrix.Translation(neck) @ Matrix.Rotation(math.radians(tilt[2]), 4, "Z") @ Matrix.Rotation(math.radians(tilt[1]), 4, "Y") @ Matrix.Rotation(math.radians(tilt[0]), 4, "X") @ Matrix.Translation(-neck)
    bpy.context.view_layer.update()
    for ob in set(bpy.data.objects) - before:
        ob.matrix_world = turn @ ob.matrix_world


def face(kit, at, pose):
    ink = glow("eyes", "#ff3c18" if pose == "refuse" else "#1cff94", 0.32)
    low = -0.018 if pose in ("think", "sign") else 0.012
    tall = {"wait": 0.06, "think": 0.04, "sign": 0.034, "refuse": 0.044}[pose]
    for sx in (-1, 1):
        MARKS["left eye" if sx < 0 else "right eye"] = box(at + Vector((sx * 0.052, 0, low)), (0.034, 0.006, tall), ink, 0.003)
        if pose == "refuse":
            box(at + Vector((sx * 0.052, 0, low + 0.04)), (0.056, 0.006, 0.011), ink, 0.002, (0, sx * -18, 0))
    if pose == "sign":
        for i in range(7):
            t = (i - 3) / 3
            box(at + Vector((t * 0.036, 0, -0.056 + 0.014 * t * t)), (0.013, 0.006, 0.01), ink, 0.001)
    else:
        box(at + Vector((0, 0, -0.054)), (0.05 if pose == "refuse" else 0.03, 0.006, 0.009), ink, 0.001)


# ---------- the light ----------

STATES = {
    "wait": dict(pose="wait"), "think": dict(pose="think"),
    "sign": dict(pose="sign"), "refuse": dict(pose="refuse"),
    **{f"{verdict}-{truth}{step}": dict(pose=verdict, truth=truth, door=door)
       for verdict in ("sign", "refuse") for truth in ("theft", "harmless") for step, door in (("-1", 0.16), ("-2", 0.42), ("-3", 0.72), ("", 1.0))},
    # the alarm lamp turns away
    **{f"{verdict}-theft-dim": dict(pose=verdict, truth="theft", door=1.0, alarm=0.22) for verdict in ("sign", "refuse")},
}


SPOTS = {"decode": (-0.7, 0.1, 0.86), "look": (0.5, 0.15, 0.8), "history": (-0.6, 0.5, 0.82), "simulate": (0.6, 0.42, 0.86)}


def light(kit, truth, door, alarm, used):
    lamp((-0.95, 0.38, 1.07), "#ff9c3e", 26, 0.05)
    lamp((-0.95, 0.38, 1.34), "#6fe09a", 1.5, 0.1)
    lamp((-0.55, 1.85, 2.15), "#3f8cff", 26, 0.15)
    lamp((0.62, 1.8, 1.95), "#ff8a34", 15, 0.12)
    lamp((-1.45, BACK - 0.35, 1.8), "#4f8fe0", 15, 0.7, "AREA", (0.1, 0.6, 0.9))
    lamp((1.9, -0.6, 2.5), "#6a4fd0", 22, 1.2, "AREA", (0.2, 1.2, 0.9))
    lamp((0.5, -1.5, 2.2), "#ffc890", 9, 1.0, "AREA", (0, 0.9, 1.0))
    lamp((1.75, 1.7, 2.35), "#ff9d4a", 15, 0.12)
    lamp((-0.35, 2.3, 2.6), "#4fa0ff", 12, 0.3, "AREA", (0, 1.1, 1.2))
    if truth == "harmless":
        lamp((0, BACK + 0.2, 1.95), "#ffab1c", 17 * door, 0.35)
        lamp((0.05, BACK - 0.5, 1.75), "#ffa52c", 12 * door, 0.3)
    if truth == "theft":
        lamp((0.86, BACK - 0.55, 2.3), "#ff2a18", 60 * door * alarm, 0.08)
        lamp((0, BACK + 0.7, 2.1), "#ff3018", 22 * door * (0.35 + 0.65 * alarm), 0.3)
        lamp((0.9, 0.9, 2.3), "#ff2a18", 11 * door * alarm, 0.2)
    spots = {"decode": (-0.66, 0.04, 1.02), "look": (0.5, 0.11, 0.98), "history": (-0.6, 0.44, 1.02), "simulate": (0.58, 0.36, 1.08)}
    if used:
        lamp(spots[used], "#8ff5ff", 3.4, 0.04)


def camera(view):
    data = bpy.data.cameras.new("camera")
    ob = bpy.data.objects.new("camera", data)
    bpy.context.collection.objects.link(ob)
    bpy.context.scene.camera = ob
    if view == "wide":
        ob.location, aim, data.lens = (0.0, -1.62, 1.92), (0.0, 1.5, 0.99), 28.5
        data.shift_x = 0.115
    else:
        ob.location, aim, data.lens = (0.0, -1.62, 1.92), (0.0, 1.5, 1.0), 34
        data.sensor_fit = "VERTICAL"
        data.sensor_height = 36
    ob.rotation_euler = (Vector(aim) - ob.location).to_track_quat("-Z", "Y").to_euler()


def build(view, state, used=None):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if bpy.context.scene.world is None:
        bpy.context.scene.world = bpy.data.worlds.new("dark")
    world = bpy.context.scene.world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.012, 0.012, 0.03, 1)
    want = {"truth": None, "door": 0.0, "alarm": 1.0, **STATES[state]}
    kit = Kit()
    walls(kit)
    vault(kit, want["door"])
    if want["truth"]:
        hoard(kit, want["truth"] == "harmless")
    for part in (window, boxes, desk, banker_lamp, cipher_machine, magnifier, ledger, small_things):
        part(kit)
    globe(kit, state)
    alarm(kit, want["truth"] == "theft")
    agent(kit, want["pose"])
    light(kit, want["truth"], want["door"], want["alarm"], used)
    camera(view)


def places(view):
    """Where the page finds things in the picture, in its pixels."""
    w, h = SIZES[view]
    camera_ = bpy.context.scene.camera
    bpy.context.scene.render.resolution_x, bpy.context.scene.render.resolution_y = w, h
    bpy.context.view_layer.update()

    def spot(point):
        x, y, _ = world_to_camera_view(bpy.context.scene, camera_, Vector(point))
        return x * w, (1 - y) * h

    found = {name: [round(v, 1) for v in spot(at)] for name, at in SPOTS.items()}
    for name, ob in MARKS.items():
        corners = [spot(ob.matrix_world @ Vector(c)) for c in ob.bound_box]
        xs, ys = zip(*corners)
        found[name] = [round(min(xs)), round(min(ys)), round(max(xs)) - round(min(xs)), round(max(ys)) - round(min(ys))]
    return found


def render(out, view, samples, scale, threads):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 6
    scene.cycles.seed = 1
    if threads:
        scene.render.threads_mode, scene.render.threads = "FIXED", threads
    w, h = SIZES[view]
    scene.render.resolution_x, scene.render.resolution_y = w * scale, h * scale
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.exposure = 1.35
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = str(out)
    bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--view", choices=SIZES, default="wide")
    parser.add_argument("--state", choices=STATES, nargs="+", default=["wait"])
    parser.add_argument("--used", choices=TOOLS)
    parser.add_argument("--samples", type=int, default=48)
    parser.add_argument("--scale", type=int, default=3)
    parser.add_argument("--threads", type=int, default=0)
    parser.add_argument("--places", action="store_true", help="only print where things are")
    options = parser.parse_args()
    options.out.mkdir(parents=True, exist_ok=True)
    for name in options.state:
        started = time.time()
        build(options.view, name, options.used)
        built = time.time()
        if options.places:
            print("PLACES", options.view, name, json.dumps(places(options.view)), flush=True)
            continue
        tail = f"+{options.used}" if options.used else ""
        render(options.out.resolve() / f"{options.view}-{name}{tail}.png", options.view, options.samples, options.scale, options.threads)
        print(f"{name}{tail}: built in {built - started:.0f} s, drawn in {time.time() - built:.0f} s", flush=True)
