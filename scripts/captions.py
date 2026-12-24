"""Render one transparent 1080x1920 PNG per caption cue.
Blender -b --factory-startup -P captions.py -- cues.json outdir"""
import bpy, json, os, sys

cues_path, out = sys.argv[sys.argv.index('--') + 1:][:2]
out = os.path.abspath(out)
S = bpy.context.scene
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o)
FONTS = [os.environ.get('CAPTION_FONT', ''), '/System/Library/Fonts/Supplemental/Verdana Bold.ttf',
         'C:/Windows/Fonts/verdanab.ttf', '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf']
font = next((bpy.data.fonts.load(f) for f in FONTS if os.path.exists(f)), None)


def emission(name, rgba):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    e = nt.nodes.new('ShaderNodeEmission')
    e.inputs[0].default_value = rgba
    o = nt.nodes.new('ShaderNodeOutputMaterial')
    nt.links.new(e.outputs[0], o.inputs[0])
    return m


def text(mat, outline, z):
    c = bpy.data.curves.new('t', 'FONT')
    c.font, c.size, c.offset = font or c.font, .58, outline
    c.align_x = c.align_y = 'CENTER'
    c.materials.append(mat)
    o = bpy.data.objects.new('t', c)
    S.collection.objects.link(o)
    o.location = (0, -2.6, z)  # frame is 6 wide x 10.67 high
    return o


white, yellow = emission('white', (1, 1, 1, 1)), emission('yellow', (1, .72, .02, 1))
layers = [text(emission('black', (0, 0, 0, 1)), .042, 0), text(white, 0, .05)]
cam = bpy.data.cameras.new('c')
cam.type, cam.ortho_scale = 'ORTHO', 10.667
co = bpy.data.objects.new('c', cam)
co.location = (0, 0, 5)
S.collection.objects.link(co)
S.camera = co
r = S.render
r.engine = 'BLENDER_EEVEE'
r.film_transparent = True
r.resolution_x, r.resolution_y, r.resolution_percentage = 1080, 1920, 100
r.image_settings.file_format, r.image_settings.color_mode = 'PNG', 'RGBA'
S.view_settings.view_transform = 'Standard'
S.eevee.taa_render_samples = 8

for i, cue in enumerate([{'text': ''}] + json.load(open(cues_path))):  # 0000.png is blank
    loud = any(len(w) > 2 and w.isupper() for w in cue['text'].split())  # a word in CAPITALS makes its caption big and yellow
    layers[1].data.materials[0] = yellow if loud else white
    for o in layers:
        o.data.body = cue['text']
        o.scale = (1, 1, 1)
    bpy.context.view_layer.update()
    k = min(1.3 if loud else 1, 5.2 / max(layers[0].dimensions.x, .01))
    for o in layers:
        o.scale = (k, k, k)
    r.filepath = f'{out}/{i:04d}.png'
    bpy.ops.render.render(write_still=True)
