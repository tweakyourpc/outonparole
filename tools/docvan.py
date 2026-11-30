# legion: ~/opt/blender-5.3/blender -b --python tools/docvan.py -- [game] [render DIR] [blend PATH] [samples N] [views a,b]
#   game          -> raw/cars/car_docvan.glb
#
# Doc's van from the Twin Pines Mall lot: a white step van, lower cab with a big flat windshield, a taller box body
# lettered DR. E. BROWN ENTERPRISES / 24 HR. SCIENTIFIC SERVICES on both sides, the rear doors swung open and a
# loading ramp down to the tarmac, the way it sits after the time machine has rolled out. Front +x, left +y, z up.
import bpy, bmesh, math, os, sys
import numpy as np
from mathutils import Vector, Matrix

here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, here)
import spyder as sp
from spyder import Kit, box, cyl, lathe, plate_text

OUT_GLB = os.path.join(here, '..', 'raw', 'cars', 'car_docvan.glb')
AX_F, AX_R, R = 2.05, -1.75, 0.40
TRACK = 0.98
W = 1.18                 # half width of the box
BOX = (-3.25, 1.40)      # box body along x
CAB = (1.40, 3.05)


def flip(bm):
    bmesh.ops.reverse_faces(bm, faces=bm.faces)
    return bm


def side_text(txt, x, z, w, h, sgn, game):
    # plate_text reads along -y and faces -x; turn it to read front-to-back... along the van side, facing out
    t = plate_text(txt, Vector((0, 0, 0)), w, h, game)
    out = Vector((0, sgn, 0))
    along = Vector((-1, 0, 0)) if sgn > 0 else Vector((1, 0, 0))   # read from outside: front first
    for v in t.verts:
        lx, ly, lz = v.co          # plate_text local: -x is the face normal, -y the reading direction, z up
        v.co = Vector((x, sgn * (W + 0.004), z)) + out * (-lx) + along * (-ly) + Vector((0, 0, lz))
    return t


def build(q):
    kit = Kit(q)
    G = q['game']
    S = q['seg']
    # box body: open at the back, inside walls facing in
    bx = (BOX[0] + BOX[1]) / 2
    shell = box((bx, 0, 1.92), (BOX[1] - BOX[0], 2 * W, 2.30), bevel=0.05, segs=S['bev'])
    back = [f for f in shell.faces if f.calc_center_median().x < BOX[0] + 0.02 and abs(f.normal.x) > 0.9]
    bmesh.ops.delete(shell, geom=back, context='FACES')
    kit.obj('box', shell, 'van')
    inner = box((bx - 0.02, 0, 1.92), (BOX[1] - BOX[0] - 0.06, 2 * W - 0.06, 2.24))
    bmesh.ops.delete(inner, geom=[f for f in inner.faces if f.calc_center_median().x < BOX[0] + 0.1], context='FACES')
    kit.obj('box_in', flip(inner), 'cabin', smooth=False)
    kit.obj('floor', box((bx, 0, 0.80), (BOX[1] - BOX[0] - 0.08, 2 * W - 0.1, 0.04)), 'reactor', smooth=False)
    # cab: lower and slightly narrower, raked windshield, side windows
    cab = bmesh.new()
    prof = [(CAB[0], 0.55), (CAB[1], 0.55), (CAB[1] + 0.05, 1.20), (CAB[1] - 0.10, 1.38), (CAB[1] - 0.32, 2.50),
            (CAB[0], 2.62)]
    vs = []
    for sgn in (1, -1):
        vs.append([cab.verts.new((x, sgn * (W - 0.04), z)) for x, z in prof])
    n = len(prof)
    for k in range(n):
        k2 = (k + 1) % n
        cab.faces.new((vs[0][k], vs[0][k2], vs[1][k2], vs[1][k]))
    cab.faces.new(vs[0])
    cab.faces.new(list(reversed(vs[1])))
    bmesh.ops.recalc_face_normals(cab, faces=cab.faces)
    kit.obj('cab', cab, 'van', angle=20)
    ws = box((CAB[1] - 0.19, 0, 1.94), (0.02, 2 * W - 0.2, 0.95),
             rot=Matrix.Rotation(-math.atan2(0.22, 1.12), 3, 'Y'))
    kit.obj('windshield', ws, 'glass', smooth=False)
    for sgn in (1, -1):
        kit.obj(f'sidewin{sgn}', box((CAB[0] + 0.62, sgn * (W - 0.03), 1.92), (0.80, 0.02, 0.62)), 'glass', smooth=False)
        kit.obj(f'mirror{sgn}', box((CAB[1] - 0.35, sgn * (W + 0.22), 1.85), (0.04, 0.10, 0.34), bevel=0.01), 'trim')
        kit.obj(f'mirrorarm{sgn}', box((CAB[1] - 0.35, sgn * (W + 0.10), 1.85), (0.03, 0.24, 0.03)), 'chrome')
        kit.obj(f'step{sgn}', box((CAB[0] + 0.60, sgn * (W - 0.10), 0.42), (0.60, 0.20, 0.05)), 'trim')
        # clearance lights on the box's upper front corners, tail lamps low at the back
        kit.obj(f'marker{sgn}', box((BOX[1] + 0.02, sgn * (W - 0.12), 3.04), (0.04, 0.10, 0.05)), 'amber')
        kit.obj(f'tail{sgn}', box((BOX[0] - 0.02, sgn * (W - 0.14), 0.92), (0.04, 0.14, 0.20)), 'tail')
        kit.obj(f'head{sgn}', cyl((CAB[1] + 0.06, sgn * 0.78, 0.98), 0.10, 0.05, S['small'], axis='X'), 'head')
        kit.obj(f'headring{sgn}', cyl((CAB[1] + 0.045, sgn * 0.78, 0.98), 0.12, 0.04, S['small'], axis='X'), 'chrome')
        # lettering, both sides
        kit.obj(f'name{sgn}', side_text('DR. E. BROWN ENTERPRISES', -0.85, 2.30, 3.4, 0.24, sgn, G), 'trim', smooth=False)
        kit.obj(f'line2{sgn}', side_text('24 HR. SCIENTIFIC SERVICES', -0.85, 1.98, 2.3, 0.10, sgn, G), 'trim', smooth=False)
        # rear doors swung open against the sides
        hinge = Vector((BOX[0], sgn * W, 1.92))
        door = box(Vector((0, sgn * -0.53, 0)), (0.04, 1.06, 2.20))
        bmesh.ops.rotate(door, verts=door.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(math.radians(-sgn * 100), 3, 'Z'))
        bmesh.ops.translate(door, vec=hinge, verts=door.verts)
        kit.obj(f'reardoor{sgn}', door, 'van')
    kit.obj('grille', box((CAB[1] + 0.04, 0, 0.95), (0.03, 0.90, 0.32), bevel=0.01), 'grille', smooth=False)
    kit.obj('fbumper', box((CAB[1] + 0.10, 0, 0.55), (0.12, 2 * W, 0.16), bevel=0.02), 'chrome')
    kit.obj('rbumper', box((BOX[0] - 0.05, 0, 0.62), (0.12, 2 * W, 0.14), bevel=0.02), 'trim')
    kit.obj('chassis', box((0, 0, 0.55), (6.0, 1.6, 0.25)), 'liner', smooth=False)
    # the ramp the time machine rolled down
    top, foot = Vector((BOX[0] + 0.05, 0, 0.82)), Vector((BOX[0] - 2.15, 0, 0.02))
    run = foot - top
    for sgn in (1, -1):
        r = box(Vector((0, 0, 0)), (run.length, 0.36, 0.04))
        bmesh.ops.rotate(r, verts=r.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(-math.atan2(-run.z, -run.x), 3, 'Y'))
        bmesh.ops.translate(r, vec=(top + foot) / 2 + Vector((0, sgn * 0.68, 0)), verts=r.verts)
        kit.obj(f'ramp{sgn}', r, 'reactor', smooth=False)
    plate = Vector((BOX[0] - 0.12, 0, 0.88))
    kit.obj('plate', box(plate, (0.012, 0.31, 0.155), bevel=0.004), 'plate')

    wheels = []
    for i, (ax, sgn) in enumerate([(AX_F, 1), (AX_F, -1), (AX_R, 1), (AX_R, -1)]):
        c = Vector((ax, sgn * TRACK, R))
        if G:
            wheels.append(kit.obj(f'Wheel_{i}', cyl(c, R, 0.24, 20), 'tyre'))
        else:
            seg = S['wseg']
            tyre = lathe([(R * 0.6, -0.12), (R * 0.95, -0.12), (R, -0.06), (R, 0.06), (R * 0.95, 0.12), (R * 0.6, 0.12)], seg)
            hub = lathe([(R * 0.6, 0.11), (R * 0.45, 0.10), (R * 0.2, 0.13), (0.0, 0.13)], seg)
            for b, key in ((tyre, 'tyre'), (hub, 'van')):
                if sgn < 0:
                    bmesh.ops.scale(b, vec=(1, -1, 1), verts=b.verts)
                    bmesh.ops.reverse_faces(b, faces=b.faces)
                bmesh.ops.translate(b, vec=c, verts=b.verts)
                wheels.append(kit.obj('wheelpart', b, key, game=False))
    return kit, wheels


VIEWS = {
    'side': ((-0.5, -11.0, 1.9), (-0.5, 0, 1.5), 45),
    'rear34': ((-8.5, 5.5, 2.6), (-1.5, 0, 1.2), 45),
    'front34': ((8.0, -6.0, 2.4), (0.5, 0, 1.3), 45),
}
QUALITY = {
    'game': dict(game=True, angle=30, seg=dict(small=10, bev=1, wseg=20)),
    'render': dict(game=False, angle=30, seg=dict(small=24, bev=3, wseg=48)),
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
            sp.render(opt['render'], (opt.get('views') or ','.join(VIEWS)).split(','), int(opt.get('samples', 64)),
                      VIEWS, 'docvan')
        if opt.get('blend'):
            bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(opt['blend']))


main()
