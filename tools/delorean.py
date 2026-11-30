# legion: ~/opt/blender-5.3/blender -b --python tools/delorean.py -- [game] [render DIR] [blend PATH] [samples N] [views a,b]
#   game          -> raw/cars/car_delorean.glb  (Body / Glass / Optics / Glow / Charge + four Wheel boxes)
#   render DIR    -> DIR/delorean_<view>.png
#   blend PATH    -> the full-detail scene, editable
#
# The 1985 time machine: a DMC-12 wedge in brushed stainless (4.27 m long, 1.86 m wide, 1.14 m tall, 2.41 m wheelbase,
# smaller front tyres), louvred rear window, black urethane bumpers, quad rectangular headlamps, the rear-deck reactor,
# rear vents, side conduits wrapped in coils, an OUTATIME California plate. Inside: the time-circuit display on the
# centre console (destination red, present green, last departed amber) and the flux capacitor on the bulkhead behind
# the seats. The game version keeps the side windows down so the cabin shows. No maker's badge on the grille.
import bpy, bmesh, math, os, sys
import numpy as np
from mathutils import Vector, Matrix

here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, here)
import spyder as sp
from spyder import Kit, bm_tube, box, cyl, oriented_disc, lathe, apply_bool, Surf, plate_text

OUT_GLB = os.path.join(here, '..', 'raw', 'cars', 'car_delorean.glb')

L_HALF = 2.13
AX_F, AX_R = 1.27, -1.143            # 2.413 m wheelbase; long rear overhang over the engine
R_F, R_R = 0.295, 0.332              # 195/60R14 front, 235/60R15 rear
TRACK = 0.795
BELT = 0.835

TOP = [(-2.13, 0.835), (-2.07, 0.875), (-1.60, 0.915), (-0.72, 1.125), (-0.05, 1.14), (0.60, 0.825), (2.02, 0.615),
       (2.10, 0.575), (2.13, 0.52)]
BOT = [(-2.13, 0.34), (-1.95, 0.22), (-1.40, 0.17), (1.60, 0.17), (2.00, 0.22), (2.13, 0.30)]
WID = [(-2.13, 0.85), (-2.05, 0.905), (-1.60, 0.928), (1.60, 0.928), (2.00, 0.905), (2.13, 0.84)]
WS = (-0.04, 0.58)          # windshield on the top surface
RW = (-1.57, -0.74)         # rear window (under the louvres)
SW = (-0.64, 0.50)          # door glass
GREEN = (-1.60, 0.60)
DOOR = (-0.66, 0.56)        # gullwing doors: seams along x; they hinge on the roof spine
HINGE_Y, HINGE_Z = 0.13, 1.14
DOOR_OPEN = 72.0


def lin(tab, x):
    return float(np.interp(x, [p[0] for p in tab], [p[1] for p in tab]))


def section(x):
    W, zb, top = lin(WID, x), lin(BOT, x), lin(TOP, x)
    crease = min(0.60 + 0.04 * (-x / 2.1), top - 0.05)
    green = GREEN[0] < x < GREEN[1]
    belt = min(BELT, top - 0.03) if green else top - 0.03
    pts = [(0, zb), (W - 0.22, zb), (W - 0.025, zb + 0.07), (W, crease), (W - 0.075, max(belt, crease + 0.01))]
    if green:
        gw = W - 0.075 - 0.27 * min(1.0, max(top - BELT, 0) / 0.28)
        pts += [(gw, top - 0.03), (gw - 0.06, top)]
    else:
        pts += [(W - 0.10, top - 0.012), (W - 0.15, top)]
    pts += [(HINGE_Y, top), (0, top)]           # the roof spine the doors hang from
    return pts, green


def stations(step):
    xs = set(np.round(np.arange(-2.13, 2.1301, step), 4))
    for a, b in (WS, RW, SW, GREEN, DOOR):
        xs |= {a, b, a - 0.01, b + 0.01}
    xs |= {p[0] for p in TOP}
    for ax, r in ((AX_F, R_F), (AX_R, R_R)):
        xs |= {round(ax + (r + 0.06) * s, 4) for s in (-1.05, -0.7, 0, 0.7, 1.05)}
    xs = sorted(x for x in xs if -2.13 <= x <= 2.13)
    keep = [xs[0]]
    for x in xs[1:]:
        if x - keep[-1] > 0.008:
            keep.append(x)
    return keep


def classify(seg, xm, green):
    if seg == 4 and green and SW[0] < xm < SW[1]:
        return 'sideglass'
    if seg in (5, 6, 7) and WS[0] < xm < WS[1]:
        return 'glass'
    if seg in (5, 6, 7) and RW[0] < xm < RW[1]:
        return 'rearglass'
    return {0: 'liner', 1: 'liner'}.get(seg, 'steel')


def body_bm(step, kit):
    xs = stations(step)
    keys = ['steel', 'liner', 'glass', 'rearglass', 'sideglass']
    bm = bmesh.new()
    rings, greens = [], []
    for x in xs:
        half, g = section(x)
        full = half + [(-y, z) for y, z in reversed(half[1:-1])]
        rings.append([bm.verts.new((x, y, z)) for y, z in full])
        greens.append(g)
    n = len(rings[0])
    nh = len(half)
    for i in range(len(rings) - 1):
        a, b = rings[i], rings[i + 1]
        xm = (xs[i] + xs[i + 1]) / 2
        for k in range(n):
            k2 = (k + 1) % n
            seg = k if k < nh - 1 else n - k2 if k2 else 0
            f = bm.faces.new((a[k], a[k2], b[k2], b[k]))
            f.material_index = keys.index(classify(min(seg, nh - 2), xm, greens[i] and greens[i + 1]))
    for ring in (list(reversed(rings[0])), rings[-1]):
        bm.faces.new(ring).material_index = 0
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm, keys


def build(q):
    kit = Kit(q)
    for k in ('sideglass', 'rearglass'):
        m = bpy.data.materials.new(k)
        m.use_nodes = True
        kit.mats[k] = m
    G = q['game']
    S = q['seg']
    bm, keys = body_bm(q['step'], kit)
    surf = Surf(bm)
    me = bpy.data.meshes.new('body')
    bm.to_mesh(me)
    bm.free()
    for k in keys:
        me.materials.append(kit.mats[k])
    body = bpy.data.objects.new('body', me)
    bpy.context.collection.objects.link(body)
    body['game'] = True

    for ax, r in ((AX_F, R_F), (AX_R, R_R)):
        for sgn in (1, -1):
            apply_bool(body, cyl((ax, sgn * 0.82, r + 0.015), r + 0.06, 0.74, S['arch']), 'liner', kit)

    # glass out of the shell: windshield and rear window keep glass, the door glass is wound down in the game
    bm = bmesh.new()
    bm.from_mesh(body.data)
    names = [m.name for m in body.data.materials]
    gl = {'glass': [], 'rearglass': [], 'sideglass': []}
    for f in bm.faces:
        nm = names[f.material_index]
        if nm in gl:
            gl[nm].append(f)
    side_glass = {}
    for nm, fs in gl.items():
        if G and nm == 'sideglass':
            continue
        for sgn in ((1, -1) if nm == 'sideglass' else (0,)):
            g = bmesh.new()
            vm = {}
            for f in fs:
                if sgn and f.calc_center_median().y * sgn < 0:
                    continue
                vs = []
                for v in f.verts:
                    if v not in vm:
                        vm[v] = g.verts.new(v.co - f.normal * 0.012)
                    vs.append(vm[v])
                g.faces.new(vs)
            bmesh.ops.solidify(g, geom=g.faces[:], thickness=0.005)
            ob = kit.obj(f'glass_{nm}{sgn}', g, 'darkglass' if nm == 'rearglass' and not G else 'glass', smooth=False)
            if sgn:
                side_glass[sgn] = ob
    bmesh.ops.delete(bm, geom=[f for fs in gl.values() for f in fs], context='FACES')
    bm.to_mesh(body.data)
    bm.free()
    for p in body.data.polygons:
        p.use_smooth = True
    if hasattr(body.data, 'set_sharp_from_angle'):
        body.data.set_sharp_from_angle(angle=math.radians(28))
    # a skin with an inside: the cabin walls are the shell's inner face
    nmat = len(body.data.materials)
    for _ in range(nmat):
        body.data.materials.append(kit.mats['cabin'])
    sd = body.modifiers.new('s', 'SOLIDIFY')
    sd.thickness = 0.03
    sd.offset = -1
    sd.material_offset = nmat
    sd.material_offset_rim = nmat
    sd.use_even_offset = True
    bpy.context.view_layer.objects.active = body
    bpy.ops.object.modifier_apply(modifier=sd.name)
    body.data.materials[keys.index('glass')] = kit.mats['steel']      # leftover slots, no faces use them
    body.data.materials[keys.index('rearglass')] = kit.mats['steel']
    body.data.materials[keys.index('sideglass')] = kit.mats['steel']

    # gullwing doors: everything between the seams above the sill, out from the roof spine, comes off as its own
    # piece. In the .blend each hangs from a hinge empty keyed closed at frame 1 and open at frame 40.
    bm = bmesh.new()
    bm.from_mesh(body.data)
    for sgn in (1, -1):
        door = [f for f in bm.faces if DOOR[0] < f.calc_center_median().x < DOOR[1]
                and f.calc_center_median().y * sgn > HINGE_Y - 0.03 and f.calc_center_median().z > 0.29]
        d = bmesh.new()
        vm = {}
        for f in door:
            vs = []
            for v in f.verts:
                if v not in vm:
                    vm[v] = d.verts.new(v.co)
                vs.append(vm[v])
            nf = d.faces.new(vs)
            nf.material_index = f.material_index
            nf.smooth = f.smooth
        bmesh.ops.delete(bm, geom=door, context='FACES')
        me = bpy.data.meshes.new(f'door{sgn}')
        d.to_mesh(me)
        d.free()
        for m in body.data.materials:
            me.materials.append(m)
        if hasattr(me, 'set_sharp_from_angle'):
            me.set_sharp_from_angle(angle=math.radians(28))
        dob = bpy.data.objects.new(f'door{sgn}', me)
        bpy.context.collection.objects.link(dob)
        dob['game'] = True
        dob['role'] = 'DoorL' if sgn > 0 else 'DoorR'
        if not G:
            hinge = bpy.data.objects.new(f'hinge{sgn}', None)
            hinge.location = (0, sgn * HINGE_Y, HINGE_Z)
            hinge.empty_display_size = 0.2
            bpy.context.collection.objects.link(hinge)
            bpy.context.view_layer.update()
            for ob in (dob, side_glass.get(sgn)):
                if ob:
                    ob.parent = hinge
                    ob.matrix_parent_inverse = hinge.matrix_world.inverted()
            for fr, ang in ((1, 0.0), (40, DOOR_OPEN)):
                hinge.rotation_euler = (math.radians(ang) * sgn, 0, 0)
                hinge.keyframe_insert('rotation_euler', frame=fr)
    bm.to_mesh(body.data)
    bm.free()

    # ---- nose: black urethane bumper, quad rectangular lamps, black grille, amber turn lamps
    for xs_, z0, z1, key in ((2.07, 0.21, 0.47, 'trim'), (-2.09, 0.22, 0.47, 'trim')):
        sgn = 1 if xs_ > 0 else -1
        b = box((xs_ + sgn * 0.045, 0, (z0 + z1) / 2), (0.16, 1.80, z1 - z0), bevel=0.04, segs=S['bev'])
        kit.obj(f'bumper{sgn}', b, key)
        for z in np.linspace(z0 + 0.06, z1 - 0.06, 3):          # the ribs moulded in
            kit.obj(f'rib{sgn}{z:.2f}', box((xs_ + sgn * 0.128, 0, z), (0.01, 1.70, 0.012)), 'liner', smooth=False)
    kit.obj('lamp_panel', box((2.10, 0, 0.525), (0.05, 1.60, 0.10), bevel=0.01), 'trim')
    kit.obj('grille', box((2.128, 0, 0.525), (0.02, 0.56, 0.07), bevel=0.006), 'grille', smooth=False)
    for k in range(5):
        kit.obj(f'gbar{k}', box((2.14, 0, 0.497 + k * 0.014), (0.008, 0.54, 0.004)), 'trim', smooth=False)
    for sgn in (1, -1):
        for y in (0.45, 0.64):
            kit.obj(f'hl{sgn}{y}', box((2.13, sgn * y, 0.525), (0.03, 0.165, 0.075), bevel=0.008), 'head')
            kit.obj(f'hlr{sgn}{y}', box((2.122, sgn * y, 0.525), (0.03, 0.18, 0.088), bevel=0.006), 'chrome')
        kit.obj(f'turn{sgn}', box((2.215, sgn * 0.70, 0.30), (0.02, 0.16, 0.05), bevel=0.006), 'amber')

    # ---- tail: louvred black light band with red and amber cells, plate on the bumper
    kit.obj('tailband', box((-2.135, 0, 0.66), (0.03, 1.62, 0.20), bevel=0.01), 'trim')
    for sgn in (1, -1):
        for k, y in enumerate((0.10, 0.29, 0.48, 0.67)):
            key = 'amber' if k == 3 else 'tail'
            kit.obj(f'tc{sgn}{k}', box((-2.153, sgn * y, 0.66), (0.012, 0.16, 0.14)), key, smooth=False)
        for z in np.linspace(0.59, 0.73, 6):
            kit.obj(f'tl{sgn}{z:.2f}', box((-2.162, sgn * 0.38, z), (0.008, 0.62, 0.006)), 'trim', smooth=False)
    pc = Vector((-2.217, 0, 0.36))
    kit.obj('plate', box(pc, (0.012, 0.31, 0.155), bevel=0.004), 'plate')
    face = Vector((pc.x - 0.0065, 0, pc.z))
    for txt, w, h, dz, key in (('OUTATIME', 0.262, 0.062, -0.012, 'ink'), ('California', 0.13, 0.024, 0.052, 'ink_red')):
        kit.obj(f'plate_{txt}', plate_text(txt, face + Vector((0, 0, dz)), w, h, G), key, smooth=False)

    # ---- rear-window louvres
    for k in range(9 if G else 14):
        x = RW[0] + 0.04 + (RW[1] - RW[0] - 0.08) * k / ((9 if G else 14) - 1)
        z = lin(TOP, x) + 0.03
        kit.obj(f'louvre{k}', box((x, 0, z), (0.025, 1.12, 0.012), rot=Matrix.Rotation(math.radians(-15), 3, 'Y')), 'trim',
                smooth=False)

    # ---- the time machine: reactor on the rear deck, vents, conduits with coils along the sides
    rz = lin(TOP, -1.85)
    kit.obj('reactor', cyl((-1.86, 0, rz + 0.14), 0.13, 0.30, S['round'], axis='Z'), 'reactor')
    kit.obj('reactor_cap', cyl((-1.86, 0, rz + 0.31), 0.10, 0.06, S['round'], axis='Z', r2=0.04), 'reactor')
    kit.obj('reactor_base', box((-1.86, 0, rz + 0.02), (0.34, 0.40, 0.05), bevel=0.01), 'hazard')
    for sgn in (1, -1):
        kit.obj(f'pod{sgn}', box((-1.72, sgn * 0.50, rz + 0.07), (0.50, 0.22, 0.12), bevel=0.03, segs=S['bev']), 'reactor')
        for k in range(3):    # rear vents: the six exhausts across the tail
            y = sgn * (0.22 + 0.16 * k)
            kit.obj(f'vent{sgn}{k}', box((-2.16, y, 0.83), (0.06, 0.12, 0.10), bevel=0.01), 'chrome')
            kit.obj(f'ventin{sgn}{k}', box((-2.192, y, 0.83), (0.01, 0.09, 0.07)), 'liner', smooth=False)
        pts = []
        for x in np.linspace(-1.70, 0.95, S['strip']):
            loc, nor = surf.side(x, 0.30, sgn)
            if loc:
                pts.append(loc + nor * 0.035)
        b = bmesh.new()
        bm_tube(b, pts, 0.028, S['tube'])
        kit.obj(f'conduit{sgn}', b, 'trim')
        for x in np.linspace(-1.55, -1.25, 5):
            loc, nor = surf.side(x, 0.30, sgn)
            kit.obj(f'coil{sgn}{x:.2f}', cyl(loc + nor * 0.035, 0.042, 0.03, S['small'], axis='X'), 'coil')
        for x in np.linspace(0.05, 0.75, 5):
            loc, nor = surf.side(x, 0.30, sgn)
            kit.obj(f'coilf{sgn}{x:.2f}', cyl(loc + nor * 0.035, 0.04, 0.025, S['small'], axis='X'), 'coil')
        # side intakes behind the doors
        loc, nor = surf.side(-0.92, 0.70, sgn)
        kit.obj(f'intake{sgn}', box(loc + nor * 0.004, (0.26, 0.02, 0.07), bevel=0.01), 'liner')
        if not G:     # gullwing seams and the door handle line
            for xe in (SW[0] - 0.02, 0.56):
                pts = [l + n * 0.0006 for l, n in (surf.side(xe, z, sgn) for z in np.linspace(0.27, BELT, 10)) if l]
                b = bmesh.new()
                bm_tube(b, pts, 0.0022, 6)
                kit.obj(f'seam{sgn}{xe:.2f}', b, 'liner', game=False)

    # ---- cabin: floor, bulkhead, dash, wheel, seats, the console with the time circuits, the flux capacitor
    kit.obj('floor', box((-0.10, 0, 0.27), (1.45, 1.60, 0.03)), 'cabin', smooth=False)
    kit.obj('bulkhead', box((-0.80, 0, 0.66), (0.04, 1.50, 0.78)), 'cabin', smooth=False)
    kit.obj('dash', box((0.52, 0, 0.70), (0.30, 1.60, 0.18), bevel=0.04, segs=S['bev']), 'cabin')
    kit.obj('binnacle', box((0.46, 0.36, 0.80), (0.14, 0.32, 0.08), bevel=0.02, segs=S['bev']), 'cabin')
    sw_c = Vector((0.24, 0.36, 0.72))
    tilt = Matrix.Rotation(math.radians(-60), 3, 'Y')
    c = bmesh.new()
    bmesh.ops.create_circle(c, segments=S['wheel'], radius=0.18)
    pts = [tilt @ v.co + sw_c for v in c.verts]
    c.free()
    b = bmesh.new()
    bm_tube(b, pts, 0.016, S['tube'], closed=True)
    kit.obj('wheel', b, 'trim')
    kit.obj('wheel_hub', cyl(sw_c, 0.06, 0.05, S['small'], axis='Z', rot=tilt), 'trim')
    b = bmesh.new()
    bm_tube(b, [sw_c, Vector((0.46, 0.36, 0.64))], 0.025, S['small'])
    kit.obj('column', b, 'trim')
    for sgn in (1, -1):
        y = sgn * 0.38
        lean = Matrix.Rotation(math.radians(-18), 3, 'Y')
        kit.obj(f'cushion{sgn}', box((-0.38, y, 0.36), (0.50, 0.46, 0.12), bevel=0.04, segs=S['bev']), 'seat')
        kit.obj(f'back{sgn}', box((-0.66, y, 0.66), (0.10, 0.46, 0.58), bevel=0.04, segs=S['bev'], rot=lean), 'seat')
        kit.obj(f'head{sgn}', box((-0.73, y, 1.00), (0.08, 0.26, 0.14), bevel=0.03, segs=S['bev'], rot=lean), 'seat')
    # console: runs back from the dash between the seats; the time-circuit display on its sloped face
    kit.obj('console', box((0.05, 0, 0.40), (0.90, 0.26, 0.24), bevel=0.03, segs=S['bev']), 'cabin')
    tc_c = Vector((0.30, 0, 0.60))
    slope = Matrix.Rotation(math.radians(-55), 3, 'Y')        # faces up and back at the seats
    kit.obj('tc_box', box(tc_c, (0.30, 0.26, 0.05), bevel=0.01, rot=slope), 'trim')
    fwd, up = slope @ Vector((0, 0, 1)), slope @ Vector((1, 0, 0))   # panel normal, panel "up" (toward the dash)
    rows = (('NOV 05 1955 06 00', 'led_r'), ('OCT 26 1985 01 21', 'led_g'), ('OCT 26 1985 01 20', 'led_a'))
    for k, (txt, key) in enumerate(rows):
        rc = tc_c + fwd * 0.027 + up * (0.085 - 0.085 * k)
        kit.obj(f'tc_bez{k}', box(rc - fwd * 0.002, (0.07, 0.24, 0.002), rot=slope), 'liner', smooth=False)
        if G:      # lit digit groups: month, day, year, hour, minute
            for y0, w in ((0.085, 0.05), (0.04, 0.026), (-0.006, 0.05), (-0.058, 0.026), (-0.094, 0.026)):
                kit.obj(f'tc{k}{y0}', box(rc + fwd * 0.002 + Vector((0, y0, 0)), (0.04, w, 0.002), rot=slope), key,
                        smooth=False)
        else:
            # plate_text reads along -y, up +z and faces -x, as seen from the driver's seat; tip it onto the panel
            t = plate_text(txt, Vector((0, 0, 0)), 0.21, 0.028, False)
            R = Matrix((-fwd, Vector((0, 1, 0)), up)).transposed()
            for v in t.verts:
                v.co = rc + fwd * 0.002 + R @ v.co
            kit.obj(f'tc_txt{k}', t, key, smooth=False)
    # flux capacitor: grey box on the bulkhead between the headrests, three glowing tubes in a Y behind a window
    fc = Vector((-0.775, 0, 0.84))
    kit.obj('fc_box', box(fc, (0.10, 0.30, 0.38), bevel=0.012, segs=S['bev']), 'reactor')
    kit.obj('fc_window', box(fc + Vector((0.052, 0, 0)), (0.006, 0.24, 0.31)), 'liner', smooth=False)
    hub = fc + Vector((0.058, 0, 0.0))
    for a in (math.radians(90 + 50), math.radians(90 - 50), math.radians(-90)):
        end = hub + Vector((0, 0.115 * math.cos(a), 0.135 * math.sin(a)))
        b = bmesh.new()
        bm_tube(b, [hub, end], 0.011, S['small'])
        kit.obj(f'fc_tube{a:.2f}', b, 'flux')
        kit.obj(f'fc_cap{a:.2f}', cyl(end + Vector((0.004, 0, 0)), 0.024, 0.02, S['small'], axis='X'), 'chrome')
    kit.obj('fc_core', cyl(hub + Vector((0.004, 0, 0)), 0.022, 0.016, S['small'], axis='X'), 'flux')
    for sgn in (1, -1):       # the cables down from its corners
        b = bmesh.new()
        bm_tube(b, [fc + Vector((0, sgn * 0.13, -0.19)), fc + Vector((-0.01, sgn * 0.22, -0.40)),
                    fc + Vector((-0.02, sgn * 0.30, -0.55))], 0.014, S['small'])
        kit.obj(f'fc_cable{sgn}', b, 'trim')

    # ---- wheels: turbine-style alloys; staggered sizes in the render, one size for the game (prep reads one radius)
    wheels = []
    for i, (ax, sgn) in enumerate([(AX_F, 1), (AX_F, -1), (AX_R, 1), (AX_R, -1)]):
        r = R_F if ax > 0 else R_R
        c = Vector((ax, sgn * TRACK, r))
        if G:
            wheels.append(kit.obj(f'Wheel_{i}', cyl(Vector((ax, sgn * TRACK, 0.315)), 0.315, 0.21, 20), 'tyre'))
        else:
            wheels.append(turbine(kit, c, r, sgn, S))
    return kit, wheels


def turbine(kit, c, r, sgn, S):
    seg = S['wseg']
    w = 0.10 if r < 0.31 else 0.12
    tyre = lathe([(r * 0.60, -w), (r * 0.70, -w * 1.05), (r * 0.95, -w * 0.95), (r, -w * 0.5), (r, w * 0.5),
                  (r * 0.95, w * 0.95), (r * 0.70, w * 1.05), (r * 0.60, w)], seg)
    disc = lathe([(r * 0.60, w * 0.95), (r * 0.57, w * 0.80), (r * 0.30, w * 0.70), (r * 0.16, w * 0.85),
                  (0.0, w * 0.86)], seg)
    slots = bmesh.new()
    for k in range(10):
        a = 2 * math.pi * k / 10
        rr = r * 0.44
        v = bmesh.ops.create_cube(slots, size=1.0)['verts']
        bmesh.ops.scale(slots, vec=(r * 0.22, 0.01, 0.035), verts=v)
        bmesh.ops.rotate(slots, verts=v, cent=(0, 0, 0), matrix=Matrix.Rotation(-a, 3, 'Y'))
        bmesh.ops.translate(slots, vec=(rr * math.cos(a), w * 0.74, rr * math.sin(a)), verts=v)
    obs = []
    for b, key in ((tyre, 'tyre'), (disc, 'chrome'), (slots, 'liner')):
        if sgn < 0:
            bmesh.ops.scale(b, vec=(1, -1, 1), verts=b.verts)
            bmesh.ops.reverse_faces(b, faces=b.faces)
        bmesh.ops.translate(b, vec=c, verts=b.verts)
        obs.append(kit.obj('wheelpart', b, key, game=False))
    return obs


VIEWS = {
    'front34': ((5.4, -4.0, 1.35), (0.15, 0, 0.55), 50),
    'rear34': ((-5.2, 4.3, 2.0), (-0.3, 0, 0.55), 50),
    'side': ((0.0, -9.5, 0.80), (0.0, 0, 0.62), 50),
    'front': ((9.0, 0, 0.9), (0, 0, 0.60), 70),
    'rear': ((-9.0, 0, 1.1), (0, 0, 0.62), 70),
    'top': ((0.0, 0, 11.0), (0.0, 0, 0), 50),
    'cabin': ((-0.05, -1.55, 1.05), (-0.25, 0.2, 0.72), 24),
    'circuits': ((-0.25, -0.30, 1.02), (0.30, 0.0, 0.60), 40),
    'flux': ((0.05, -0.55, 0.95), (-0.77, 0.0, 0.84), 40),
    'plate': ((-3.6, -0.9, 0.75), (-2.2, 0, 0.36), 60),
    'doors': ((4.6, -4.4, 2.3), (-0.1, 0, 0.75), 42),           # rendered at frame 40, doors up
}

QUALITY = {
    'game': dict(game=True, step=0.15, angle=28,
                 seg=dict(arch=18, round=10, small=8, tube=5, strip=10, wheel=14, bev=1, wseg=20)),
    'render': dict(game=False, step=0.03, angle=28,
                   seg=dict(arch=72, round=32, small=20, tube=12, strip=40, wheel=48, bev=3, wseg=64)),
}


def main():
    a = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else ['game']
    opt, i = {}, 0
    while i < len(a):
        if a[i] in ('render', 'blend', 'samples', 'views'):
            opt[a[i]] = a[i + 1]
            i += 2
        else:
            opt[a[i]] = True
            i += 1
    if opt.get('game'):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        kit, wheels = build(sp._q(QUALITY['game']))
        sp.export_game(wheels, OUT_GLB)
    if opt.get('render') or opt.get('blend'):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        build(sp._q(QUALITY['render']))
        if opt.get('render'):
            views = (opt.get('views') or ','.join(VIEWS)).split(',')
            closed = [v for v in views if v != 'doors']
            bpy.context.scene.frame_set(1)
            if closed:
                sp.render(opt['render'], closed, int(opt.get('samples', 96)), VIEWS, 'delorean')
            if 'doors' in views:
                bpy.context.scene.frame_set(40)
                sp.render(opt['render'], ['doors'], int(opt.get('samples', 96)), VIEWS, 'delorean')
                bpy.context.scene.frame_set(1)
        if opt.get('blend'):
            os.makedirs(os.path.dirname(os.path.abspath(opt['blend'])), exist_ok=True)
            bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(opt['blend']))


main()
