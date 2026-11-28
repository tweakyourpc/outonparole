# blender -b --python tools/carforge.py [-- name ...]   ->  raw/cars/car_<name>.glb
# Builds the eight traffic cars from dimensions instead of a downloaded pack. Each car is a loft of cross-sections
# along its length (side profile, plan shape, wheel arches, greenhouse with tumblehome), with separate glass,
# lights, bumpers and trim, in the layout prep_cars.py reads: Body / Glass / Optics materials and four Wheel
# objects, front along +x, left +y, z up. Sizes are real metres; prep_cars scales by 1.06, so we divide first.
import bpy, bmesh, math, os, sys
import numpy as np

here = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(here, '..', 'raw', 'cars')
PREP_SCALE = 1.06

# ---------------------------------------------------------------- palette (16 px blocks; prep samples +-3 px)
PAL = dict(paint=(0.72, 0.10, 0.09), trim=(0.045, 0.045, 0.05), chrome=(0.62, 0.63, 0.66), plate=(0.92, 0.91, 0.84),
           head=(0.96, 0.95, 0.90), tail=(0.78, 0.04, 0.04), grille=(0.09, 0.09, 0.10), liner=(0.025, 0.025, 0.03),
           amber=(0.95, 0.55, 0.08), glass=(0.10, 0.14, 0.18))
KEYS = list(PAL)


def uv_of(key):
    i = KEYS.index(key)
    return ((i % 4) + 0.5) / 4, 1 - ((i // 4) + 0.5) / 4


def palette_image():
    n = 64
    px = np.zeros((n, n, 4), np.float32)
    px[..., 3] = 1
    for i, k in enumerate(KEYS):
        cx, cy = i % 4, i // 4
        y0 = n - (cy + 1) * 16
        px[y0:y0 + 16, cx * 16:cx * 16 + 16, :3] = PAL[k]
    im = bpy.data.images.new('carpal', n, n)
    im.pixels.foreach_set(px.ravel())
    im.pack()
    return im


def material(name, im):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
    tx = nt.nodes.new('ShaderNodeTexImage')
    tx.image = im
    tx.interpolation = 'Closest'
    nt.links.new(tx.outputs['Color'], bsdf.inputs['Base Color'])
    return m


# ---------------------------------------------------------------- specs
# x: rear -L/2 .. front +L/2. top: (x, z) of the highest surface (bumper top, trunk, roof, hood).
# cabin: x of rear-window base, rear-window top, windshield top, windshield base. pillars: B (and C) pillar x.
def spec(L, W, wb, r, top, cabin, belt, clear=0.17, axle_x=0.0, roof_in=0.16, pillars=(), extra=(), mass=None):
    return dict(L=L, W=W, wb=wb, r=r, top=top, cabin=cabin, belt=belt, clear=clear, axle_x=axle_x, roof_in=roof_in,
                pillars=pillars, extra=extra)


SPECS = {
    'sedan': spec(4.72, 1.82, 2.78, 0.325,
                  top=[(-2.36, 0.66), (-2.30, 0.92), (-2.05, 0.99), (-1.62, 1.02), (-0.92, 1.41), (-0.55, 1.45),
                       (0.30, 1.45), (0.62, 1.40), (1.12, 1.00), (1.55, 0.95), (2.20, 0.84), (2.36, 0.64)],
                  cabin=(-1.60, -0.88, 0.62, 1.10), belt=0.97, pillars=(-0.12,), axle_x=0.05),
    'compact': spec(4.05, 1.74, 2.55, 0.31,
                    top=[(-2.025, 0.64), (-1.98, 0.98), (-1.88, 1.06), (-1.62, 1.42), (-1.30, 1.47), (0.25, 1.47),
                         (0.55, 1.42), (1.10, 1.00), (1.55, 0.93), (1.92, 0.82), (2.025, 0.62)],
                    cabin=(-1.86, -1.58, 0.52, 1.08), belt=0.98, pillars=(-0.35,), axle_x=0.0),
    'hatchback': spec(4.35, 1.78, 2.65, 0.32,
                      top=[(-2.175, 0.66), (-2.12, 0.98), (-1.98, 1.08), (-1.55, 1.40), (-1.15, 1.46),
                           (0.30, 1.46), (0.62, 1.41), (1.20, 0.99), (1.65, 0.93), (2.08, 0.82), (2.175, 0.62)],
                      cabin=(-1.96, -1.50, 0.60, 1.18), belt=0.97, pillars=(-0.30,), axle_x=0.05),
    'wagon': spec(4.82, 1.82, 2.80, 0.325,
                  top=[(-2.41, 0.66), (-2.36, 0.98), (-2.22, 1.10), (-2.02, 1.43), (-1.80, 1.47), (0.30, 1.47),
                       (0.62, 1.42), (1.15, 1.00), (1.60, 0.95), (2.30, 0.84), (2.41, 0.64)],
                  cabin=(-2.20, -1.96, 0.60, 1.13), belt=0.98, pillars=(-0.10, -1.15), axle_x=0.0),
    'minivan': spec(5.00, 1.95, 3.00, 0.34,
                    top=[(-2.50, 0.70), (-2.46, 1.05), (-2.38, 1.55), (-2.20, 1.74), (0.60, 1.76), (1.05, 1.62),
                         (1.55, 1.10), (1.95, 1.00), (2.40, 0.88), (2.50, 0.66)],
                    cabin=(-2.40, -2.22, 0.95, 1.52), belt=1.02, pillars=(0.15, -1.20), axle_x=0.10, roof_in=0.14),
    'pickup': spec(5.45, 1.98, 3.35, 0.38,
                   top=[(-2.725, 0.78), (-2.70, 1.08), (-0.82, 1.10), (-0.78, 1.82), (0.55, 1.84), (0.80, 1.80),
                        (1.25, 1.22), (1.70, 1.16), (2.60, 1.06), (2.725, 0.80)],
                   cabin=(-0.80, -0.78, 0.75, 1.22), belt=1.16, clear=0.24, pillars=(-0.05,), axle_x=-0.30,
                   roof_in=0.12, extra=('bed',)),
    'suv': spec(4.85, 1.92, 2.85, 0.37,
                top=[(-2.425, 0.76), (-2.40, 1.10), (-2.30, 1.18), (-2.12, 1.66), (-1.90, 1.74), (0.40, 1.74),
                     (0.72, 1.68), (1.28, 1.18), (1.80, 1.12), (2.32, 1.00), (2.425, 0.76)],
                cabin=(-2.28, -2.05, 0.70, 1.25), belt=1.12, clear=0.21, pillars=(-0.20, -1.25), axle_x=0.0,
                roof_in=0.13),
    'offroad': spec(4.30, 1.88, 2.50, 0.39,
                    top=[(-2.15, 0.84), (-2.14, 1.16), (-2.10, 1.80), (-2.00, 1.84), (0.55, 1.84), (0.70, 1.80),
                         (0.95, 1.24), (1.50, 1.20), (2.10, 1.14), (2.15, 0.86)],
                    cabin=(-2.08, -2.02, 0.65, 0.92), belt=1.18, clear=0.27, pillars=(-0.55,), axle_x=0.0,
                    roof_in=0.08, extra=('spare', 'rack')),
}


# ---------------------------------------------------------------- loft
def interp(pts, x):
    xs, zs = zip(*pts)
    return float(np.interp(x, xs, zs))


def half_w(s, x):
    cr = 0.30
    d = max(0.0, abs(x) - (s['L'] / 2 - cr))
    return s['W'] / 2 - cr + math.sqrt(max(cr * cr - d * d, 0.0))


def axles(s):
    return [s['axle_x'] + s['wb'] / 2, s['axle_x'] - s['wb'] / 2]


def arch_z(s, x):
    R = s['r'] + 0.07
    z = 0.0
    for ax in axles(s):
        dx = x - ax
        if abs(dx) < R:
            z = max(z, s['r'] + math.sqrt(R * R - dx * dx))
    return z


def bottom_z(s, x):
    # underbody lifts toward the ends (approach / departure angles)
    e = abs(x) - (s['L'] / 2 - 0.55)
    return s['clear'] + max(0.0, e) * 0.22


def stations(s):
    L = s['L']
    xs = set(np.round(np.arange(-L / 2, L / 2 + 1e-6, 0.16), 4))
    for ax in axles(s):
        R = s['r'] + 0.07
        xs |= set(np.round(ax + R * np.sin(np.linspace(-math.pi / 2, math.pi / 2, 11)), 4))
    xs |= {round(x, 4) for x, _ in s['top']}
    xs |= {round(x, 4) for x in s['cabin']}
    for p in s['pillars']:
        xs |= {round(p - 0.05, 4), round(p + 0.05, 4)}
    xs = sorted(x for x in xs if -L / 2 <= x <= L / 2)
    out = [xs[0]]
    for x in xs[1:]:
        if x - out[-1] > 0.012:
            out.append(x)
    out[-1] = L / 2
    return out


# ring slots (one half, y >= 0), named so faces can be classified by the segment they belong to
SLOTS = ['c_bot', 'in_bot', 'in_arch', 'out_arch', 'rocker', 'side_mid', 'belt', 'glass_top', 'roof_edge', 'c_top']
SEG_CLASS = {0: 'liner', 1: 'liner', 2: 'liner', 3: 'trim', 4: 'paint', 5: 'paint', 6: 'gh', 7: 'roofside', 8: 'roof'}


def section(s, x):
    w = half_w(s, x)
    zb = bottom_z(s, x)
    za = max(zb, arch_z(s, x))
    top = interp(s['top'], x)
    belt = min(s['belt'] + 0.02 * (-x / (s['L'] / 2)), top - 0.04)
    green = top > belt + 0.05
    rocker = max(za + 0.015, zb + 0.10)
    mid = max(rocker + 0.02, belt - 0.22)
    if green:
        h = (top - belt)
        gw = w - 0.03 - s['roof_in'] * min(1.0, h / 0.45)
        pts = [(0, zb), (w - 0.30, zb), (w - 0.30, za), (w - 0.015, za), (w, rocker), (w + 0.01, mid),
               (w - 0.02, belt), (gw, top - 0.04), (gw - 0.07, top), (0, top)]
    else:
        pts = [(0, zb), (w - 0.30, zb), (w - 0.30, za), (w - 0.015, za), (w, rocker), (w + 0.01, mid),
               (w - 0.02, belt), (w - 0.07, top - 0.012), (w - 0.16, top), (0, top)]
    return pts, green


def loft(s):
    xs = stations(s)
    bm = bmesh.new()
    rings = []
    for x in xs:
        pts, green = section(s, x)
        half = [(x, y, z) for y, z in pts]
        ring = half + [(x, -y, z) for _, y, z in reversed(half[1:-1])]
        rings.append([bm.verts.new(p) for p in ring])
    n = len(rings[0])
    nh = len(SLOTS)
    faces = []
    for i in range(len(rings) - 1):
        a, b = rings[i], rings[i + 1]
        xm = (xs[i] + xs[i + 1]) / 2
        for k in range(n):
            k2 = (k + 1) % n
            # segment index measured from the bottom centre on either side
            seg = k if k < nh - 1 else (n - k2 if k2 != 0 else 0)
            seg = min(seg, nh - 2)
            f = bm.faces.new((a[k], a[k2], b[k2], b[k]))
            faces.append((f, seg, xm, k < nh - 1))
    caps = [bm.faces.new(list(reversed(rings[0]))), bm.faces.new(rings[-1])]
    return bm, faces, caps


def classify(s, seg, xm, green):
    cls = SEG_CLASS[seg]
    rwb, rwt, wst, wsb = s['cabin']
    if cls == 'gh':
        if rwt + 0.03 < xm < wst - 0.10 and not any(abs(xm - p) < 0.05 for p in s['pillars']):
            return 'glass'
        if s['pillars'] and len(s['pillars']) > 1 and rwb + 0.05 < xm < rwt and xm < min(s['pillars']) - 0.05:
            return 'glass'
        return 'paint'
    if cls == 'roof':
        if wst + 0.04 < xm < wsb - 0.03 or rwb + 0.03 < xm < rwt - 0.04:
            return 'glass'
        return 'paint'
    if cls == 'roofside':
        return 'paint'
    return cls


# ---------------------------------------------------------------- parts
def box(bm, c, size, key, uvl, store):
    r = bmesh.ops.create_cube(bm, size=1.0)
    vs = r['verts']
    bmesh.ops.scale(bm, vec=size, verts=vs)
    bmesh.ops.translate(bm, vec=c, verts=vs)
    fs = {f for v in vs for f in v.link_faces}
    for f in fs:
        for l in f.loops:
            l[uvl].uv = uv_of(key)
    store.extend(fs)
    return fs


def cyl(bm, c, r, depth, key, uvl, store, axis='Y', seg=14):
    res = bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r, depth=depth)
    vs = res['verts']
    rot = {'Y': ('X', math.pi / 2), 'X': ('Y', math.pi / 2), 'Z': ('Z', 0.0)}[axis]
    from mathutils import Matrix
    bmesh.ops.rotate(bm, verts=vs, cent=(0, 0, 0), matrix=Matrix.Rotation(rot[1], 3, rot[0]))
    bmesh.ops.translate(bm, vec=c, verts=vs)
    fs = {f for v in vs for f in v.link_faces}
    for f in fs:
        for l in f.loops:
            l[uvl].uv = uv_of(key)
    store.extend(fs)


def unseam(bm, paint_faces):
    # prep_cars welds by position and colours per vertex: cut every paint/non-paint seam and sink the paint side
    # 0.1 mm so neither side inherits the other's colour (that showed as stripes under the random paint)
    pf = set(paint_faces)
    seam = [e for e in bm.edges if len(e.link_faces) == 2 and (e.link_faces[0] in pf) != (e.link_faces[1] in pf)]
    bmesh.ops.split_edges(bm, edges=seam)
    bm.normal_update()
    for v in bm.verts:
        if v.link_faces and all(f in pf for f in v.link_faces) and any(e.is_boundary for e in v.link_edges):
            v.co -= v.normal * 1e-4


def build(name):
    s = SPECS[name]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    im = palette_image()
    mats = {k: material(k, im) for k in ('Body', 'Glass', 'Optics', 'Tyre')}
    L, W = s['L'], s['W']

    bm, faces, caps = loft(s)
    uvl = bm.loops.layers.uv.new('UVMap')
    glass_faces, paint_faces = [], []
    for f, seg, xm, right in faces:
        key = classify(s, seg, xm, True)
        if key == 'glass':
            glass_faces.append(f)
            key = 'glass'
        for l in f.loops:
            l[uvl].uv = uv_of(key)
        if key == 'paint':
            paint_faces.append(f)
    for f in caps:
        for l in f.loops:
            l[uvl].uv = uv_of('paint')
        paint_faces.append(f)
    bm.normal_update()

    # glass goes to its own object
    gbm = bmesh.new()
    guv = gbm.loops.layers.uv.new('UVMap')
    vmap = {}
    for f in glass_faces:
        vs = []
        for v in f.verts:
            if v not in vmap:
                vmap[v] = gbm.verts.new(v.co + f.normal * 0.004)
            vs.append(vmap[v])
        g = gbm.faces.new(vs)
        for l in g.loops:
            l[guv].uv = uv_of('glass')
    bmesh.ops.delete(bm, geom=glass_faces, context='FACES')
    unseam(bm, [f for f in paint_faces if f.is_valid])

    # trim and details, kept as separate shells inside the body
    extra = []
    fz = interp(s['top'], L / 2 - 0.02)
    rz = interp(s['top'], -L / 2 + 0.02)
    bw = W - 0.22
    zb_f, zb_r = bottom_z(s, L / 2), bottom_z(s, -L / 2)
    box(bm, (L / 2 + 0.01, 0, zb_f + 0.13), (0.14, bw, 0.20), 'trim', uvl, extra)
    box(bm, (-L / 2 - 0.01, 0, zb_r + 0.13), (0.14, bw, 0.20), 'trim', uvl, extra)
    gz = (zb_f + 0.26 + fz - 0.06) / 2
    box(bm, (L / 2 + 0.005, 0, gz), (0.03, W * 0.42, max(0.08, fz - 0.06 - zb_f - 0.26)), 'grille', uvl, extra)
    box(bm, (L / 2 + 0.08, 0, zb_f + 0.13), (0.012, 0.50, 0.11), 'plate', uvl, extra)
    box(bm, (-L / 2 - 0.08, 0, zb_r + 0.17), (0.012, 0.50, 0.11), 'plate', uvl, extra)
    rwb, rwt, wst, wsb = s['cabin']
    mz = s['belt'] + 0.06
    for sgn in (1, -1):
        mx = wsb - 0.22
        box(bm, (mx, sgn * (half_w(s, mx) + 0.04), mz), (0.09, 0.15, 0.10), 'paint', uvl, extra)
        # door handles, sill trim
        box(bm, (s['axle_x'] + 0.25, sgn * (half_w(s, 0) + 0.012), s['belt'] - 0.10), (0.16, 0.02, 0.03), 'trim', uvl, extra)
    if 'bed' in s['extra']:
        bx0, bx1 = -L / 2 + 0.06, -0.86
        box(bm, ((bx0 + bx1) / 2, 0, 1.115), (bx1 - bx0, W - 0.16, 0.02), 'trim', uvl, extra)
        for sgn in (1, -1):
            box(bm, ((bx0 + bx1) / 2, sgn * (W / 2 - 0.05), 1.13), (bx1 - bx0, 0.07, 0.04), 'paint', uvl, extra)
    if 'spare' in s['extra']:
        cyl(bm, (-L / 2 - 0.13, 0, 1.05), s['r'] * 0.95, 0.24, 'trim', uvl, extra, axis='X', seg=12)
    if 'rack' in s['extra']:
        top = interp(s['top'], 0)
        for sgn in (1, -1):
            box(bm, (-0.70, sgn * (W / 2 - 0.20), top + 0.05), (2.10, 0.04, 0.04), 'trim', uvl, extra)
        for x in (-1.5, -0.7, 0.1):
            box(bm, (x, 0, top + 0.08), (0.04, W - 0.36, 0.03), 'trim', uvl, extra)
        box(bm, (L / 2 + 0.04, 0, zb_f + 0.35), (0.10, W - 0.10, 0.06), 'trim', uvl, extra)

    # lights
    obm = bmesh.new()
    ouv = obm.loops.layers.uv.new('UVMap')
    ol = []
    hz = fz - 0.10
    tz = rz - 0.12
    for sgn in (1, -1):
        box(obm, (L / 2 - 0.02, sgn * (W / 2 - 0.47), hz), (0.07, 0.28, 0.10), 'head', ouv, ol)
        box(obm, (-L / 2 + 0.02, sgn * (W / 2 - 0.45), tz), (0.07, 0.26, 0.12), 'tail', ouv, ol)

    objs = []
    for nm, b, mat in (('Body', bm, 'Body'), ('Glass', gbm, 'Glass'), ('Optics', obm, 'Optics')):
        me = bpy.data.meshes.new(nm)
        b.to_mesh(me)
        b.free()
        me.materials.append(mats[mat])
        ob = bpy.data.objects.new(nm, me)
        bpy.context.collection.objects.link(ob)
        objs.append(ob)

    # wheels: prep_cars only reads their bounding boxes, but keep them honest for the preview
    for i, (ax, sgn) in enumerate([(a, g) for a in axles(s) for g in (1, -1)]):
        bpy.ops.mesh.primitive_cylinder_add(vertices=20, radius=s['r'], depth=0.23,
                                            location=(ax, sgn * (W / 2 - 0.16), s['r']), rotation=(math.pi / 2, 0, 0))
        wh = bpy.context.active_object
        wh.name = f'Wheel_{i}'
        wh.data.materials.append(mats['Tyre'])
        for l in wh.data.uv_layers[0].data:
            l.uv = uv_of('trim')
        objs.append(wh)

    for ob in objs:
        ob.scale = [1 / PREP_SCALE] * 3
        ob.location = [c / PREP_SCALE for c in ob.location]
    bpy.context.view_layer.update()
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, f'car_{name}.glb')
    bpy.ops.export_scene.gltf(filepath=path, export_format='GLB', export_yup=True)
    tri = lambda o: sum(len(p.vertices) - 2 for p in o.data.polygons)
    print(name, {o.name: tri(o) for o in objs[:3]})


names = (sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []) or list(SPECS)
for n in names:
    build(n)
