# blender -b --python tools/prep_kenney_cars.py   ->  raw/cars/car_<name>.glb
# Stand-in cars from the Kenney Car Kit (CC0, unzipped under raw/kenney_cars), reshaped into what prep_cars.py reads:
# objects with Body / Glass / Optics materials plus four Wheel objects, front along +x, z up, roughly real-world size.
import bpy, bmesh, os, math
from mathutils import Matrix

here = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(here, '..', 'raw', 'kenney_cars', 'Models', 'GLB format')
OUT = os.path.join(here, '..', 'raw', 'cars')
MODELS = dict(sedan='sedan', compact='sedan-sports', hatchback='hatchback-sports', minivan='van', pickup='truck',
              suv='suv-luxury', wagon='taxi', offroad='suv')
# Kenney cars are toy-proportioned (2.5-3 m long, 1.5 m wide); stretch length most, width least
STRETCH = (1.62, 1.16, 1.25)  # along the car, across, up (prep_cars adds its own 1.06)
# colormap.png is an 8 x 4 grid of colour cells: (row, col) from the top-left
GLASS_CELLS = {(3, 0)}
OPTIC_CELLS = {(3, 1), (3, 2)}
PAINT_ROW = 1
WHEELS = ('wheel-front-left', 'wheel-front-right', 'wheel-back-left', 'wheel-back-right')


def cell(uv):
    u = sum(c[0] for c in uv) / len(uv)
    v = sum(c[1] for c in uv) / len(uv)
    return min(3, max(0, int((1 - v) * 4))), min(7, max(0, int(u * 8)))


def drop_islands_above(bm, z):
    seen = set()
    for f in bm.faces:
        if f in seen:
            continue
        island, stack = [], [f]
        seen.add(f)
        while stack:
            g = stack.pop()
            island.append(g)
            for e in g.edges:
                for h in e.link_faces:
                    if h not in seen:
                        seen.add(h)
                        stack.append(h)
        if min(v.co.z for g in island for v in g.verts) > z:
            bmesh.ops.delete(bm, geom=island, context='FACES')


def unseam_paint(bm, uvl):
    # prep_cars welds by position and colours each vertex, so a vertex shared by paint and trim faces gives the trim
    # face one paint-coloured corner: a stripe of the stock colour under the random paint. Cut the seam and sink
    # the paint side 0.1 mm (well past the 1e-5 weld) so each side keeps its own vertices.
    paint = lambda f: cell([l[uvl].uv for l in f.loops])[0] == PAINT_ROW
    seam = [e for e in bm.edges if len(e.link_faces) == 2 and paint(e.link_faces[0]) != paint(e.link_faces[1])]
    bmesh.ops.split_edges(bm, edges=seam)
    bm.normal_update()
    for v in bm.verts:
        if any(e.is_boundary for e in v.link_edges) and v.link_faces and all(paint(f) for f in v.link_faces):
            v.co -= v.normal * 1e-4


def split_body(body, mats, strip_above=None):
    # one object per class, sharing the colormap material under the names prep_cars looks for
    out = []
    for name, keep in (('Body', lambda c: c not in GLASS_CELLS and c not in OPTIC_CELLS),
                       ('Glass', lambda c: c in GLASS_CELLS), ('Optics', lambda c: c in OPTIC_CELLS)):
        bm = bmesh.new()
        bm.from_mesh(body.data)
        if strip_above is not None:
            drop_islands_above(bm, strip_above)
        uvl = bm.loops.layers.uv.active
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if not keep(cell([l[uvl].uv for l in f.loops]))], context='FACES')
        # paint cells are gradients; carlook's paint mask would only catch part of one, leaving stripes of the
        # original colour under the random paint, so every paint face samples one flat spot of its cell
        for f in bm.faces:
            r, c = cell([l[uvl].uv for l in f.loops])
            if r == PAINT_ROW:
                for l in f.loops:
                    l[uvl].uv = ((c + 0.25) / 8, 1 - (r + 0.3) / 4)
        if name == 'Body':
            unseam_paint(bm, uvl)
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        me.materials.clear()
        me.materials.append(mats[name])
        ob = bpy.data.objects.new(name, me)
        ob.matrix_world = body.matrix_world.copy()
        bpy.context.collection.objects.link(ob)
        out.append(ob)
    return out


def convert(name, model):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=os.path.join(SRC, f'{model}.glb'))
    body = bpy.data.objects['body']
    src_mat = body.data.materials[0]
    mats = {}
    for k in ('Body', 'Glass', 'Optics', 'Tyre'):
        mats[k] = src_mat.copy()
        mats[k].name = k
    # anything parented to the body (the suv's spare tyre) becomes part of it
    for ch in list(body.children):
        if ch.type == 'MESH':
            m = ch.matrix_world.copy()
            ch.parent = None
            ch.matrix_world = m
            bpy.ops.object.select_all(action='DESELECT')
            ch.select_set(True)
            body.select_set(True)
            bpy.context.view_layer.objects.active = body
            bpy.ops.object.join()
    # the taxi's roof sign: prep_cars/pack.py add their own to the wagon
    strip = 1.12 if model == 'taxi' else None
    parts = split_body(body, mats, strip)
    wheels = []
    for i, w in enumerate(WHEELS):
        ob = bpy.data.objects[w]
        ob.name = f'Wheel_{i}'
        ob.data.materials.clear()
        ob.data.materials.append(mats['Tyre'])
        wheels.append(ob)
    keep = set(parts + wheels)
    for ob in list(bpy.data.objects):
        if ob not in keep:
            bpy.data.objects.remove(ob)
    # kenney: front along -y, left along +x  ->  front along +x, left along +y; then stretch to real size
    xf = Matrix.Diagonal((STRETCH[0], STRETCH[1], STRETCH[2], 1)) @ Matrix.Rotation(math.radians(90), 4, 'Z')
    for ob in keep:
        ob.matrix_world = xf @ ob.matrix_world
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, f'car_{name}.glb')
    bpy.ops.export_scene.gltf(filepath=path, export_format='GLB', export_yup=True, export_apply=True)
    print(name, model, {o.name: len(o.data.polygons) for o in parts})


for n, m in MODELS.items():
    convert(n, m)
