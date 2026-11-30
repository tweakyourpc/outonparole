# legion: ~/opt/blender-5.3/blender -b --python tools/spyder.py -- [game] [render DIR] [blend PATH] [samples N] [views a,b]
#   game          -> raw/cars/car_spyder.glb  (prep_cars.py layout: Body / Glass / Optics + four Wheel boxes)
#   render DIR    -> DIR/spyder_<view>.png    (Cycles beauty shots of the full-detail model)
#   blend PATH    -> the full-detail scene, editable
#
# A 1961 short-wheelbase California spyder, the open two-seater Cash falls for watching a certain 1986 movie.
# Built from proportions, not scanned: 2.40 m wheelbase, 4.20 m long, 1.72 m wide, 15 in wire wheels on 185 tyres.
# The body is a loft of cross-sections along x (front +x, left +y, z up, metres); wheel arches, cockpit, grille,
# headlamp pockets and the three-slot fender vents are boolean cuts. Unbadged on purpose: no maker's marks.
import bpy, bmesh, math, os, sys
import numpy as np
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

here = os.path.dirname(os.path.abspath(__file__))
OUT_GLB = os.path.join(here, '..', 'raw', 'cars', 'car_spyder.glb')
PREP_SCALE = 1.06

# ---------------------------------------------------------------- palette (game) and look (render)
PAL = dict(paint=(0.70, 0.04, 0.04), chrome=(0.80, 0.80, 0.82), trim=(0.045, 0.045, 0.05), grille=(0.10, 0.10, 0.11),
           liner=(0.025, 0.025, 0.03), leather=(0.66, 0.47, 0.30), carpet=(0.30, 0.22, 0.15), dash=(0.07, 0.07, 0.075),
           wood=(0.50, 0.28, 0.12), canvas=(0.06, 0.06, 0.065), plate=(0.96, 0.96, 0.95), head=(0.96, 0.95, 0.90),
           tail=(0.80, 0.05, 0.04), amber=(0.95, 0.55, 0.08), glass=(0.10, 0.14, 0.18), tyre=(0.05, 0.05, 0.05),
           ink=(0.06, 0.09, 0.30), steel=(0.66, 0.67, 0.69), cabin=(0.10, 0.10, 0.11), seat=(0.28, 0.28, 0.30),
           ink_red=(0.72, 0.06, 0.06), led_r=(1.0, 0.12, 0.06), led_g=(0.20, 1.0, 0.25), led_a=(1.0, 0.62, 0.05),
           flux=(1.0, 0.92, 0.55), coil=(0.30, 0.75, 1.0), reactor=(0.80, 0.80, 0.76), hazard=(0.95, 0.78, 0.05),
           van=(0.93, 0.93, 0.91))
KEYS = list(PAL)
ROWS = (len(KEYS) + 3) // 4
ROLE = {'glass': 'Glass', 'head': 'Optics', 'tail': 'Optics', 'amber': 'Optics',
        'led_r': 'Glow', 'led_g': 'Glow', 'led_a': 'Glow', 'flux': 'Charge', 'coil': 'Charge'}

LOOK = {  # principled settings for the beauty renders (linear colours)
    'paint': dict(c=(0.50, 0.008, 0.006), r=0.30, coat=1.0),
    'chrome': dict(c=(0.92, 0.92, 0.94), m=1.0, r=0.05),
    'trim': dict(c=(0.03, 0.03, 0.03), r=0.5), 'grille': dict(c=(0.06, 0.06, 0.065), m=0.7, r=0.35),
    'liner': dict(c=(0.015, 0.015, 0.015), r=0.8), 'leather': dict(c=(0.40, 0.22, 0.10), r=0.5),
    'carpet': dict(c=(0.10, 0.07, 0.045), r=0.95), 'dash': dict(c=(0.02, 0.02, 0.022), r=0.45),
    'wood': dict(c=(0.30, 0.11, 0.03), r=0.25, coat=0.6), 'canvas': dict(c=(0.02, 0.02, 0.022), r=0.75),
    'plate': dict(c=(0.86, 0.86, 0.85), r=0.35), 'ink': dict(c=(0.012, 0.022, 0.13), r=0.3), 'head': dict(c=(0.95, 0.95, 0.92), m=1.0, r=0.08),
    'tail': dict(c=(0.55, 0.0, 0.0), r=0.12, t=0.6), 'amber': dict(c=(0.95, 0.35, 0.02), r=0.12, t=0.6),
    'glass': dict(c=(0.9, 0.95, 0.95), r=0.0, t=1.0), 'tyre': dict(c=(0.025, 0.025, 0.025), r=0.85),
    'face': dict(c=(0.85, 0.84, 0.78), r=0.4), 'lens': dict(c=(1, 1, 1), r=0.0, t=1.0),
    'steel': dict(c=(0.58, 0.58, 0.60), m=1.0, r=0.40, aniso=0.8), 'cabin': dict(c=(0.03, 0.03, 0.032), r=0.7),
    'seat': dict(c=(0.09, 0.09, 0.095), r=0.55), 'ink_red': dict(c=(0.5, 0.02, 0.02), r=0.3),
    'led_r': dict(c=(1.0, 0.05, 0.02), r=0.3, e=18), 'led_g': dict(c=(0.1, 1.0, 0.15), r=0.3, e=14),
    'led_a': dict(c=(1.0, 0.5, 0.02), r=0.3, e=14), 'flux': dict(c=(1.0, 0.9, 0.55), r=0.2, e=30),
    'coil': dict(c=(0.2, 0.6, 1.0), r=0.2, e=6), 'reactor': dict(c=(0.7, 0.7, 0.68), m=1.0, r=0.25),
    'hazard': dict(c=(0.85, 0.6, 0.02), r=0.4), 'van': dict(c=(0.80, 0.80, 0.78), r=0.35, coat=0.4), 'darkglass': dict(c=(0.02, 0.02, 0.025), r=0.05, m=0.3),
}

# ---------------------------------------------------------------- proportions
L_HALF = 2.10
AX_F, AX_R = 1.15, -1.25          # 2.40 m wheelbase, short front overhang
TYRE_R, TRACK = 0.335, 0.677       # 185VR15, 1354 mm track
ARCH_R = 0.378

# profiles along x (tail ... nose). zc: centre-line top, zf: fender crest, yf: crest as a fraction of the half width
W_T = [(-2.07, 0.42), (-2.03, 0.53), (-1.96, 0.635), (-1.85, 0.73), (-1.70, 0.80), (-1.50, 0.85), (-1.25, 0.866),
       (-0.90, 0.857), (-0.40, 0.842), (0.20, 0.846), (0.80, 0.856), (1.15, 0.86), (1.45, 0.852), (1.68, 0.825),
       (1.85, 0.785), (1.96, 0.725), (2.03, 0.655), (2.07, 0.585)]
ZC_T = [(-2.07, 0.53), (-2.00, 0.60), (-1.88, 0.68), (-1.65, 0.775), (-1.40, 0.838), (-1.10, 0.872), (0.30, 0.882),
        (0.45, 0.876), (0.80, 0.842), (1.20, 0.788), (1.60, 0.718), (1.85, 0.665), (2.00, 0.615), (2.07, 0.57)]
ZF_T = [(-2.07, 0.57), (-2.00, 0.65), (-1.85, 0.752), (-1.60, 0.845), (-1.30, 0.898), (-1.02, 0.893), (-0.60, 0.874),
        (0.00, 0.870), (0.40, 0.875), (0.80, 0.874), (1.15, 0.872), (1.55, 0.862), (1.80, 0.838), (1.95, 0.802),
        (2.03, 0.752), (2.07, 0.695)]
YF_T = [(-2.07, 0.62), (-1.60, 0.80), (-1.25, 0.84), (-0.90, 0.86), (0.30, 0.87), (0.90, 0.84), (1.40, 0.79),
        (1.80, 0.775), (2.07, 0.75)]
ZB_T = [(-2.07, 0.33), (-2.00, 0.27), (-1.85, 0.21), (-1.60, 0.18), (-1.30, 0.16), (1.40, 0.16), (1.75, 0.19),
        (1.95, 0.235), (2.07, 0.30)]
END = 0.035                         # fillet from the last section (x = +-2.07) round onto the end faces


def pchip(tab, x):
    xs = np.array([p[0] for p in tab]); ys = np.array([p[1] for p in tab])
    x = min(max(x, xs[0]), xs[-1])
    h = np.diff(xs); d = np.diff(ys) / h
    m = np.zeros(len(xs))
    for i in range(1, len(xs) - 1):
        if d[i - 1] * d[i] > 0:
            w1, w2 = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]
            m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i])
    m[0], m[-1] = d[0], d[-1]
    i = int(np.clip(np.searchsorted(xs, x) - 1, 0, len(xs) - 2))
    t = (x - xs[i]) / h[i]
    h00, h10, h01, h11 = 2*t**3 - 3*t**2 + 1, t**3 - 2*t**2 + t, -2*t**3 + 3*t**2, t**3 - t**2
    return float(h00 * ys[i] + h10 * h[i] * m[i] + h01 * ys[i + 1] + h11 * h[i] * m[i + 1])


def ctrl(x):
    W, zc, zf, yf, zb = (pchip(t, x) for t in (W_T, ZC_T, ZF_T, YF_T, ZB_T))
    h = zf - zb
    return [(0, zb), (0.70 * W, zb), (0.95 * W, zb + 0.18 * h), (W, zb + 0.50 * h), (0.975 * W, zb + 0.80 * h),
            (yf * W + 0.45 * (W - yf * W), zf - 0.018), (yf * W, zf), (0.5 * yf * W, zc + 0.45 * (zf - zc)), (0, zc)]


def catmull(pts, counts):
    # centripetal catmull-rom through pts, mirrored ghosts at both ends so the curve crosses y = 0 square
    P = [np.array((-pts[1][0], pts[1][1]))] + [np.array(p, float) for p in pts] + [np.array((-pts[-2][0], pts[-2][1]))]
    out = []
    for s in range(len(pts) - 1):
        p0, p1, p2, p3 = P[s], P[s + 1], P[s + 2], P[s + 3]
        t0 = 0.0
        t1 = t0 + max(np.linalg.norm(p1 - p0), 1e-6) ** 0.5
        t2 = t1 + max(np.linalg.norm(p2 - p1), 1e-6) ** 0.5
        t3 = t2 + max(np.linalg.norm(p3 - p2), 1e-6) ** 0.5
        for k in range(counts[s]):
            t = t1 + (t2 - t1) * k / counts[s]
            a1 = (t1 - t) / (t1 - t0) * p0 + (t - t0) / (t1 - t0) * p1
            a2 = (t2 - t) / (t2 - t1) * p1 + (t - t1) / (t2 - t1) * p2
            a3 = (t3 - t) / (t3 - t2) * p2 + (t - t2) / (t3 - t2) * p3
            b1 = (t2 - t) / (t2 - t0) * a1 + (t - t0) / (t2 - t0) * a2
            b2 = (t3 - t) / (t3 - t1) * a2 + (t - t1) / (t3 - t1) * a3
            out.append(tuple((t2 - t) / (t2 - t1) * b1 + (t - t1) / (t2 - t1) * b2))
    out.append(tuple(pts[-1]))
    return out


def stations(step, nend):
    xs = list(np.arange(-2.07, 2.07 + 1e-6, step))
    xs[-1] = 2.07
    for ax in (AX_F, AX_R):
        xs += [ax + ARCH_R * s for s in (-1.02, -0.6, 0, 0.6, 1.02)]
    xs = sorted(set(round(x, 4) for x in xs))
    keep = [xs[0]]
    for x in xs[1:]:
        if x - keep[-1] > step * 0.35:
            keep.append(x)
    keep[-1] = 2.07
    return keep, nend


# ---------------------------------------------------------------- mesh helpers
class Kit:
    def __init__(self, q):
        self.q = q
        self.mats = {}
        for k, lk in LOOK.items():
            m = bpy.data.materials.new(k)
            m.use_nodes = True
            b = m.node_tree.nodes['Principled BSDF']
            b.inputs['Base Color'].default_value = (*lk['c'], 1)
            b.inputs['Metallic'].default_value = lk.get('m', 0.0)
            b.inputs['Roughness'].default_value = lk.get('r', 0.5)
            if 'coat' in lk:
                b.inputs['Coat Weight'].default_value = lk['coat']
                b.inputs['Coat Roughness'].default_value = 0.03
            if 't' in lk:
                b.inputs['Transmission Weight'].default_value = lk['t']
            if 'e' in lk:
                b.inputs['Emission Color'].default_value = (*lk['c'], 1)
                b.inputs['Emission Strength'].default_value = lk['e']
            if 'aniso' in lk and 'Anisotropic' in b.inputs:
                b.inputs['Anisotropic'].default_value = lk['aniso']
            m.diffuse_color = (*lk['c'], 1)
            self.mats[k] = m

    def obj(self, name, bm, key, game=True, smooth=True, angle=40):
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        keys = [key] if isinstance(key, str) else key
        for k in keys:
            me.materials.append(self.mats[k])
        if smooth:
            for p in me.polygons:
                p.use_smooth = True
            if hasattr(me, 'set_sharp_from_angle'):      # blender 4.1+
                me.set_sharp_from_angle(angle=math.radians(angle))
            else:
                me.use_auto_smooth = True
                me.auto_smooth_angle = math.radians(angle)
        ob = bpy.data.objects.new(name, me)
        bpy.context.collection.objects.link(ob)
        ob['game'] = bool(game)
        return ob


def bm_tube(bm, pts, r, seg, closed=False, ry=None, caps=True):
    # sweep an ellipse (r across, ry up) along pts with parallel-transported frames
    P = [Vector(p) for p in pts]
    ry = ry or r
    n = len(P)
    T = []
    for i in range(n):
        if closed:
            a, b = P[(i - 1) % n], P[(i + 1) % n]
        else:
            a, b = P[max(i - 1, 0)], P[min(i + 1, n - 1)]
        T.append((b - a).normalized())
    up = Vector((0, 0, 1)) if abs(T[0].z) < 0.9 else Vector((1, 0, 0))
    N = (up - T[0] * up.dot(T[0])).normalized()
    rings = []
    for i in range(n):
        if i:
            N = (N - T[i] * N.dot(T[i])).normalized()
        B = T[i].cross(N)
        ring = []
        for s in range(seg):
            a = 2 * math.pi * s / seg
            ring.append(bm.verts.new(P[i] + B * (r * math.cos(a)) + N * (ry * math.sin(a))))
        rings.append(ring)
    m = n if closed else n - 1
    for i in range(m):
        a, b = rings[i], rings[(i + 1) % n]
        for s in range(seg):
            bm.faces.new((a[s], a[(s + 1) % seg], b[(s + 1) % seg], b[s]))
    if not closed and caps:
        bm.faces.new(list(reversed(rings[0])))
        bm.faces.new(rings[-1])


def box(c, size, bevel=0.0, segs=1, rot=None):
    bm = bmesh.new()
    r = bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    if bevel:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=segs, affect='EDGES', profile=0.5)
    if rot is not None:
        bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=rot)
    bmesh.ops.translate(bm, vec=c, verts=bm.verts)
    return bm


def cyl(c, r, depth, seg, axis='Y', r2=None, rot=None):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r if r2 is None else r2, depth=depth)
    R = {'Y': Matrix.Rotation(math.pi / 2, 3, 'X'), 'X': Matrix.Rotation(math.pi / 2, 3, 'Y'), 'Z': Matrix.Identity(3)}[axis]
    if rot is not None:
        R = rot @ R
    bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=R)
    bmesh.ops.translate(bm, vec=c, verts=bm.verts)
    return bm


def oriented_disc(c, n, r, depth, seg, ry=None, spin=0.0):
    # a short cylinder (or elliptic one) whose axis is the unit vector n, front face at c
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r, depth=depth)
    if ry:
        bmesh.ops.scale(bm, vec=(1, ry / r, 1), verts=bm.verts)
    bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(spin, 3, 'Z'))
    bmesh.ops.translate(bm, vec=(0, 0, -depth / 2), verts=bm.verts)
    q = Vector((0, 0, 1)).rotation_difference(Vector(n))
    bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=q.to_matrix())
    bmesh.ops.translate(bm, vec=c, verts=bm.verts)
    return bm


def lathe(profile, seg, axis_y=True):
    # profile: (radius, y) points, swept round the y axis; returns bmesh
    bm = bmesh.new()
    rings = []
    for r, y in profile:
        if r <= 1e-6:
            rings.append([bm.verts.new((0, y, 0))] * seg)
            continue
        rings.append([bm.verts.new((r * math.cos(2 * math.pi * s / seg), y, r * math.sin(2 * math.pi * s / seg)))
                      for s in range(seg)])
    for i in range(len(rings) - 1):
        a, b = rings[i], rings[i + 1]
        for s in range(seg):
            s2 = (s + 1) % seg
            q = []
            for v in (a[s], a[s2], b[s2], b[s]):
                if v not in q:
                    q.append(v)
            if len(q) >= 3:
                bm.faces.new(q)
    return bm


def plate_text(body, c, w, h, game):
    # flat letters in the default font, stretched to w x h (condensed like plate characters), facing -x
    cu = bpy.data.curves.new('t', 'FONT')
    cu.body = body
    cu.align_x, cu.align_y = 'CENTER', 'CENTER'
    cu.resolution_u = 2 if game else 8
    cu.extrude = 0.0 if game else 0.0008
    ob = bpy.data.objects.new('t', cu)
    bpy.context.collection.objects.link(ob)
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    bm = bmesh.new()
    bm.from_mesh(ev.to_mesh())
    ev.to_mesh_clear()
    bpy.data.objects.remove(ob)
    bpy.data.curves.remove(cu)
    xs = [v.co.x for v in bm.verts]
    ys = [v.co.y for v in bm.verts]
    sx, sy = w / (max(xs) - min(xs)), h / (max(ys) - min(ys))
    mx, my = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    for v in bm.verts:
        x, y, z = (v.co.x - mx) * sx, (v.co.y - my) * sy, v.co.z
        v.co = Vector((-z - 0.0006, -x, y)) + c        # text x -> -y, up -> z, its front -> -x
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if game:                                          # single-sided letters: make sure they face backwards
        for f in bm.faces:
            f.normal_update()
            if f.normal.x > 0:
                f.normal_flip()
    return bm


def apply_bool(target, cutter_bm, key, kit, op='DIFFERENCE'):
    cut = kit.obj('cutter', cutter_bm, key, game=False, smooth=False)
    md = target.modifiers.new('b', 'BOOLEAN')
    md.operation = op
    md.solver = 'EXACT'
    md.object = cut
    if hasattr(md, 'material_mode'):
        md.material_mode = 'TRANSFER'
    bpy.context.view_layer.objects.active = target
    bpy.ops.object.modifier_apply(modifier=md.name)
    bpy.data.objects.remove(cut)


# ---------------------------------------------------------------- the car
def body_bm(q):
    xs, nend = stations(q['step'], q['nend'])
    segs = q['segs']
    rings = []
    for x in xs:
        rings.append((x, catmull(ctrl(x), segs)))
    # end fillets: shrink the last section toward its centroid while stepping out to +-(2.07 + END)
    for sgn, base in ((1, rings[-1]), (-1, rings[0])):
        x0, half = base
        cz = sum(z for _, z in half) / len(half)
        extra = []
        for k in range(1, nend + 1):
            a = (math.pi / 2) * k / (nend + 0.35)
            s = math.cos(a)
            extra.append((x0 + sgn * END * math.sin(a) / math.sin((math.pi / 2) * nend / (nend + 0.35)),
                          [(y * s, cz + (z - cz) * s) for y, z in half]))
        rings = rings + extra if sgn > 0 else list(reversed(extra)) + rings
    bm = bmesh.new()
    vr = []
    for x, half in rings:
        full = half + [(-y, z) for y, z in reversed(half[1:-1])]
        vr.append([bm.verts.new((x, y, z)) for y, z in full])
    n = len(vr[0])
    for i in range(len(vr) - 1):
        a, b = vr[i], vr[i + 1]
        for k in range(n):
            bm.faces.new((a[k], a[(k + 1) % n], b[(k + 1) % n], b[k]))
    bm.faces.new(list(reversed(vr[0])))
    bm.faces.new(vr[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm


class Surf:
    def __init__(self, bm):
        self.t = BVHTree.FromBMesh(bm)

    def hit(self, o, d):
        loc, nor, i, dist = self.t.ray_cast(Vector(o), Vector(d).normalized())
        return (loc, nor) if loc else (None, None)

    def front(self, y, z):
        return self.hit((4, y, z), (-1, 0, 0))

    def rear(self, y, z):
        return self.hit((-4, y, z), (1, 0, 0))

    def side(self, x, z, sgn):
        return self.hit((x, 3 * sgn, z), (0, -sgn, 0))

    def top(self, x, y):
        return self.hit((x, y, 3), (0, 0, -1))


def build(q):
    kit = Kit(q)
    G = q['game']
    S = q['seg']

    bm = body_bm(q)
    surf = Surf(bm)
    body = kit.obj('body', bm, 'paint', angle=q['angle'])

    # ---- cuts: wheel wells, cockpit, grille, headlamp pockets, fender vents
    for ax in (AX_F, AX_R):
        for sgn in (1, -1):
            apply_bool(body, cyl((ax, sgn * 0.80, TYRE_R + 0.02), ARCH_R, 0.70, S['arch']), 'liner', kit)
    ck = box((-0.34, 0, 1.0), (1.30, 1.40, 1.40))
    vert = [e for e in ck.edges if abs(e.verts[0].co.z - e.verts[1].co.z) > 0.5]
    bmesh.ops.bevel(ck, geom=vert, offset=0.20, segments=S['corner'], affect='EDGES', profile=0.5)
    for v in ck.verts:
        if v.co.z < 0.5:
            v.co.z = 0.31
    apply_bool(body, ck, 'leather', kit)

    gr = []  # grille oval: superellipse, y half 0.42, z half 0.125, centred z 0.425
    for k in range(S['oval']):
        a = 2 * math.pi * k / S['oval']
        c, s = math.cos(a), math.sin(a)
        gr.append((0.44 * math.copysign(abs(c) ** (2 / 2.6), c), 0.445 + 0.112 * math.copysign(abs(s) ** (2 / 2.6), s)))
    gb = bmesh.new()
    vf = [gb.verts.new((1.90, y, z)) for y, z in gr]
    vb = [gb.verts.new((2.60, y, z)) for y, z in gr]
    n = len(gr)
    for k in range(n):
        gb.faces.new((vf[k], vf[(k + 1) % n], vb[(k + 1) % n], vb[k]))
    gb.faces.new(list(reversed(vf)))
    gb.faces.new(vb)
    bmesh.ops.recalc_face_normals(gb, faces=gb.faces)
    apply_bool(body, gb, 'grille', kit)

    lamps = []
    for sgn in (1, -1):
        loc, nor = surf.front(sgn * 0.565, 0.695)
        nor = Vector((nor.x, nor.y * 0.6, nor.z * 0.5)).normalized()
        lamps.append((loc, nor))
        apply_bool(body, oriented_disc(loc + nor * 0.30, nor, 0.112, 0.36, S['lamp']), 'chrome', kit)

    for sgn in (1, -1):
        vb_ = bmesh.new()
        for zc in (0.505, 0.555, 0.605):
            r = bmesh.ops.create_cube(vb_, size=1.0)
            bmesh.ops.scale(vb_, vec=(0.20, 0.30, 0.026), verts=r['verts'])
            bmesh.ops.translate(vb_, vec=(0.60, sgn * 0.96, zc), verts=r['verts'])
        apply_bool(body, vb_, 'trim', kit)

    # ---- hood scoop
    zc = pchip(ZC_T, 0.95)
    sc = box((0.95, 0, zc + 0.012), (0.52, 0.36, 0.06), bevel=0.025, segs=S['bev'])
    for v in sc.verts:
        top = v.co.z > zc + 0.012
        v.co.z += pchip(ZC_T, v.co.x) - zc + (0.016 * (v.co.x - 0.95) / 0.26 if top else 0)
    kit.obj('scoop', sc, 'paint')
    kit.obj('scoop_mouth', box((1.205, 0, pchip(ZC_T, 1.205) + 0.038), (0.03, 0.30, 0.026), bevel=0.008), 'trim')

    # ---- grille: egg-crate (render) or a plate, chrome surround, two round lamps in the corners
    gz = 0.445
    if G:
        kit.obj('grille', box((1.96, 0, gz), (0.03, 0.84, 0.21)), 'grille', smooth=False)
    else:
        g = bmesh.new()
        for y in np.arange(-0.40, 0.401, 0.040):
            r = bmesh.ops.create_cube(g, size=1.0)
            bmesh.ops.scale(g, vec=(0.05, 0.006, 0.22), verts=r['verts'])
            bmesh.ops.translate(g, vec=(1.97, y, gz), verts=r['verts'])
        for z in np.arange(gz - 0.096, gz + 0.097, 0.032):
            r = bmesh.ops.create_cube(g, size=1.0)
            bmesh.ops.scale(g, vec=(0.05, 0.84, 0.006), verts=r['verts'])
            bmesh.ops.translate(g, vec=(1.97, 0, z), verts=r['verts'])
        kit.obj('grille', g, 'grille', game=False, smooth=False)
        kit.obj('grille_back', box((1.93, 0, gz), (0.01, 0.84, 0.26)), 'liner', game=False, smooth=False)
    ring = []
    for y, z in gr[::max(1, len(gr) // S['oval'])]:
        loc, nor = surf.front(y * 1.02, (z - gz) * 1.06 + gz)
        if loc:
            ring.append(loc + nor * 0.004)
    rb = bmesh.new()
    bm_tube(rb, ring, 0.012, S['tube'], closed=True)
    kit.obj('grille_ring', rb, 'chrome')
    for sgn in (1, -1):
        kit.obj(f'fog{sgn}', cyl((1.985, sgn * 0.30, gz), 0.058, 0.05, S['lamp'], axis='X'), 'head')
        rb = bmesh.new()
        bm_tube(rb, [(2.005, sgn * 0.30 + 0.06 * math.cos(a), gz + 0.06 * math.sin(a))
                     for a in np.linspace(0, 2 * math.pi, S['lamp'], endpoint=False)], 0.008, S['tube'], closed=True)
        kit.obj(f'fogring{sgn}', rb, 'chrome')

    # ---- headlamps in their pockets, plexiglass covers flush with the pod
    for k, (loc, nor) in enumerate(lamps):
        kit.obj(f'headlamp{k}', oriented_disc(loc - nor * 0.055, nor, 0.088, 0.03, S['lamp']), 'head')
        if not G:
            bmc = bmesh.new()
            bmesh.ops.create_uvsphere(bmc, u_segments=S['lamp'], v_segments=S['lamp'] // 2, radius=0.118)
            for v in bmc.verts:
                v.co.z = max(v.co.z, 0) * 0.16
            q_ = Vector((0, 0, 1)).rotation_difference(nor)
            bmesh.ops.rotate(bmc, verts=bmc.verts, cent=(0, 0, 0), matrix=q_.to_matrix())
            bmesh.ops.translate(bmc, vec=loc - nor * 0.012, verts=bmc.verts)
            kit.obj(f'headcover{k}', bmc, 'lens', game=False)
        q_ = Vector((0, 0, 1)).rotation_difference(nor).to_matrix()
        rb = bmesh.new()
        bm_tube(rb, [loc - nor * 0.004 + q_ @ Vector((0.116 * math.cos(a), 0.116 * math.sin(a), 0))
                     for a in np.linspace(0, 2 * math.pi, S['lamp'], endpoint=False)], 0.007, S['tube'], closed=True)
        kit.obj(f'headring{k}', rb, 'chrome')
        # parking lamp below
        sgn = 1 if loc.y > 0 else -1
        l2, n2 = surf.front(sgn * 0.60, 0.52)
        kit.obj(f'park{k}', oriented_disc(l2 + n2 * 0.012, n2, 0.030, 0.03, S['small']), 'amber')

    # ---- front bumperettes with overriders
    for sgn in (1, -1):
        pts = []
        for y in np.linspace(0.10, 0.74, S['bump']):
            loc, nor = surf.front(sgn * y, 0.335)
            if loc:
                n2 = Vector((nor.x, nor.y, 0)).normalized()
                pts.append(loc + n2 * 0.045)
        b = bmesh.new()
        bm_tube(b, pts, 0.026, S['tube'], ry=0.020)
        kit.obj(f'fbump{sgn}', b, 'chrome')
        loc, nor = surf.front(sgn * 0.20, 0.34)
        kit.obj(f'fover{sgn}', box(loc + Vector((0.07, 0, 0.04)), (0.06, 0.05, 0.20), bevel=0.02, segs=S['bev']), 'chrome')

    # ---- tail: vertical oval lamps (amber over red), reflectors, plate, corner bumperettes, quad pipes
    for sgn in (1, -1):
        loc, nor = surf.rear(sgn * 0.545, 0.60)
        nor = Vector((nor.x, nor.y * 0.5, nor.z * 0.3)).normalized()
        kit.obj(f'tail{sgn}', oriented_disc(loc + nor * 0.01 - Vector((0, 0, 0.034)), nor, 0.042, 0.03, S['lamp'], ry=0.082), 'tail')
        kit.obj(f'turn{sgn}', oriented_disc(loc + nor * 0.01 + Vector((0, 0, 0.080)), nor, 0.040, 0.03, S['small'], ry=0.040), 'amber')
        rb = bmesh.new()
        bm_tube(rb, [loc + nor * 0.012 + Vector((0, 0.048 * math.cos(a), 0.128 * math.sin(a) + 0.012))
                     for a in np.linspace(0, 2 * math.pi, S['lamp'], endpoint=False)], 0.006, S['tube'], closed=True)
        kit.obj(f'tailring{sgn}', rb, 'chrome')
        l2, n2 = surf.rear(sgn * 0.52, 0.48)
        kit.obj(f'refl{sgn}', oriented_disc(l2 + n2 * 0.006, n2, 0.022, 0.02, 4, ry=0.014, spin=math.pi / 4), 'tail')
        pts = []
        for y in np.linspace(0.22, 0.80, S['bump']):
            l3, n3 = surf.rear(sgn * y, 0.37)
            if l3:
                n3 = Vector((n3.x, n3.y, 0)).normalized()
                pts.append(l3 + n3 * 0.04)
        b = bmesh.new()
        bm_tube(b, pts, 0.026, S['tube'], ry=0.022)
        kit.obj(f'rbump{sgn}', b, 'chrome')
        l4, _ = surf.rear(sgn * 0.30, 0.38)
        kit.obj(f'rover{sgn}', box(l4 + Vector((-0.07, 0, 0.05)), (0.06, 0.05, 0.22), bevel=0.02, segs=S['bev']), 'chrome')
        for y in (0.36, 0.44):
            kit.obj(f'pipe{sgn}{y}', cyl((-1.98, sgn * y, 0.22), 0.03, 0.36, S['small'], axis='X'), 'chrome')
    l5, n5 = surf.rear(0, 0.47)
    pc = l5 + Vector((-0.008, 0, 0))
    kit.obj('plate', box(pc, (0.012, 0.31, 0.155), bevel=0.004), 'plate')
    face = Vector((pc.x - 0.0065, 0, pc.z))          # the plate's rear face, read from behind the car
    for txt, w, h, dz in (('NRVOUS', 0.262, 0.068, -0.010), ('ILLINOIS', 0.118, 0.017, 0.054)):
        kit.obj(f'plate_{txt}', plate_text(txt, face + Vector((0, 0, dz)), w, h, G), 'ink', smooth=False)

    # ---- side: chrome sill strip, vent surrounds, door handles
    for sgn in (1, -1):
        pts = []
        for x in np.linspace(0.70, -0.80, S['strip']):
            loc, nor = surf.side(x, 0.265, sgn)
            if loc:
                pts.append(loc + nor * 0.006)
        b = bmesh.new()
        bm_tube(b, pts, 0.004, S['tube'], ry=0.014)
        kit.obj(f'sill{sgn}', b, 'chrome')
        ring = []
        for k in range(S['oval']):
            a = 2 * math.pi * k / S['oval']
            c, s = math.cos(a), math.sin(a)
            x = 0.60 + 0.12 * math.copysign(abs(c) ** 0.4, c)
            z = 0.555 + 0.068 * math.copysign(abs(s) ** 0.4, s)
            loc, nor = surf.side(x, z, sgn)
            if loc:
                ring.append(loc + nor * 0.004)
        b = bmesh.new()
        bm_tube(b, ring, 0.007, S['tube'], closed=True)
        kit.obj(f'ventring{sgn}', b, 'chrome')
        loc, nor = surf.side(-0.70, 0.80, sgn)
        kit.obj(f'handle{sgn}', box(loc + nor * 0.012, (0.11, 0.018, 0.022), bevel=0.008, segs=S['bev']), 'chrome')
        if not G:   # panel gaps: door front and rear edges
            for xe in (0.26, -0.80):
                pts = [l + n * 0.0006 for l, n in (surf.side(xe, z, sgn) for z in np.linspace(0.29, 0.86, 12)) if l]
                b = bmesh.new()
                bm_tube(b, pts, 0.0022, 6)
                kit.obj(f'gap{sgn}{xe}', b, 'liner', game=False)
    loc, _ = surf.top(-1.55, 0.42)
    kit.obj('fuelcap', cyl(loc + Vector((0, 0, 0.008)), 0.05, 0.02, S['small'], axis='Z'), 'chrome')

    # ---- windshield: wraparound glass, chrome frame, mirror
    def ws(u, v):
        yb, yt = 0.71 * u, 0.655 * u
        base = Vector((0.43 - 0.15 * abs(u) ** 3, yb, pchip(ZC_T, 0.40) + 0.004 - 0.012 * u * u))
        top = Vector((0.20 - 0.14 * abs(u) ** 3, yt, 1.19 - 0.025 * u * u))
        return base.lerp(top, v)
    nu, nv = S['ws']
    wbm = bmesh.new()
    grid = [[wbm.verts.new(ws(-1 + 2 * i / nu, j / nv)) for j in range(nv + 1)] for i in range(nu + 1)]
    for i in range(nu):
        for j in range(nv):
            wbm.faces.new((grid[i][j], grid[i + 1][j], grid[i + 1][j + 1], grid[i][j + 1]))
    bmesh.ops.solidify(wbm, geom=wbm.faces[:], thickness=0.006)
    kit.obj('windshield', wbm, 'glass')
    fr = bmesh.new()
    pts = [ws(-1, v) for v in np.linspace(0, 1, 4)] + [ws(u, 1) for u in np.linspace(-1, 1, S['frame'])[1:-1]] + \
          [ws(1, v) for v in np.linspace(1, 0, 4)]
    bm_tube(fr, pts, 0.011, S['tube'])
    kit.obj('ws_frame', fr, 'chrome')
    kit.obj('mirror', box(ws(0, 0.93) + Vector((-0.05, 0, -0.04)), (0.03, 0.17, 0.06), bevel=0.012, segs=S['bev']), 'chrome')

    # ---- cockpit: floor, tunnel, dash, seats, wheel, gear lever, folded top behind the seats
    kit.obj('floor', box((-0.34, 0, 0.32), (1.26, 1.36, 0.02)), 'carpet', smooth=False)
    kit.obj('tunnel', box((-0.30, 0, 0.38), (1.15, 0.24, 0.14), bevel=0.05, segs=S['bev']), 'leather')
    dz = pchip(ZC_T, 0.30)
    kit.obj('dash', box((0.26, 0, dz - 0.10), (0.18, 1.34, 0.22), bevel=0.05, segs=S['bev']), 'dash')
    for sgn in (1, -1):
        y = sgn * 0.33
        lean = Matrix.Rotation(math.radians(-14), 3, 'Y')
        kit.obj(f'cushion{sgn}', box((-0.47, y, 0.39), (0.50, 0.44, 0.11), bevel=0.04, segs=S['bev']), 'leather')
        kit.obj(f'back{sgn}', box((-0.79, y, 0.66), (0.08, 0.44, 0.56), bevel=0.035, segs=S['bev'], rot=lean), 'leather')
        for side in (1, -1):        # bucket bolsters on the cushion and the back
            yb = y + side * 0.20
            kit.obj(f'bolc{sgn}{side}', box((-0.47, yb, 0.43), (0.48, 0.07, 0.12), bevel=0.03, segs=S['bev']), 'leather')
            c = Vector((-0.77, yb, 0.66)) + lean @ Vector((0.03, 0, 0))
            kit.obj(f'bolb{sgn}{side}', box(c, (0.12, 0.07, 0.52), bevel=0.03, segs=S['bev'], rot=lean), 'leather')
    sw_c = Vector((0.02, 0.33, 0.80))
    tilt = Matrix.Rotation(math.radians(-62), 3, 'Y')
    sw = bmesh.new()
    bmesh.ops.create_circle(sw, segments=S['wheel'], radius=0.19)
    pts = [tilt @ v.co + sw_c for v in sw.verts]
    sw.free()
    b = bmesh.new()
    bm_tube(b, pts, 0.014, S['tube'], closed=True)
    kit.obj('wheel_rim', b, 'wood')
    b = bmesh.new()
    for a in (math.pi / 2, math.pi / 2 + 2.2, math.pi / 2 - 2.2):
        p = tilt @ Vector((0.18 * math.cos(a), 0.18 * math.sin(a), 0)) + sw_c
        bm_tube(b, [sw_c + (tilt @ Vector((0, 0, 0.03))), p], 0.009, 4, ry=0.003)
    kit.obj('wheel_spokes', b, 'chrome', angle=20)
    kit.obj('wheel_hub', cyl(sw_c + tilt @ Vector((0, 0, 0.02)), 0.035, 0.04, S['small'], axis='Z', rot=tilt), 'chrome')
    col_end = Vector((0.24, 0.33, 0.70))
    b = bmesh.new()
    bm_tube(b, [sw_c, col_end], 0.022, S['small'])
    kit.obj('column', b, 'dash')
    kit.obj('gearstick', cyl((-0.08, 0, 0.53), 0.008, 0.20, S['small'], axis='Z'), 'chrome')
    kit.obj('gearknob', cyl((-0.08, 0, 0.64), 0.02, 0.04, S['small'], axis='Z'), 'trim')
    if not G:
        for k, (y, r) in enumerate([(0.42, 0.05), (0.24, 0.05), (0.09, 0.024), (0.03, 0.024), (-0.03, 0.024),
                                    (-0.09, 0.024), (-0.15, 0.024)]):
            zg = dz - 0.06 if r > 0.03 else dz - 0.13
            kit.obj(f'gauge{k}', cyl((0.165, y, zg), r, 0.02, S['lamp'], axis='X'), 'face', game=False)
            rb = bmesh.new()
            bm_tube(rb, [(0.158, y + r * math.cos(a), zg + r * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 20, endpoint=False)],
                    0.004, 6, closed=True)
            kit.obj(f'gring{k}', rb, 'chrome', game=False)
        for sgn in (1, -1):    # wipers parked on the cowl
            b = bmesh.new()
            x0 = 0.47
            bm_tube(b, [(x0, sgn * 0.12 - 0.20, pchip(ZC_T, x0) + 0.01), (x0 - 0.02, sgn * 0.12 + 0.18, pchip(ZC_T, x0) + 0.012)],
                    0.005, 6)
            kit.obj(f'wiper{sgn}', b, 'trim', game=False)
    zt = pchip(ZC_T, -1.07)
    kit.obj('folded_top', box((-1.06, 0, zt + 0.0), (0.16, 1.26, 0.08), bevel=0.045, segs=S['bev']), 'canvas')

    # ---- wheels
    wheels = []
    for i, (ax, sgn) in enumerate([(AX_F, 1), (AX_F, -1), (AX_R, 1), (AX_R, -1)]):
        c = Vector((ax, sgn * TRACK, TYRE_R))
        if G:
            ob = kit.obj(f'Wheel_{i}', cyl(c, TYRE_R, 0.185, 20), 'tyre')
        else:
            ob = wire_wheel(kit, c, sgn, S)
        wheels.append(ob)
    return kit, wheels


def wire_wheel(kit, c, sgn, S):
    # 185 tyre on a 15 in Borrani-style wire wheel with a three-eared knock-off spinner; outer face toward sgn * y
    seg = S['wseg']
    tp = [(0.190, -0.075), (0.215, -0.092), (0.270, -0.094), (0.315, -0.082), (0.333, -0.050), (0.335, 0.0),
          (0.333, 0.050), (0.315, 0.082), (0.270, 0.094), (0.215, 0.092), (0.190, 0.075)]
    tyre = lathe(tp, seg)
    rim = lathe([(0.185, -0.085), (0.196, -0.080), (0.198, -0.070), (0.180, -0.060), (0.175, 0.04),
                 (0.188, 0.070), (0.199, 0.080), (0.196, 0.088), (0.185, 0.086)], seg)
    hub = lathe([(0.0, 0.11), (0.045, 0.11), (0.055, 0.09), (0.055, 0.02), (0.07, 0.0), (0.07, -0.05), (0.0, -0.05)], 24)
    drum = lathe([(0.0, -0.06), (0.16, -0.06), (0.16, -0.02), (0.0, -0.02)], 24)
    sp = bmesh.new()
    n = 60
    for k in range(n):
        a = 2 * math.pi * k / n
        b = a + (0.22 if k % 2 else -0.22)
        inner = Vector((0.058 * math.cos(b), (0.075 if k % 3 == 0 else 0.03 if k % 3 == 1 else -0.01), 0.058 * math.sin(b)))
        outer = Vector((0.176 * math.cos(a), 0.0 + 0.03 * ((k % 3) - 1), 0.176 * math.sin(a)))
        bm_tube(sp, [inner, outer], 0.0025, 4, caps=False)
    ears = bmesh.new()
    for k in range(3):
        a = 2 * math.pi * k / 3
        r = bmesh.ops.create_cube(ears, size=1.0)
        bmesh.ops.scale(ears, vec=(0.10, 0.025, 0.022), verts=r['verts'])
        bmesh.ops.translate(ears, vec=(0.065, 0.115, 0), verts=r['verts'])
        bmesh.ops.rotate(ears, verts=r['verts'], cent=(0, 0, 0), matrix=Matrix.Rotation(a, 3, 'Y'))
    parts = [(tyre, 'tyre'), (rim, 'chrome'), (hub, 'chrome'), (drum, 'liner'), (sp, 'chrome'), (ears, 'chrome')]
    obs = []
    for bm, key in parts:
        if sgn < 0:
            bmesh.ops.scale(bm, vec=(1, -1, 1), verts=bm.verts)
            bmesh.ops.reverse_faces(bm, faces=bm.faces)
        bmesh.ops.translate(bm, vec=c, verts=bm.verts)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        obs.append(kit.obj('wheelpart', bm, key, game=False))
    return obs


# ---------------------------------------------------------------- game export
def palette_image():
    n, h = 64, 16 * ROWS
    px = np.zeros((h, n, 4), np.float32)
    px[..., 3] = 1
    for i, k in enumerate(KEYS):
        cx, cy = i % 4, i // 4
        y0 = h - (cy + 1) * 16
        px[y0:y0 + 16, cx * 16:cx * 16 + 16, :3] = PAL[k]
    im = bpy.data.images.new('carpal', n, h)
    im.pixels.foreach_set(px.ravel())
    im.pack()
    return im


def uv_of(key):
    i = KEYS.index(key)
    return ((i % 4) + 0.5) / 4, 1 - ((i // 4) + 0.5) / ROWS


def export_game(wheels, path):
    im = palette_image()
    rmats = {}
    for name in ('Body', 'Glass', 'Optics', 'Glow', 'Charge', 'DoorL', 'DoorR', 'Tyre'):
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        nt = m.node_tree
        bsdf = nt.nodes['Principled BSDF']
        tx = nt.nodes.new('ShaderNodeTexImage')
        tx.image = im
        tx.interpolation = 'Closest'
        nt.links.new(tx.outputs['Color'], bsdf.inputs['Base Color'])
        rmats[name] = m
    roles = {r: bmesh.new() for r in ('Body', 'Glass', 'Optics', 'Glow', 'Charge', 'DoorL', 'DoorR')}
    klay = {r: b.faces.layers.int.new('key') for r, b in roles.items()}
    for ob in list(bpy.data.objects):
        if ob.type != 'MESH' or not ob.get('game') or ob.name.startswith('Wheel'):
            continue
        src = bmesh.new()
        src.from_mesh(ob.data)
        src.transform(ob.matrix_world)
        bmesh.ops.triangulate(src, faces=src.faces[:])
        vmaps = {r: {} for r in roles}
        for f in src.faces:
            key = ob.material_slots[f.material_index].material.name if ob.material_slots else 'paint'
            key = key if key in PAL else {'face': 'head', 'lens': 'glass', 'darkglass': 'glass'}.get(key, 'trim')
            r = ob.get('role') or ROLE.get(key, 'Body')
            dst, vm = roles[r], vmaps[r]
            vs = []
            for v in f.verts:
                if v not in vm:
                    vm[v] = dst.verts.new(v.co)
                vs.append(vm[v])
            try:
                nf = dst.faces.new(vs)
                nf[klay[r]] = KEYS.index(key)
            except ValueError:
                pass
        src.free()
    out = []
    for r, b in roles.items():
        kl = klay[r]
        if not b.faces:
            b.free()
            continue
        b.normal_update()
        # prep_cars welds by position and colours per vertex: split every colour seam and sink each side a
        # different hair so the weld keeps them apart
        seam = [e for e in b.edges if len(e.link_faces) == 2 and e.link_faces[0][kl] != e.link_faces[1][kl]]
        bmesh.ops.split_edges(b, edges=seam)
        b.normal_update()
        for v in b.verts:
            if v.link_faces:
                k = v.link_faces[0][kl]
                v.co -= v.normal * (4e-5 * (k + 1))
        uvl = b.loops.layers.uv.new('UVMap')
        for f in b.faces:
            uv = uv_of(KEYS[f[kl]])
            for l in f.loops:
                l[uvl].uv = uv
        me = bpy.data.meshes.new(r)
        b.to_mesh(me)
        b.free()
        me.materials.append(rmats[r])
        ob = bpy.data.objects.new(r, me)
        bpy.context.collection.objects.link(ob)
        out.append(ob)
    for w in wheels:
        w.data.materials.clear()
        w.data.materials.append(rmats['Tyre'])
        if not w.data.uv_layers:
            w.data.uv_layers.new(name='UVMap')
        for l in w.data.uv_layers[0].data:
            l.uv = uv_of('tyre')
        out.append(w)
    for ob in list(bpy.data.objects):
        if ob not in out:
            bpy.data.objects.remove(ob)
    for ob in out:
        ob.scale = [1 / PREP_SCALE] * 3
        ob.location = [c / PREP_SCALE for c in ob.location]
    bpy.context.view_layer.update()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=path, export_format='GLB', export_yup=True)
    tri = lambda o: sum(len(p.vertices) - 2 for p in o.data.polygons)
    print(os.path.basename(path), {o.name: tri(o) for o in out if not o.name.startswith('Wheel')}, '->', path)


# ---------------------------------------------------------------- beauty renders
VIEWS = {
    'front34': ((5.6, -3.9, 1.25), (0.15, 0, 0.55), 50),
    'rear34': ((-5.3, 4.4, 2.1), (-0.2, 0, 0.50), 50),
    'side': ((0.0, -9.5, 0.75), (0.0, 0, 0.62), 50),
    'front': ((9.0, 0, 0.85), (0, 0, 0.60), 70),
    'rear': ((-9.0, 0, 1.0), (0, 0, 0.60), 70),
    'top': ((0.0, 0, 11.0), (0.0, 0, 0), 50),
    'cockpit': ((-1.9, -1.55, 1.75), (0.0, 0.15, 0.62), 35),
    'plate': ((-3.6, -0.9, 0.85), (-2.1, 0, 0.45), 60),
}


def render(out_dir, views, samples, view_defs=None, prefix='spyder'):
    view_defs = view_defs or VIEWS
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    try:
        prefs = bpy.context.preferences.addons['cycles'].preferences
        for kind in ('OPTIX', 'CUDA'):
            try:
                prefs.compute_device_type = kind
                prefs.get_devices()
                if any(d.type == kind for d in prefs.devices):
                    for d in prefs.devices:
                        d.use = d.type == kind
                    sc.cycles.device = 'GPU'
                    break
            except TypeError:
                continue
    except Exception as e:
        print('gpu setup:', e)
    sc.cycles.samples = samples
    sc.cycles.use_denoising = True
    sc.render.resolution_x, sc.render.resolution_y = 1600, 900
    sc.view_settings.view_transform = 'AgX' if 'AgX' in [v.identifier for v in sc.view_settings.bl_rna.properties['view_transform'].enum_items] else 'Filmic'
    sc.view_settings.view_transform = 'Standard'
    sc.view_settings.exposure = -0.35
    for look in ('None',):
        try:
            sc.view_settings.look = look
            break
        except TypeError:
            continue
    if 'cam' not in bpy.data.objects:     # stage once per scene: world, floor, lights, camera
        world = bpy.data.worlds.new('w')
        sc.world = world
        world.use_nodes = True
        nt = world.node_tree
        bg = nt.nodes['Background']
        try:
            grad = nt.nodes.new('ShaderNodeTexSky')
            grad.sun_elevation = math.radians(38)
            grad.sun_rotation = math.radians(200)
            grad.sun_intensity = 0.35
            nt.links.new(grad.outputs['Color'], bg.inputs['Color'])
            bg.inputs['Strength'].default_value = 0.12
        except Exception as e:
            print('sky:', e)
            bg.inputs['Color'].default_value = (0.55, 0.6, 0.68, 1)
            bg.inputs['Strength'].default_value = 0.6
        bpy.ops.mesh.primitive_plane_add(size=60, location=(0, 0, 0))
        fl = bpy.context.active_object
        m = bpy.data.materials.new('floor')
        m.use_nodes = True
        b = m.node_tree.nodes['Principled BSDF']
        b.inputs['Base Color'].default_value = (0.16, 0.16, 0.17, 1)
        b.inputs['Roughness'].default_value = 0.55
        fl.data.materials.append(m)
        for loc, size, power, rot in (((1.0, -2.5, 5.5), 6.0, 700, (math.radians(25), 0, math.radians(20))),
                                      ((-4.0, 3.0, 3.5), 5.0, 260, (math.radians(-40), math.radians(-40), 0)),
                                      ((5.0, 3.5, 2.0), 3.0, 160, (math.radians(-60), math.radians(50), 0))):
            ld = bpy.data.lights.new('area', 'AREA')
            ld.size = size
            ld.energy = power
            lo = bpy.data.objects.new('area', ld)
            lo.location = loc
            lo.rotation_euler = rot
            sc.collection.objects.link(lo)
            tr = lo.constraints.new('TRACK_TO')
            tgt = bpy.data.objects.new('tgt', None)
            tgt.location = (0, 0, 0.5)
            sc.collection.objects.link(tgt)
            tr.target = tgt
            tr.track_axis = 'TRACK_NEGATIVE_Z'
            tr.up_axis = 'UP_Y'
        cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam'))
        sc.collection.objects.link(cam)
        sc.camera = cam
    cam = bpy.data.objects['cam']
    os.makedirs(out_dir, exist_ok=True)
    for name in views:
        loc, tgt, lens = view_defs[name]
        cam.location = loc
        d = Vector(tgt) - Vector(loc)
        cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
        cam.data.lens = lens
        sc.render.filepath = os.path.join(out_dir, f'{prefix}_{name}.png')
        bpy.ops.render.render(write_still=True)
        print('rendered', sc.render.filepath)


QUALITY = {
    'game': dict(game=True, step=0.12, nend=3, segs=[1, 2, 1, 2, 1, 2, 2, 1], angle=35,
                 seg=dict(arch=20, corner=3, oval=24, lamp=12, small=8, tube=5, bump=9, strip=10, ws=(8, 2), frame=8,
                          wheel=16, bev=1, wseg=20)),
    'render': dict(game=False, step=0.022, nend=6, segs=[4, 4, 4, 4, 4, 4, 4, 4], angle=50,
                   seg=dict(arch=96, corner=10, oval=72, lamp=40, small=20, tube=14, bump=40, strip=60, ws=(40, 10),
                            frame=40, wheel=64, bev=3, wseg=72)),
}


def main():
    a = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else ['game']
    opt = {}
    i = 0
    while i < len(a):
        if a[i] in ('render', 'blend', 'samples', 'views'):
            opt[a[i]] = a[i + 1]
            i += 2
        else:
            opt[a[i]] = True
            i += 1
    if opt.get('game'):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        kit, wheels = build(_q(QUALITY['game']))
        export_game(wheels, OUT_GLB)
    if opt.get('render') or opt.get('blend'):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        build(_q(QUALITY['render']))
        if opt.get('render'):
            render(opt['render'], (opt.get('views') or ','.join(VIEWS)).split(','), int(opt.get('samples', 96)))
        if opt.get('blend'):
            os.makedirs(os.path.dirname(os.path.abspath(opt['blend'])), exist_ok=True)
            bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(opt['blend']))


def _q(q):
    q = dict(q)
    q['seg'] = dict(q['seg'])
    return q


if __name__ == '__main__':
    main()
