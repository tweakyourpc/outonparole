# blender -b --python tools/carforge_preview.py -- <out_dir>   ->  <out_dir>/cars_front.png, cars_rear.png
# Contact sheet of raw/cars/car_*.glb in a 4 x 2 grid, rendered with Cycles on the GPU when one is available.
import bpy, math, os, sys
from mathutils import Vector

here = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(here, '..', 'raw', 'cars')
NAMES = os.environ.get('CARS', 'sedan compact hatchback wagon minivan pickup suv offroad').split()
GLASS_DEBUG = bool(os.environ.get('GLASS_DEBUG'))
out_dir = sys.argv[sys.argv.index('--') + 1] if '--' in sys.argv else os.path.join(here, '..', 'runs', 'cars')
os.makedirs(out_dir, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
for i, n in enumerate(NAMES):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=os.path.join(SRC, f'car_{n}.glb'))
    off = Vector(((i % 4) * 0.0, (i % 4) * 3.2 - 4.8, 0)) + Vector((-(i // 4) * 7.0, 0, 0))
    for ob in set(bpy.data.objects) - before:
        if ob.parent is None:
            ob.location += off

bpy.ops.mesh.primitive_plane_add(size=60, location=(0, 0, 0))
floor = bpy.context.active_object
fm = bpy.data.materials.new('floor')
fm.use_nodes = True
fm.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (0.42, 0.43, 0.45, 1)
floor.data.materials.append(fm)

for m in bpy.data.materials:
    if m.name.startswith('Glass') and m.use_nodes:
        b = m.node_tree.nodes.get('Principled BSDF')
        if b:
            b.inputs['Roughness'].default_value = 0.05
            b.inputs['Metallic'].default_value = 0.4
            if GLASS_DEBUG:
                b.inputs['Emission Color'].default_value = (0, 1, 0, 1)
                b.inputs['Emission Strength'].default_value = 3
    if m.name.startswith('Body') and m.use_nodes:
        b = m.node_tree.nodes.get('Principled BSDF')
        if b:
            b.inputs['Roughness'].default_value = 0.3

world = bpy.data.worlds.new('w')
sc.world = world
world.use_nodes = True
world.node_tree.nodes['Background'].inputs['Color'].default_value = (0.75, 0.82, 0.92, 1)
world.node_tree.nodes['Background'].inputs['Strength'].default_value = 0.9
bpy.ops.object.light_add(type='SUN', rotation=(math.radians(50), math.radians(15), math.radians(-30)))
bpy.context.active_object.data.energy = 3.5

sc.render.engine = 'CYCLES'
sc.cycles.samples = 48
sc.cycles.use_denoising = True
try:
    prefs = bpy.context.preferences.addons['cycles'].preferences
    prefs.compute_device_type = 'OPTIX'
    prefs.get_devices()
    for d in prefs.devices:
        d.use = True
    sc.cycles.device = 'GPU'
except Exception as e:
    print('cpu render:', e)
sc.render.resolution_x, sc.render.resolution_y = 1800, 900
sc.view_settings.view_transform = 'Standard'

cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam'))
sc.collection.objects.link(cam)
sc.camera = cam
cam.data.type = 'ORTHO'
cam.data.ortho_scale = 16.5
centre = Vector((-3.5, 0, 0.7))
views = (('front', 35), ('rear', 215))
if len(NAMES) == 1:
    centre, cam.data.ortho_scale = Vector((0, -4.8, 0.8)), 6.5
    views = (('side', 90), ('front', 35), ('rear', 215))
for tag, az in views:
    a = math.radians(az)
    cam.location = centre + Vector((math.cos(a) * 20, math.sin(a) * 20, 9))
    cam.rotation_euler = (centre - cam.location).to_track_quat('-Z', 'Y').to_euler()
    sc.render.filepath = os.path.join(out_dir, f'cars_{tag}.png')
    bpy.ops.render.render(write_still=True)
    print('wrote', sc.render.filepath)
