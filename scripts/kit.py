"""Blender side of the 3D short kit: a sample character, props, sets and a keyframe player.
Not run by hand; animate.py calls it:
Blender -b --factory-startup -P kit.py -- story.json shot_number outdir percent samples frames(all | t1,t2)"""
import bpy, json, math, os, random, sys
from mathutils import Vector

STORY, SHOT, OUT, PERCENT, SAMPLES, FRAMES = sys.argv[sys.argv.index('--') + 1:][:6]
story = json.load(open(STORY))
LIBRARY = os.path.expanduser(os.environ.get('SHORT_CHARACTERS', '~/3d-characters'))


def find_character(who):
    """A character described in the story, or a saved one: <library>/<name>/character.json. The story can override parts of it."""
    here = story.get('characters', {}).get(who, {})
    home = os.path.dirname(os.path.abspath(STORY))
    saved = {}
    name = here.get('saved', who) or ''
    path = os.path.join(LIBRARY, name, 'character.json')
    if name and os.path.basename(name) == name and os.path.exists(path):
        saved = json.load(open(path))
        outfit = here.get('outfit')
        if outfit:
            if outfit not in saved.get('outfits', {}):
                sys.exit(f'{name} has no outfit "{outfit}"')
            wear = saved['outfits'][outfit]
            saved = {**saved, **wear, 'colors': {**saved.get('colors', {}), **wear.get('colors', {})}}
        if saved.get('face', {}).get('scan'):
            saved['face']['scan'] = os.path.join(os.path.dirname(path), saved['face']['scan'])
    elif 'saved' in here or (who and not here and who != 'hero'):
        sys.exit(f'Unknown character: {name}. Add it to "characters" or save it in {LIBRARY}')
    out = {**saved, **here}
    out.pop('saved', None)
    for part in ('colors', 'face'):
        if saved.get(part) or here.get(part):
            out[part] = {**saved.get(part, {}), **here.get(part, {})}
    if here.get('face', {}).get('scan'):
        out['face']['scan'] = os.path.join(home, here['face']['scan'])
    return out


shot = story['shots'][int(SHOT)]
FPS = 30
S = bpy.context.scene
rad = math.radians
for _o in list(bpy.data.objects):
    bpy.data.objects.remove(_o)


# ---------------------------------------------------------------- materials
def rgba(h):
    h = h.lstrip('#')
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return [x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in c] + [1]


_mats = {}


def mat(color, rough=.6, glow=0):
    key = (color, rough, glow)
    if key not in _mats:
        m = bpy.data.materials.new(color)
        m.use_nodes = True
        b = m.node_tree.nodes['Principled BSDF']
        b.inputs['Base Color'].default_value = rgba(color)
        b.inputs['Roughness'].default_value = rough
        if glow:
            b.inputs['Emission Color'].default_value = rgba(color)
            b.inputs['Emission Strength'].default_value = glow
        _mats[key] = m
    return _mats[key]


def xray_mat(color='#27B4FF'):
    key = ('xray', color)
    if key not in _mats:
        m = bpy.data.materials.new('xray')
        m.use_nodes = True
        nt = m.node_tree
        nt.nodes.clear()
        N, L = nt.nodes.new, nt.links.new
        out, mix, clear, glow = N('ShaderNodeOutputMaterial'), N('ShaderNodeMixShader'), N('ShaderNodeBsdfTransparent'), N('ShaderNodeEmission')
        edge, amount = N('ShaderNodeLayerWeight'), N('ShaderNodeMapRange')
        glow.inputs[0].default_value = rgba(color)
        glow.inputs[1].default_value = 1.0
        edge.inputs['Blend'].default_value = .35
        amount.inputs['To Min'].default_value, amount.inputs['To Max'].default_value = .16, .9
        L(edge.outputs['Facing'], amount.inputs['Value'])
        L(amount.outputs[0], mix.inputs[0])
        L(clear.outputs[0], mix.inputs[1])
        L(glow.outputs[0], mix.inputs[2])
        L(mix.outputs[0], out.inputs[0])
        m.surface_render_method = 'BLENDED'
        m.use_backface_culling = True
        _mats[key] = m
    return _mats[key]


def smoke_mat(color):
    key = ('smoke', color)
    if key not in _mats:
        m = bpy.data.materials.new('smoke')
        m.use_nodes = True
        nt = m.node_tree
        N, L = nt.nodes.new, nt.links.new
        skin, out = nt.nodes['Principled BSDF'], nt.nodes['Material Output']
        skin.inputs['Base Color'].default_value, skin.inputs['Roughness'].default_value = rgba(color), 1
        edge, amount, clear, mix = N('ShaderNodeLayerWeight'), N('ShaderNodeMapRange'), N('ShaderNodeBsdfTransparent'), N('ShaderNodeMixShader')
        edge.inputs['Blend'].default_value = .5
        amount.interpolation_type = 'SMOOTHSTEP'  # solid in the middle, nothing at the edge
        amount.inputs['From Min'].default_value, amount.inputs['From Max'].default_value = .1, .85
        amount.inputs['To Min'].default_value, amount.inputs['To Max'].default_value = .3, 0
        L(edge.outputs['Facing'], amount.inputs['Value'])
        L(amount.outputs[0], mix.inputs[0])
        L(clear.outputs[0], mix.inputs[1])
        L(skin.outputs[0], mix.inputs[2])
        L(mix.outputs[0], out.inputs[0])
        m.surface_render_method = 'BLENDED'
        m.use_backface_culling = True
        _mats[key] = m
    return _mats[key]


# ---------------------------------------------------------------- shapes
def add(data, parent=None, at=(0, 0, 0), turn=(0, 0, 0), m=None, size=(1, 1, 1)):
    o = bpy.data.objects.new('o', data)
    S.collection.objects.link(o)
    o.parent, o.location, o.rotation_euler, o.scale = parent, at, turn, size
    if m:
        data.materials.append(m)
    return o


def empty(parent=None, at=(0, 0, 0)):
    return add(None, parent, at)


def mesh(verts, faces, smooth=True):
    me = bpy.data.meshes.new('m')
    me.from_pydata(verts, [], faces)
    if smooth:
        me.polygons.foreach_set('use_smooth', [True] * len(me.polygons))
    me.update()
    return me


def tube(rings, m, parent, at=(0, 0, 0), n=16):
    """Smooth body part from rings of (z, radius x, radius y, y offset)."""
    v = [(rx * math.cos(6.28318 * i / n), y + ry * math.sin(6.28318 * i / n), z) for z, rx, ry, y in rings for i in range(n)]
    f = [(r * n + i, r * n + (i + 1) % n, (r + 1) * n + (i + 1) % n, (r + 1) * n + i) for r in range(len(rings) - 1) for i in range(n)]
    f += [tuple(reversed(range(n))), tuple(range((len(rings) - 1) * n, len(rings) * n))]
    if rings[0][0] > rings[-1][0]:
        f = [tuple(reversed(q)) for q in f]
    o = add(mesh(v, f), parent, at, m=m)
    s = o.modifiers.new('s', 'SUBSURF')
    s.levels = s.render_levels = 2
    return o


def limb(length, r1, r2, m, parent):
    """Rounded limb hanging down from the joint."""
    return tube([(r1 * .95, r1 * .3, r1 * .3, 0), (r1 * .6, r1 * .85, r1 * .85, 0), (0, r1, r1, 0), (-length * .5, (r1 + r2) / 2, (r1 + r2) / 2, 0),
                 (-length, r2, r2, 0), (-length - r2 * .6, r2 * .8, r2 * .8, 0), (-length - r2 * .9, r2 * .3, r2 * .3, 0)], m, parent)


def ball(size, m, parent=None, at=(0, 0, 0), turn=(0, 0, 0)):
    n, k = 24, 14
    v = [(math.sin(math.pi * j / k) * math.cos(6.28318 * i / n), math.sin(math.pi * j / k) * math.sin(6.28318 * i / n), math.cos(math.pi * j / k)) for j in range(k + 1) for i in range(n)]
    f = [((j + 1) * n + i, (j + 1) * n + (i + 1) % n, j * n + (i + 1) % n, j * n + i) for j in range(k) for i in range(n)]
    return add(mesh(v, f), parent, at, turn, m, size if isinstance(size, (tuple, list)) else (size,) * 3)


def box(size, m, parent=None, at=(0, 0, 0), turn=(0, 0, 0), bevel=.02):
    x, y, z = [s / 2 for s in size]
    v = [(a * x, b * y, c * z) for a in (-1, 1) for b in (-1, 1) for c in (-1, 1)]
    f = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    o = add(mesh(v, f, False), parent, at, turn, m)
    if bevel:
        b = o.modifiers.new('b', 'BEVEL')
        b.width, b.segments = bevel, 3
    return o


def torus(R, r, m, parent=None, at=(0, 0, 0), turn=(0, 0, 0)):
    n, k = 48, 10
    v = [((R + r * math.cos(6.28318 * j / k)) * math.cos(6.28318 * i / n), (R + r * math.cos(6.28318 * j / k)) * math.sin(6.28318 * i / n), r * math.sin(6.28318 * j / k)) for i in range(n) for j in range(k)]
    f = [(i * k + j, ((i + 1) % n) * k + j, ((i + 1) % n) * k + (j + 1) % k, i * k + (j + 1) % k) for i in range(n) for j in range(k)]
    return add(mesh(v, f), parent, at, turn, m)


def sweep(points, radii, m, parent, n=10):
    """Tapered tube along a path; radii = [(across, thick), ...]. Used for hair locks, brows, moustache."""
    pts, v = [Vector(p) for p in points], []
    for i, p in enumerate(pts):
        d = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        out = Vector((p.x, p.y, p.z - .13))  # away from the middle of the head
        out = (out - d * out.dot(d)).normalized()
        side = d.cross(out)
        a, b = radii[i]
        v += [p + side * a * math.cos(6.28318 * k / n) + out * b * math.sin(6.28318 * k / n) for k in range(n)]
    f = [(j * n + k, j * n + (k + 1) % n, (j + 1) * n + (k + 1) % n, (j + 1) * n + k) for j in range(len(pts) - 1) for k in range(n)]
    f += [tuple(reversed(range(n))), tuple(range((len(pts) - 1) * n, len(pts) * n))]
    o = add(mesh(v, f), parent, m=m)
    o.modifiers.new('s', 'SUBSURF').render_levels = 2
    return o


def curve(table, x):
    """Read a value from [(x, y), ...] with straight lines between."""
    for (a, p), (b, q) in zip(table, table[1:]):
        if x <= b:
            return p + (q - p) * max(0, (x - a) / (b - a))
    return table[-1][1]


# ---------------------------------------------------------------- character
# Angles in degrees. arm = [forward, out to the side, elbow bend]; leg = [forward, side, knee bend].
POSES = {
    'stand':    dict(lean=0, nod=0, look=0, arm_l=[4, 9, 12], arm_r=[4, 9, 12], leg_l=[0, 4, 0], leg_r=[0, 4, 0]),
    'ready':    dict(lean=22, nod=-12, look=0, arm_l=[-35, 14, 20], arm_r=[-35, 14, 20], leg_l=[48, 5, 82], leg_r=[48, 5, 82]),
    'jump':     dict(lean=6, nod=-8, look=0, arm_l=[140, 25, 20], arm_r=[140, 25, 20], leg_l=[25, 6, 55], leg_r=[-12, 6, 35]),
    'fall':     dict(lean=8, nod=14, look=0, arm_l=[40, 95, 25], arm_r=[40, 95, 25], leg_l=[22, 12, 35], leg_r=[-6, 12, 22]),
    'stiff':    dict(lean=0, nod=0, look=0, arm_l=[0, 24, 4], arm_r=[0, 24, 4], leg_l=[0, 3, 0], leg_r=[0, 3, 0]),
    'crouch':   dict(lean=38, nod=-22, look=0, arm_l=[55, 22, 35], arm_r=[55, 22, 35], leg_l=[88, 9, 128], leg_r=[88, 9, 128]),
    'hands_up': dict(lean=-4, nod=-6, look=0, arm_l=[165, 18, 14], arm_r=[165, 18, 14], leg_l=[0, 7, 0], leg_r=[0, 7, 0]),
    'think':    dict(lean=2, nod=6, look=12, arm_l=[4, 9, 12], arm_r=[42, 2, 128], leg_l=[0, 5, 0], leg_r=[0, 5, 0]),
    'point':    dict(lean=2, nod=0, look=0, arm_l=[4, 9, 12], arm_r=[88, 4, 4], leg_l=[4, 5, 0], leg_r=[-4, 5, 0]),
    'shocked':  dict(lean=-9, nod=-4, look=0, arm_l=[60, 40, 105], arm_r=[60, 40, 105], leg_l=[-6, 8, 6], leg_r=[8, 8, 6]),
    'sit':      dict(lean=4, nod=0, look=0, arm_l=[35, 8, 30], arm_r=[35, 8, 30], leg_l=[90, 6, 90], leg_r=[90, 6, 90]),
    'lie':      dict(lean=0, nod=0, look=0, arm_l=[0, 40, 8], arm_r=[0, 40, 8], leg_l=[0, 8, 0], leg_r=[0, 8, 0]),
}
# brow height, brow slant, eye openness, mouth width, mouth height, mouth curve (-1 sad .. 1 happy)
MOODS = {'neutral': (0, 0, 1, .034, .004, .2), 'happy': (.006, 0, .92, .046, .0045, 1), 'scared': (.018, -16, 1.25, .034, .036, 0),
         'pain': (-.012, 20, .35, .044, .010, -1), 'angry': (-.012, 22, .8, .038, .005, -1), 'curious': (.014, 0, 1.1, .03, .008, 0)}
THIGH, SHIN, ANKLE = .43, .42, .09


class Character:
    def __init__(self, spec):
        c = dict(top='#F4B41A', trousers='#3D6493', shoes='#F2F2F2', skin='#D9A27C', hair='#2B1B14')
        c.update(spec.get('colors', {}))
        self.xray = spec.get('xray', False)
        self.o = spec
        wide = 1.1 if spec.get('build') == 'sturdy' else 1
        x = xray_mat(spec.get('xray_color', '#27B4FF'))
        top, leg, shoe, skin, hair = (x,) * 5 if self.xray else (mat(c['top'], .8), mat(c['trousers'], .85), mat(c['shoes'], .5), mat(c['skin'], .5), mat(c['hair'], .7))
        self.root = empty()
        self.pelvis = empty(self.root)
        self.spine = empty(self.pelvis, (0, 0, .04))
        self.j = {'hips': self.pelvis, 'spine': empty(self.spine, (0, 0, .25)), 'chest': empty(self.spine, (0, -.02, .38))}
        R = spec.get('head') == 'real' and not self.xray  # one-piece body, see realbody.py
        if R:
            wide = 1.04
        self.THIGH, self.SHIN = THIGH, SHIN
        # body
        if not R:
            tube([(-.13, .06, .06, 0), (-.10, .135, .105, 0), (0, .165, .118, 0), (.07, .158, .112, 0), (.10, .10, .08, 0)], leg, self.pelvis)
            tube([(-.05, .12, .09, 0), (-.045, .172, .128, 0), (.03, .176, .132, 0), (.18, .168, .125, -.004), (.34, .192, .13, -.004), (.43, .182, .115, 0),
              (.485, .12, .088, .005), (.51, .055, .05, .005)], top, self.spine).scale = (wide, (wide + 1) / 2, 1)
        self.neck = empty(self.spine, (0, .005, .50 if R else .49))
        throat = tube([(-.05, .058, .058, 0), (.10, .052, .052, 0), (.13, .03, .03, 0)], skin, self.neck)
        throat.scale = (1 + (wide - 1) * 2,) * 2 + (1,)
        style = spec.get('top', 'hoodie')
        if R:
            pass
        elif not self.xray and style != 'hoodie':
            self.shirt(style, c, top, skin, (wide + 1) / 2)
        elif not self.xray:  # hood, pocket, drawstrings
            h = torus(.095, .036, top, self.spine, (0, .035, .487), (rad(-24), 0, 0))
            h.scale = (1.08, 1.05, 1.1)
            box((.2, .03, .1), top, self.spine, (0, -.122, .07), bevel=.014)
            for s in (-1, 1):
                tube([(0, .005, .005, 0), (-.05, .005, .005, 0), (-.1, .006, .006, 0)], mat('#FFFFFF'), self.spine, (s * .04, -.128, .42), 8)
        # head
        self.head = empty(self.neck, (0, -.004 if R else 0, .052 if R else .08))
        self.head.scale = (1.14,) * 3
        self.j['head'] = empty(self.head, (0, 0, .15))
        jaw = .011 if spec.get('jaw') == 'broad' else 0
        self.skull = [(-.005, .03 + jaw, .03, -.035), (.005, .062 + jaw, .06, -.03), (.05, .098 + jaw, .098, -.018), (.11, .118 + jaw * .4, .118, -.004), (.17, .124, .13, 0),
                      (.23, .116, .124, .004), (.28, .082, .09, .006), (.30, .03, .034, .006)]
        self.real = None
        self.face = []
        if spec.get('head') == 'real' and not self.xray:  # measured face with hair strands, see realhead.py
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            from realhead import RealHead
            seat = empty(self.head, (0, -.012, .112))
            seat.scale = (1.0,) * 3
            look = {k: c[k] for k in ('skin', 'hair', 'lips') if k in spec.get('colors', {})}
            if spec.get('face', {}).get('scan'):
                if spec['face'].get('style', 'design') == 'photo':
                    from photohead import PhotoHead as RealHead
                else:
                    from designhead import DesignHead as RealHead
            self.real = RealHead(seat, {**look, **spec.get('face', {})})
            c['skin'] = self.real.f['skin']  # hands and neck match the face
            skin = mat(c['skin'], .5)
            throat.data.materials[0] = skin
        else:
            tube(self.skull, skin, self.head, n=20)
        if not self.xray and not self.real:
            white, dark, iris = mat('#FFFFFF', .25), mat('#0C0C10', .2), mat('#4A2C17', .25)
            if spec.get('nose') == 'broad':
                ball((.0195, .027, .019), skin, self.head, (0, -.127, .101))
                ball((.012, .02, .04), skin, self.head, (0, -.119, .128), (rad(-14), 0, 0))
                for s in (-1, 1):
                    ball((.0125, .015, .0125), skin, self.head, (s * .0175, -.119, .096))
            else:
                ball((.017, .024, .02), skin, self.head, (0, -.124, .105))
            for s in (-1, 1):
                ball((.016, .028, .036), skin, self.head, (s * .122, .004, .125))
                e = empty(self.head, (s * .046, -.104, .145))
                ball((.027, .019, .022), white, e)
                ball((.0135, .008, .0145), iris, e, (0, -.0145, 0))
                ball((.007, .005, .0075), dark, e, (0, -.0205, 0))
                ball((.0028, .002, .0028), mat('#FFFFFF', .2, 2), e, (.004, -.0255, .005))
                if spec.get('eyelids'):
                    ball((.0305, .021, .0125), skin, self.head, (s * .046, -.1035, .1655))
                if spec.get('brows') == 'thick':
                    b = empty(self.head, (s * .047, -.121, .186))
                    sweep([(-s * .031, -.001, -.011), (-s * .012, -.004, -.007), (s * .012, -.002, -.002), (s * .036, .014, -.010)],
                              [(.008, .005), (.0098, .0065), (.0085, .006), (.003, .003)], hair, b)
                else:
                    b = box((.05, .014, .011), hair, self.head, (s * .047, -.121, .186), bevel=.005)
                self.face.append((s, e, b))
            lip = mat(c.get('lips', '#5A1F1C'), .6)
            self.mouth = add(mesh([(0, 0, 0)] * 104, [(j * 8 + k, j * 8 + (k + 1) % 8, (j + 1) * 8 + (k + 1) % 8, (j + 1) * 8 + k) for j in range(12) for k in range(8)]), self.head, m=lip)
            self.mouth_open = ball(1, lip, self.head, (0, -.116, .05))
            self.hole = ball(1, mat('#3A1013', .7), self.head, (0, -.1195, .05))
            if spec.get('beard'):
                self.beard(hair)
            if spec.get('hair') == 'swept':
                self.swept(hair)
            rnd = random.Random(4)
            for i in range(150 if spec.get('hair', 'curly') == 'curly' else 0):  # curls over the crown and back
                a, z = i * 2.39996, 1 - (i + .5) / 150 * 1.25
                r = math.sqrt(max(0, 1 - z * z))
                p = Vector((r * math.cos(a) * .124, r * math.sin(a) * .13 + .012, z * .125 + .185))
                if p.y < -.03 and p.z < .232 or p.z < .10:
                    continue
                ball(rnd.uniform(.022, .031), hair, self.head, p)
        # limbs
        self.limbs = {}
        for side, s in (('l', 1), ('r', -1)):
            sh = empty(self.spine, (s * .178, .004, .384) if R else (s * .178 * wide, 0, .405))
            sh.rotation_mode = 'YXZ'  # sideways first, then forward: raised arms stay beside the head
            up, fore = (.292, .250) if R else (.27, .235)
            if not R:
                limb(.27, .066, .053, top, sh)
            el = empty(sh, (0, 0, -up))
            if R:
                pass
            elif spec.get('sleeves') == 'rolled' and not self.xray:
                limb(.21, .046, .031, skin, el)
                tube([(.03, .05, .05, 0), (0, .056, .056, 0), (-.05, .057, .057, 0)], top, el)
                tube([(-.035, .05, .05, 0), (-.036, .063, .063, 0), (-.05, .065, .065, 0), (-.085, .063, .063, 0), (-.098, .061, .061, 0), (-.099, .045, .045, 0)], top, el)
            else:
                limb(.21, .053, .043, top, el)
            wr = empty(el, (0, 0, -fore))
            wr.scale = (1 if R else 1.2,) * 3
            if not R:
                tube([(.02, .024, .024, 0), (-.02, .022, .036, 0), (-.06, .02, .043, 0), (-.085, .018, .04, 0), (-.095, .01, .02, 0)], skin, wr, n=12)
            for k in range(0 if R else 4):
                tube([(.01, .010, .010, 0), (-.03, .0105, .0105, 0), (-.058 + abs(k - 1.4) * .007, .009, .009, 0), (-.066 + abs(k - 1.4) * .007, .004, .004, 0)], skin, wr, (0, -.031 + k * .0205, -.085), 8)
            t = None if R else tube([(.01, .012, .012, 0), (-.03, .012, .012, 0), (-.055, .010, .010, 0), (-.062, .004, .004, 0)], skin, wr, (0, -.034, -.03), 8)
            if t:
                t.rotation_euler = (rad(-38), 0, 0)
            hp = empty(self.pelvis, (s * .088, 0, -.02))
            if not R:
                limb(THIGH, .088, .066, leg, hp)
            kn = empty(hp, (0, 0, -THIGH))
            if not R:
                limb(SHIN - .04, .066, .054, leg, kn)
            an = empty(kn, (0, 0, -SHIN))
            if not R:
                tube([(-ANKLE + .005, .045, .125, -.055), (-ANKLE + .03, .052, .135, -.055), (-.035, .048, .112, -.04), (0, .045, .07, -.008), (.03, .036, .042, .006)], shoe, an)
            if not self.xray and not R:
                box((.1, .275, .025), mat(c.get('sole', '#D9D9DE'), .6), an, (0, -.055, -ANKLE + .0125), bevel=.012)
            self.limbs[side] = dict(s=s, shoulder=sh, elbow=el, wrist=wr, hip=hp, knee=kn, ankle=an)
            for n in ('shoulder', 'elbow', 'wrist', 'hip', 'knee', 'ankle'):
                self.j[f'{n}_{side}'] = self.limbs[side][n]
        if self.xray:
            self.bones()
        self.body = None
        if R:
            from realbody import RealBody
            self.body = RealBody(self, spec, c, empty)
            if style != 'hoodie':
                self.shirt(style, c, top, skin, 1)

    def on_head(self, a, z, out=0, base=None):
        """Point on the head: a = degrees from the face, + is the character's left."""
        rings = base or self.skull
        rx, ry, y = (curve([(q[0], q[i]) for q in rings], z) for i in (1, 2, 3))
        return Vector(((rx + out) * math.sin(rad(a)), y - (ry + out) * math.cos(rad(a)), z))

    def patch(self, a0, a1, low, high, thick, m, na=36, nz=10, base=None):
        """Shell that sits on the head between two edge curves, thinning out at its borders."""
        v = []
        for i in range(na + 1):
            a = a0 + (a1 - a0) * i / na
            for j in range(nz + 1):
                k, c = j / nz, min(abs(a), 360 - abs(a))
                lo, hi = curve(low, c), curve(high, c)
                z = lo + (hi - lo) * k
                edge = min(1, 5 * k + .25, 5 * (1 - k)) * min(1, 6 * i / na + .1, 6 * (1 - i / na) + .1)
                v.append(self.on_head(a, z, -.004 + (curve(thick, c) + .004) * math.sin(edge * math.pi / 2), base))
        w = nz + 1
        f = [(i * w + j, (i + 1) * w + j, (i + 1) * w + j + 1, i * w + j + 1) for i in range(na) for j in range(nz)]
        o = add(mesh(v, f), self.head, m=m)
        o.modifiers.new('s', 'SUBSURF').render_levels = 2
        return o

    def beard(self, m):
        full = [(-.034, .05, .05, -.042), (-.02, .078, .076, -.034), (.005, .094, .092, -.026)] + self.skull[2:]
        low = [(0, -.033), (45, -.03), (70, .0), (85, .035), (100, .075)]
        high = [(0, .034), (13, .034), (21, .046), (30, .064), (50, .076), (70, .106), (84, .15), (100, .15)]
        self.patch(-92, 92, low, high, [(0, .016), (30, .015), (60, .010), (92, .005)], m, 48, 12, full)
        ball((.056, .056, .016), m, self.head, (0, -.044, -.024))  # closes it under the chin
        ball((.012, .008, .013), m, self.head, self.on_head(0, .031, .006))
        for s in (-1, 1):
            sweep([self.on_head(s * a, z, .005) for a, z in ((-1, .0735), (9, .0745), (18, .067), (26, .051), (29, .032))],
                  [(.0075, .008), (.0095, .0095), (.0095, .009), (.008, .008), (.008, .006)], m, self.head)

    def swept(self, m):
        low = [(50, .205), (60, .165), (66, .135), (78, .135), (84, .17), (104, .17), (118, .10), (150, .035), (180, .03)]
        self.patch(52, 308, low, [(52, .255), (180, .275)], [(52, .008), (90, .015), (130, .02), (180, .022)], m, 60)  # short sides and back
        self.patch(-62, 62, [(0, .236), (35, .232), (52, .208), (62, .18)], [(0, .287), (62, .27)], [(0, .014), (62, .012)], m, 24)  # hairline
        ball((.121, .124, .096), m, self.head, (0, .02, .222))
        rnd = random.Random(5)
        for layer, rows in ((0, 9), (1, 7)):  # locks combed over from the character's right to the left
            for i in range(rows):
                y = -.112 + i * .024 + layer * .012
                fit = math.sqrt(max(.12, 1 - ((y - .014) / .165) ** 2))
                lift = (.034 + layer * .006) * max(0, 1 - i / 6.5)
                a0, a1 = -60 - i * 3 + rnd.uniform(-5, 5), (62 if layer == 0 else 44) + i * 3 + rnd.uniform(-9, 9)
                pts, rr = [], []
                for k in range(9):
                    q = k / 8
                    a = rad(a0 + (a1 - a0) * q)
                    h = lift * math.sin(math.pi * min(1, q * .8 + .14)) + .006 * math.sin(q * 8 + i * 1.7 + layer) + layer * .006
                    pts.append(((.124 * fit + .012 + h * .5) * math.sin(a), y + .03 * q - .016 * math.sin(math.pi * q) * (i < 4), .178 + (.128 * fit + .012 + h) * math.cos(a)))
                    w = .025 * math.sin(math.pi * (.16 + .8 * q)) ** .7
                    rr.append((w * rnd.uniform(.92, 1.12), w * .7))
                sweep(pts, rr, m, self.head)
        for i in range(12):  # quiff: rises from the hairline and falls to the character's left
            a = -54 + i * 9.6
            z = .238 - .032 * (abs(a) / 54) ** 2
            p0, tip = self.on_head(a, z, .004), rnd.uniform(-.006, .008)
            up = .034 + .016 * math.cos(rad(a * 1.2 + 20))
            near = 1 - max(0, a) / 75  # locks that start on the left have less far to fall
            pts = [p0 + Vector((q[0] * near, q[1], q[2])) for q in ((0, 0, 0), (.004, -.012, .018), (.014, -.014, .018 + up * .55), (.032, .002, .022 + up), (.052, .034, .018 + up + tip), (.066, .07, .004 + up + tip))]
            sweep(pts, [(.007, .005), (.0135, .010), (.0165, .013), (.0165, .013), (.013, .010), (.004, .004)], m, self.head)
        for i in range(13):  # combed-down texture at the back
            a = 104 + i * 12.7
            lo = curve(low, min(a, 360 - a)) + .012
            pts = [self.on_head(a + (k - 2) * 1.5, .262 + (lo - .262) * k / 4, .025 - .002 * k) for k in range(5)]
            sweep(pts, [(.012, .008), (.018, .009), (.018, .008), (.015, .007), (.005, .004)], m, self.head)

    def shirt(self, style, c, m, skin, deep):
        """'shirt' = buttons, collar and pocket; 'tee' = round neck."""
        def front(x, z, out=0):  # point on the chest
            if self.body:
                return self.body.front(x, z, out)
            rx, ry, y = (curve([(q[0], q[i]) for q in ((-.05, .172, .128, 0), (.03, .176, .132, 0), (.18, .168, .125, -.004), (.34, .192, .13, -.004), (.43, .182, .115, 0), (.485, .12, .088, .005), (.51, .055, .05, .005))], z) for i in (1, 2, 3))
            return Vector((x, (y - ry * math.sqrt(max(0, 1 - (x / rx) ** 2))) * deep - out, z))
        if style == 'tee' and self.body:
            v = [self.body.round_neck(t * 5, k / 8) for k in range(9) for t in range(72)]
            v += [Vector((p.x * .80, p.y * .80, p.z + .012)) for p in v[-72:]]  # last row goes into the neck
            self.body.bare_neck(skin)
            add(mesh(v, [(j * 72 + i, j * 72 + (i + 1) % 72, (j + 1) * 72 + (i + 1) % 72, (j + 1) * 72 + i) for j in range(9) for i in range(72)], True), self.spine, m=skin)
            sweep([self.body.round_neck(180 + t * 10, 0) for t in range(37)], [(.0075, .0055)] * 37, m, self.spine)
            return
        if style == 'tee':
            def edge(t, k=1, out=.003):
                return front(.088 * k * math.sin(rad(t)), .497 - .066 * k * math.cos(rad(t)), out)
            v = [edge(t, k / 5) for k in range(6) for t in range(-90, 91, 15)]
            add(mesh(v, [(j * 13 + i, (j + 1) * 13 + i, (j + 1) * 13 + i + 1, j * 13 + i + 1) for j in range(5) for i in range(12)]), self.spine, m=skin)
            sweep([edge(t, 1.04) for t in range(-90, 91, 15)], [(.0085, .006)] * 13, m, self.spine)
            torus(.082, .01, m, self.spine, (0, .012, .497)).scale = (1.06, .8, 1.2)
            return
        seam = mat(c.get('seam', '#C9CBD6'), .8)
        v = [front(x * (1 - j / 6), .5 - j * (.0145 if self.body else .0165), .003) for j in range(7) for x in (-.05, -.025, 0, .025, .05)]
        add(mesh(v, [(j * 5 + i, j * 5 + i + 1, j * 5 + i + 6, j * 5 + i + 5) for j in range(6) for i in range(4)]), self.spine, m=skin)  # open neckline
        zs = [-.04 + i * .0355 for i in range(14)]
        for a, b in zip(zs, zs[1:]):
            p, q = front(0, a), front(0, b)
            box((.032, .006, (q - p).length + .002), m, self.spine, (p + q) / 2, ((q - p).to_track_quat('Z', 'Y').to_euler()), 0)
        for z in (.03, .125, .22, .315, .395):
            ball((.0062, .003, .0062), seam, self.spine, front(0, z, .004))
        e = front(.092, .285)
        for size, at in (((.085, .006, .092), (0, 0, 0)), ((.087, .009, .018), (0, -.001, .043))):
            d = front(.115, .285) - front(.07, .285) if self.body else Vector((math.cos(rad(29)), math.sin(rad(29)), 0))
            box(size, m, self.spine, e + Vector(at), (0, 0, math.atan2(d.y, d.x)), .003)
        for s in (-1, 1):  # collar: a band behind the neck and two pointed flaps
            v = [Vector(q) for q in ((s * .004, .068, .56), (s * .05, .05, .56), (s * .07, .002, .55), (s * .052, -.052, .525), (s * .02, -.084, .488),
                                     (s * .004, .092, .515), (s * .072, .072, .508), (s * .098, .004, .497), (s * .1, -.07, .472), (s * .066, -.118, .428))]
            n = 5
            if self.body:  # real size: folds close to the neck and lies on the shirt
                top = ((0, .064, .546), (.041, .050, .544), (.057, .010, .535), (.051, -.036, .516), (.022, -.078, .489))
                low = ((0, .083, .514), (.056, .069, .510), (.083, .008, .500), (.077, -.054, .478), (.050, -.106, .438))
                n = 17
                v = []
                stand = [(x * .93, y * .93, z - q) for (x, y, z), q in zip(top, (.05, .05, .045, .02, .001))]  # inner band, closes the gap to the neck
                for row in (stand, top, low):
                    line = [Vector(curve([(j, q[c]) for j, q in enumerate(row)], i / 4) for c in range(3)) for i in range(n)]
                    for _ in range(4):  # round the corners
                        line = [line[0], *((a + b * 2 + c) / 4 for a, b, c in zip(line, line[1:], line[2:])), line[-1]]
                    v += [Vector((s * q.x, q.y, q.z)) for q in line]
            f = [(j * n + i, j * n + i + 1, (j + 1) * n + i + 1, (j + 1) * n + i) for j in range(len(v) // n - 1) for i in range(n - 1)]
            o = add(mesh(v, f, True), self.spine, m=m)
            t = o.modifiers.new('t', 'SOLIDIFY')
            t.thickness = .004 if self.body else .007
            b = o.modifiers.new('b', 'BEVEL')
            b.width, b.segments = .003, 2

    def bones(self):
        cream = mat('#F4EFE2', .5, .35)
        self.hurt = [cream.copy() for _ in range(3)]  # legs, spine, everything else: each can turn red
        red_legs, red_spine, b = self.hurt

        def bone(p, length, r, top=0, b=b):
            tube([(top + r, r * .8, r * .8, 0), (top, r * 1.7, r * 1.5, 0), (top - r * 2, r, r, 0), (top - length / 2, r * .85, r * .85, 0),
                  (top - length + r * 2, r, r, 0), (top - length, r * 1.7, r * 1.5, 0), (top - length - r, r * .8, r * .8, 0)], b, p, n=10)
        for i in range(13):
            ball((.027, .024, .014), red_spine, self.spine, (0, .035, -.03 + i * .042))
        for i in range(8):
            k = 1 - abs(i - 4) * .055
            torus(1, .062, b, self.spine, (0, -.004, .19 + i * .031), (rad(12), 0, 0)).scale = (.128 * k, .094 * k, .11)
        ball((.018, .008, .085), b, self.spine, (0, -.098, .31))
        for s in (-1, 1):
            ball((.075, .05, .065), red_spine, self.pelvis, (s * .062, .02, 0), (0, rad(s * 28), 0))
            tube([(-.075, .009, .009, 0), (0, .009, .009, 0), (.075, .011, .011, 0)], b, self.spine, (s * .085, -.045, .435), 8).rotation_euler = (0, rad(90), 0)
        ball((.098, .108, .098), b, self.head, (0, .008, .195))
        tube([(.02, .035, .035, -.05), (.03, .055, .05, -.045), (.075, .07, .07, -.035), (.13, .075, .08, -.02)], b, self.head)
        dark = mat('#0B2540', .9)
        for s in (-1, 1):
            ball((.025, .014, .023), dark, self.head, (s * .04, -.09, .165))
        ball((.011, .01, .016), dark, self.head, (0, -.1, .115))
        box((.06, .006, .004), dark, self.head, (0, -.108, .07), bevel=0)
        for L in self.limbs.values():
            bone(L['shoulder'], .25, .014)
            for q in (-.012, .012):
                bone(empty(L['elbow'], (q, 0, 0)), .21, .0085)
            for k in range(4):
                bone(empty(L['wrist'], (0, -.03 + k * .02, 0)), .13, .0045)
            bone(L['hip'], THIGH - .03, .0185, b=red_legs)
            ball((.024, .018, .026), red_legs, L['knee'], (0, -.032, .01))
            bone(empty(L['knee'], (0, -.006, -.01)), SHIN - .04, .0155, b=red_legs)
            bone(empty(L['knee'], (L['s'] * .026, .01, -.02)), SHIN - .06, .007, b=red_legs)
            for k in range(4):
                bone(empty(L['ankle'], ((k - 1.5) * .017, .01, -.05)), .15, .006, b=red_legs)
                L['ankle'].children[-1].rotation_euler = (rad(-82), 0, 0)
            ball((.024, .038, .026), red_legs, L['ankle'], (0, .03, -.052))

    def set(self, k, t):
        p = k['pose']
        do = k.get('do')
        if do in ('walk', 'run'):  # leg cycle; speed = steps per second
            run = do == 'run'
            a = t * k.get('speed', 3.2 if run else 2) * math.pi
            swing, bend = (44, 78) if run else (25, 40)
            p = dict(p, lean=14 if run else 3)
            for side, q in (('l', a), ('r', a + math.pi)):
                p['leg_' + side] = [swing * math.sin(q) + (8 if run else 0), 2, 8 + bend * max(0, math.cos(q)) ** 1.2]
                p['arm_' + side] = [-swing * .9 * math.sin(q), 8, 85 if run else 22]
        sway = math.sin(t * 2.2) * k.get('alive', 1)
        drop, fwd = [], []
        for side, L in self.limbs.items():
            f, out, e = p['arm_' + side]
            L['shoulder'].rotation_euler = (rad(-f - sway), rad(-L['s'] * out), 0)
            if self.body:  # the collarbone lifts with a raised arm
                up = 1 - (1 + math.cos(rad(f)) * math.cos(rad(out))) / 2
                L['shoulder'].location = (L['s'] * (.176 - .015 * up), .004, .364 + .072 * up)
                self.body.follow(side)
                self.body.curl(side, k.get('hands', .28))
            L['elbow'].rotation_euler = (rad(-e), 0, 0)
            f, out, kn = p['leg_' + side]
            L['hip'].rotation_euler = (rad(-f), rad(-L['s'] * out), 0)
            L['knee'].rotation_euler = (rad(kn), 0, 0)
            L['ankle'].rotation_euler = (rad(f - kn) * (1 if k.get('flat', True) else .3), 0, 0)
            drop.append((THIGH * math.cos(rad(f)) + SHIN * math.cos(rad(f - kn))) * math.cos(rad(out)))
            fwd.append(THIGH * math.sin(rad(f)) + SHIN * math.sin(rad(f - kn)))
        # 'at' is where the feet are, so the hips follow the legs
        self.pelvis.location = (0, sum(fwd) / 2, max(drop) + ANKLE + .02)
        self.spine.rotation_euler = (rad(p['lean'] + sway * .5), 0, 0)
        self.neck.rotation_euler = (rad(p['nod']), 0, rad(p['look']))
        self.root.location = k['at']
        self.root.rotation_euler = (rad(k['tilt']), 0, rad(k['turn']))
        self.root.scale = [k['scale']] * 3
        if self.xray:
            for m, amount in zip(self.hurt, k.get('hurt', (0, 0, 0))):
                n = m.node_tree.nodes['Principled BSDF'].inputs
                n['Base Color'].default_value = n['Emission Color'].default_value = lerp(rgba('#F4EFE2'), rgba('#FF1A12'), amount)
                n['Emission Strength'].default_value = .35 + amount * 1.6
        if not self.xray:
            up, slant, eye, mw, mh, curve = MOODS[k.get('mood', 'neutral')]
            blink = .12 if (t % 2.7) > 2.6 else 1
            if self.real:
                self.real.express(max(-1, min(1, curve)) * .5 - (mh > .015) * .3, min(1, mh / .045) if mh > .015 else 0, up * .3, slant * .00022, blink < 1)
                return
            for s, e, b in self.face:
                e.scale = (1, 1, eye * blink)
                b.location.z = .186 + up
                b.rotation_euler = (0, rad(s * slant * -1), rad(s * 16))
            v = []
            for j in range(13):  # closed lips: a smooth curved tube, rebuilt every frame
                q = (j - 6) / 6
                thick = max(.0035, mh) * (1 - q ** 4 * .75)
                mid = Vector((q * mw * .8, -.1165 + q * q * mw * .3, .05 + curve * (q * q - .45) * .017))
                v += [mid + Vector((0, .007 * math.cos(math.pi * k / 4), thick * math.sin(math.pi * k / 4))) for k in range(8)]
            self.mouth.data.vertices.foreach_set('co', [x for p in v for x in p])
            self.mouth.data.update()
            self.mouth.scale = (.0001 if mh > .015 else 1,) * 3
            self.mouth_open.scale = (mw * .8, .012, mh) if mh > .015 else (.0001,) * 3
            self.hole.scale = (mw * .62, .012, mh * .8) if mh > .015 else (.0001,) * 3


# ---------------------------------------------------------------- props
def look_at_camera(o):
    c = o.constraints.new('COPY_ROTATION')
    c.target = S.camera


class Prop:
    """types: box, crate, wall, ball, car, tree, building, ring, arrow, text, burst, elevator, shaft, sparks"""

    def __init__(self, spec):
        self.spec, self.kind = spec, spec['type']
        self.root = r = empty()
        col = spec.get('color')
        size = spec.get('size')
        paint = lambda d, *a: xray_mat(col or '#27B4FF') if spec.get('xray') else mat(col or d, *a)
        k = self.kind
        if k in ('box', 'wall'):
            x, y, z = size or ((2.4, .4, 1.6) if k == 'wall' else (1, 1, 1))
            box((x, y, z), paint('#C9785A' if k == 'wall' else '#4C8BF5'), r, (0, 0, z / 2))
            if k == 'wall' and not spec.get('xray'):
                line = mat('#E9C7B2', .9)
                rows = max(1, round(z / .2))
                for i in range(1, rows):
                    box((x + .006, y + .006, .014), line, r, (0, 0, i * z / rows), bevel=0)
                for i in range(rows):
                    for q in range(int(x / .4) + 1):
                        px = -x / 2 + q * .4 + (i % 2) * .2
                        if abs(px) < x / 2:
                            box((.014, y + .006, z / rows), line, r, (px, 0, (i + .5) * z / rows), bevel=0)
        elif k == 'crate':
            s = size or .8
            box((s,) * 3, paint('#B9794A', .8), r, (0, 0, s / 2))
            for a in (-1, 1):
                for b in (-1, 1):
                    box((s * 1.04, .09 * s, .12 * s), mat('#8F5A33', .8), r, (0, a * s * .49, s / 2 + b * s * .44))
                    box((.12 * s, .09 * s, s), mat('#8F5A33', .8), r, (b * s * .44, a * s * .49, s / 2))
        elif k == 'ball':
            ball(size or .25, paint('#E2483D', .35), r)
        elif k == 'car':
            p, glass, tyre, rim = paint('#D8232A', .25), mat('#1B2A38', .1), mat('#17181B', .8), mat('#C9CDD3', .3)
            v = [(-2.1, .35), (-2.15, .75), (-1.95, .95), (-1.25, 1.02), (-.65, 1.48), (.75, 1.5), (1.45, 1.05), (2.05, .92), (2.15, .6), (2.1, .35)]
            n = len(v)
            me = mesh([(x, s * (.88 if z < 1.1 else .7), z) for s in (-1, 1) for x, z in v],
                      [tuple(range(n)), tuple(reversed(range(n, 2 * n)))] + [(i, i + n, (i + 1) % n + n, (i + 1) % n) for i in range(n)], False)
            b = add(me, r, m=p).modifiers.new('b', 'BEVEL')
            b.width, b.segments = .07, 4
            for s in (-1, 1):
                for x0, x1, x2, x3 in ((-1.08, -.6, -.02, -.02), (.08, .08, .68, 1.22)):
                    q = [(x0, 1.06), (x1, 1.42), (x2, 1.42), (x3, 1.06)]
                    f = [(0, 1, 2, 3), (3, 2, 1, 0)]
                    add(mesh([(x, s * (.90 - (z - 1.06) * .42), z) for x, z in q], f, False), r, m=glass)
                for x in (-1.3, 1.32):
                    torus(.26, .1, tyre, r, (x, s * .84, .36), (rad(90), 0, 0))
                    ball((.2, .05, .2), rim, r, (x, s * .87, .36))
                ball((.05, .16, .08), mat('#FFF4C8', .2, 1.5), r, (-2.12, s * .6, .72))
                ball((.05, .16, .07), mat('#C01616', .2, .6), r, (2.12, s * .6, .76))
        elif k == 'tree':
            tube([(0, .12, .12, 0), (.6, .09, .09, 0), (1.3, .07, .07, 0)], mat('#8A5A3A', .9), r)
            for x, y, z, s in ((0, 0, 1.9, .75), (.4, .1, 1.55, .5), (-.4, -.1, 1.6, .52), (.05, -.3, 1.5, .45)):
                ball(s, paint('#4FA35B', .9), r, (x, y, z))
        elif k == 'building':
            x, y, z = size or (4, 4, 8)
            box((x, y, z), paint('#C8B7A6', .9), r, (0, 0, z / 2), bevel=.05)
            for i in range(int(x / 1.1)):
                for j in range(int(z / 1.5)):
                    box((.6, .08, .85), mat('#3C5670', .2), r, (-x / 2 + .75 + i * 1.1, -y / 2, 1.2 + j * 1.5))
        elif k == 'ring':
            m = mat(col or '#FF2A2A', .5, 3)
            s = size or .12
            self.parts = [torus(s, s * .1, m, r), torus(s * .55, s * .07, m, r)]
            look_at_camera(r)
        elif k == 'arrow':
            m = mat(col or '#FF2A2A', .4, .6)  # points down at its own position
            box((.14, .14, .62), m, r, (0, 0, .69))
            tube([(.42, .02, .02, 0), (.41, .2, .2, 0), (.38, .22, .22, 0), (.03, .03, .03, 0), (0, .01, .01, 0)], m, r)
        elif k == 'text':
            c = bpy.data.curves.new('t', 'FONT')
            c.body, c.size, c.extrude, c.align_x = spec['text'], size or .4, .02, 'CENTER'
            bold = '/System/Library/Fonts/Supplemental/Arial Bold.ttf'
            if os.path.exists(bold):
                c.font = bpy.data.fonts.load(bold)
            self.words = c
            add(c, r, turn=(rad(90), 0, 0), m=mat(col or '#FFFFFF', .4, .5))
        elif k == 'burst':  # explosion or splash: 'progress' goes 0 -> 1
            rnd = random.Random(spec.get('seed', 1))
            cols = [col] if col else ['#FFD34D', '#FF8A1E', '#F2541B', '#5B5350']
            self.parts = []
            for _ in range(90):
                d = Vector((rnd.gauss(0, 1), rnd.gauss(0, 1), abs(rnd.gauss(0, 1)) + .15)).normalized() * rnd.uniform(.35, 1)
                c = rnd.choice(cols)
                self.parts.append((ball(1, smoke_mat(c) if spec.get('soft') else mat(c, .8, 0 if c == '#5B5350' else spec.get('glow', 1.4)), r), d, rnd.uniform(.1, .24) * (2.2 if spec.get('soft') else 1)))
            for o, _, _ in self.parts if spec.get('soft') else ():
                o.visible_shadow = False
        elif k == 'elevator':
            self.elevator(spec, r)
        elif k == 'shaft':  # 'at' is the bottom; slide it up past a still elevator to make the elevator fall
            wall, beam, rail = mat(col or '#7F93A8', .9), mat('#566879', .8), mat('#C5CED6', .3)
            n, step = spec.get('floors', 15), 3.3
            h = n * step
            box((4.4, .1, h + 3), wall, r, (0, 1.4, h / 2 + 1.5), bevel=0)
            for s in (-1, 1):
                box((.1, 2.6, h + 3), wall, r, (s * 2.1, .2, h / 2 + 1.5), bevel=0)
                box((.07, .12, h + 3), rail, r, (s * 1.22, .1, h / 2 + 1.5), bevel=0)
                box((.22, .04, h + 3), rail, r, (s * 1.22, .2, h / 2 + 1.5), bevel=0)
            for i in range(n):
                z = i * step
                box((4.3, .22, .3), beam, r, (0, 1.28, z), bevel=0)
                box((3.6, .05, .1), mat('#FFE2A6', .4, 1.6), r, (0, 1.32, z + 1.65), bevel=0)
                for s in (-1, 1):
                    box((.3, .5, .1), beam, r, (s * 1.45, .3, z), bevel=0)
                    Prop(dict(type='text', text=str(i + 1), size=.42, color='#FFFFFF')).root.parent = r
                    r.children[-1].location = (s * 1.68, 1.2, z + .55)
        elif k == 'sparks':  # 'progress' 0 = off, 1 = full
            rnd = random.Random(spec.get('seed', 1))
            self.parts = [(ball(1, mat(rnd.choice([col or '#FFC83D', '#FFF1B8']), .5, 4), r), Vector((rnd.gauss(0, .8), rnd.gauss(-.7, .5), rnd.uniform(.6, 2.6))), rnd.random(), rnd.uniform(1.6, 3)) for _ in range(130)]
        else:
            sys.exit(f'Unknown object type: {k}')

    def elevator(self, spec, r):
        """Cabin with a window in the back. Open at the front, or with doors ('doors': 0 shut .. 1 open in keys)."""
        x, y, z = spec.get('size') or (2, 1.6, 2.4)
        see = spec.get('xray')
        skin = lambda c, *a: xray_mat() if see else mat(c, *a)
        side, trim, floor = skin(spec.get('color', '#E9B872'), .55), skin(spec.get('trim', '#DDE3E8'), .25), skin('#4A5663', .7)
        rnd, dent = random.Random(4), spec.get('dent', 0)

        def panel(size, m, at, bevel=.015):
            if not dent or min(size[0], size[2]) < .3 and size[1] < .3:
                return box(size, m, r, at, bevel=bevel)
            thin = min(range(3), key=lambda i: size[i])  # crumpled sheet: a grid pushed in and out
            a, b = [i for i in range(3) if i != thin]
            n, bumps, v = 26, [(rnd.random(), rnd.random(), rnd.uniform(.12, .4), rnd.uniform(-1, .3)) for _ in range(6)], []
            for i in range(n + 1):
                for j in range(n + 1):
                    p = [0, 0, 0]
                    p[a], p[b] = (i / n - .5) * size[a], (j / n - .5) * size[b]
                    p[thin] = sum(h * dent * max(0, 1 - math.hypot(i / n - u, j / n - w) / q) ** 1.5 for u, w, q, h in bumps)
                    v.append(p)
            o = add(mesh(v, [(i * (n + 1) + j, (i + 1) * (n + 1) + j, (i + 1) * (n + 1) + j + 1, i * (n + 1) + j + 1) for i in range(n) for j in range(n)]), r, at, m=m)
            o.modifiers.new('t', 'SOLIDIFY').thickness = max(.02, size[thin])
            return o
        thin = .06
        panel((x, y, .1), floor, (0, 0, -.05))
        no_shadow = [panel((x, y, .1), trim, (0, 0, z + .05))]
        for s in (-1, 1):
            no_shadow.append(panel((thin, y, z), side, (s * x / 2, 0, z / 2)))
            box((.04, y * .8, .05), trim, r, (s * (x / 2 - .08), 0, .95))
            box((thin + .03, .07, z), trim, r, (s * x / 2, -y / 2, z / 2))
        w = x * .3  # back wall with a window
        panel((x, thin, .95), side, (0, y / 2, .475))
        panel((x, thin, z - 1.95), side, (0, y / 2, (z + 1.95) / 2))
        for s in (-1, 1):
            panel(((x - 2 * w) / 2, thin, 1), side, (s * (w + (x - 2 * w) / 4), y / 2, 1.45))
            box((.04, .1, 1.04), trim, r, (s * w, y / 2, 1.45))
        for h in (.95, 1.95):
            box((2 * w, .1, .04), trim, r, (0, y / 2, h))
        box((x * .9, .04, .05), trim, r, (0, y / 2 - .08, .85))
        if not see and not dent:  # floor tiles
            for i in range(5):
                for j in range(4):
                    if (i + j) % 2:
                        box((x / 5, y / 4, .008), mat('#6B7885', .35), r, (-x / 2 + (i + .5) * x / 5, -y / 2 + (j + .5) * y / 4, .003), bevel=0)
        if not see:
            box((x * .6, y * .5, .03), mat('#FFF6DC', .3, 2.2), r, (0, 0, z - .015))
            box((.02, .2, .5), trim, r, (x / 2 - .04, -.4, 1.3))
            for i in range(8):
                ball((.012, .024, .024), mat('#FFB02E' if i == 5 else '#FFFFFF', .4, .8), r, (x / 2 - .055, -.45 + (i % 2) * .1, 1.13 + (i // 2) * .11))
            lamp = bpy.data.lights.new('cabin', 'AREA')
            lamp.energy, lamp.size, lamp.color = spec.get('light', 7), x * .7, (1, .93, .82)
            add(lamp, r, (0, -.1, z - .06))
        # roof beam and cables
        box((x * 1.1, .2, .14), trim, r, (0, 0, z + .2))
        steel = skin('#5C6670', .35)
        broken = spec.get('cable', 'snapped') == 'snapped'
        for i in range(4):
            q = (i - 1.5) * .09
            if broken:
                a = rnd.uniform(-1, 1)
                pts = [(q, 0, z + .2), (q, 0, z + .5), (q + a * .06, .02, z + .75), (q + a * .22, .05, z + .9 + i * .05), (q + a * .4, .05, z + .82 + i * .05)]
            else:
                pts = [(q, 0, z + .2), (q, 0, z + 60)]
            sweep(pts, [(.018, .018)] * len(pts), steel, r, 8)
        # brake shoes that close on the guide rails
        self.shoes = []
        for s in (-1, 1):
            for h in (.12, z - .12):
                box((.2, .34, .2), mat('#3A434C', .5) if not see else steel, r, (s * (x / 2 + .14), .32, h))
                for f in (-1, 1):
                    self.shoes.append((box((.12, .09, .3), mat('#E2382E', .5) if not see else steel, r, (0, 0, h)), s * 1.22, f))
        self.doors = []
        if spec.get('front') == 'doors':
            for s in (-1, 1):
                panel((x * .2, thin, z), trim, (s * x * .4, -y / 2, z / 2))
                self.doors.append((panel((x * .3, .04, z - .3), skin(spec.get('door', '#B9C3CC'), .3), (0, -y / 2 + .06, (z - .3) / 2)), s, x * .15))
            panel((x, thin, .3), trim, (0, -y / 2 - .01, z - .15))
        for o in no_shadow:
            o.visible_shadow = False

    def set(self, k, t):
        r = self.root
        r.location = k['at']
        if self.kind != 'ring':
            r.rotation_euler = (rad(k['tilt']), 0, rad(k['turn']))
        s = k['scale']
        if self.kind == 'ring':
            s *= 1 + .16 * math.sin(t * 12)
        r.scale = [max(s, .0001)] * 3
        if self.kind == 'text' and '{}' in self.spec['text']:  # a counter: 'value' goes up or down between keys
            self.words.body = self.spec['text'].replace('{}', str(round(k.get('value', 0))))
        if self.kind == 'elevator':
            for o, s, w in self.doors:
                o.location.x = s * (w + k.get('doors', 0) * w * 1.85)
            for o, side, f in self.shoes:
                o.location.x, o.location.y = side, .1 + f * (.105 + .09 * (1 - k.get('brakes', 0)))
        if self.kind == 'sparks':
            for o, v, start, rate in self.parts:
                a = (t * rate + start) % 1
                o.location = v * a * .8 + Vector((0, 0, -1.6 * a * a))
                o.scale = [max(.0001, .008 * (1 - a) * k.get('progress', 0))] * 2 + [max(.0001, .034 * (1 - a) * k.get('progress', 0))]
        if self.kind == 'burst':
            q = k.get('progress', 0)
            for o, d, size in self.parts:
                o.location = d * (self.spec.get('size') or 1.6) * (1 - (1 - q) ** 3)
                o.scale = [max(.0001, size * min(1, q * 8) * (1 - q ** 2.2) * (self.spec.get('size') or 1.6))] * 3


# ---------------------------------------------------------------- sets
def world(top, bottom, ambient=.6):
    w = bpy.data.worlds.new('w')
    S.world = w
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    N, L = nt.nodes.new, nt.links.new
    out, mix, sky, amb, ramp = N('ShaderNodeOutputWorld'), N('ShaderNodeMixShader'), N('ShaderNodeBackground'), N('ShaderNodeBackground'), N('ShaderNodeValToRGB')
    co, sep, lp = N('ShaderNodeTexCoord'), N('ShaderNodeSeparateXYZ'), N('ShaderNodeLightPath')
    ramp.color_ramp.elements[0].color, ramp.color_ramp.elements[1].color = rgba(bottom), rgba(top)
    amb.inputs[0].default_value, amb.inputs[1].default_value = rgba('#DDEBFF'), ambient
    L(co.outputs['Window'], sep.inputs[0])
    L(sep.outputs['Y'], ramp.inputs[0])
    L(ramp.outputs[0], sky.inputs[0])
    L(lp.outputs['Is Camera Ray'], mix.inputs[0])
    L(amb.outputs[0], mix.inputs[1])
    L(sky.outputs[0], mix.inputs[2])
    L(mix.outputs[0], out.inputs[0])


def ground(color):
    add(mesh([(-300, -300, 0), (300, -300, 0), (300, 300, 0), (-300, 300, 0)], [(0, 1, 2, 3)], False), m=mat(color, .95))


def make_set(name):
    if name == 'studio':  # plain blue, for x-rays and mechanisms
        world('#5DB9F0', '#A9DDF8')
    elif name == 'street':
        world('#3E9BE8', '#CFEBFB')
        ground('#C9C4BA')
        box((300, 7, .02), mat('#4B4F57', .95), at=(0, 1.5, .0), bevel=0)
        for i in range(-14, 15):
            box((1.6, .14, .02), mat('#F5F5F0', .9), at=(i * 3.4, 1.5, .012), bevel=0)
        rnd = random.Random(3)
        for i in range(-6, 7):
            Prop(dict(type='building', size=(5.2, 5, rnd.uniform(7, 15)), color=rnd.choice(['#E0A98A', '#A9BFD6', '#E8D3A2', '#C7B1CE', '#D9D2C5']))).root.location = (i * 5.6, 12, 0)
    elif name == 'field':
        world('#3E9BE8', '#D8F0FC')
        ground('#79B94D')
        rnd = random.Random(8)
        for i in range(16):
            o = Prop(dict(type='tree')).root
            o.location = (rnd.uniform(-16, 16), rnd.uniform(7, 20), 0)
            o.scale = [rnd.uniform(.9, 1.7)] * 3
    elif name == 'space':
        world('#04060F', '#070C1E', .35)
        rnd = random.Random(2)
        for i in range(260):
            d = Vector((rnd.gauss(0, 1), rnd.gauss(0, 1), rnd.gauss(0, 1))).normalized() * 90
            ball(rnd.uniform(.05, .16), mat('#FFFFFF', .5, 3), at=d)
        ball(40, mat('#2C6FB8', .7), at=(0, 25, -52))
    elif name == 'shaft':  # inside a building; add the 'shaft' prop for the walls
        world('#33475C', '#6F8AA3', .42)
    else:
        sys.exit(f'Unknown set: {name} (studio, street, field, space, shaft)')


# ---------------------------------------------------------------- keyframe player
EASE = {'linear': lambda x: x, 'smooth': lambda x: x * x * (3 - 2 * x), 'fall': lambda x: x * x, 'stop': lambda x: 1 - (1 - x) ** 3, 'hold': lambda x: 0}


def lerp(a, b, x):
    if isinstance(a, dict):
        return {k: lerp(a[k], b[k], x) for k in a}
    if isinstance(a, (list, tuple)):
        return [lerp(p, q, x) for p, q in zip(a, b)]
    return a + (b - a) * x


def pose(p):
    if isinstance(p, str):
        return POSES[p]
    return {**POSES[p.get('base', 'stand')], **{k: v for k, v in p.items() if k != 'base'}}


def prepare(keys, base):
    """Each key carries forward whatever the previous key said."""
    out, cur = [], dict(base)
    for k in keys:
        cur = {**cur, **k}
        out.append(dict(cur, pose=pose(cur['pose'])) if 'pose' in cur else dict(cur))
    return out


def at_time(keys, t, smooth):
    a = b = keys[0]
    for k in keys:
        if k['t'] <= t:
            a = b = k
        else:
            b = k
            break
    if a is b or b['t'] <= t:
        return a
    x = EASE[b.get('ease', 'smooth')]((t - a['t']) / (b['t'] - a['t']))
    return {**a, **{n: lerp(a[n], b[n], x) for n in smooth if n in a and n in b}}


cam = bpy.data.cameras.new('c')
cam.sensor_fit = 'VERTICAL'
S.camera = add(cam)
make_set(shot.get('set', 'studio'))
sun = bpy.data.lights.new('s', 'SUN')
sun.energy, sun.angle = 2.5, rad(3)
add(sun, turn=(rad(48), rad(10), rad(-32)))
back = bpy.data.lights.new('b', 'SUN')
back.energy, back.use_shadow = .8, False
add(back, turn=(rad(-55), 0, rad(25)))

things, names = [], {}
for spec in shot.get('objects', []):
    person = spec['type'] == 'character'
    if person:
        spec = {**find_character(spec.get('who')), **spec}
    o = Character(spec) if person else Prop(spec)
    base = dict(t=0, at=[0, 0, 0], turn=0, tilt=0, scale=1, **(dict(pose='stand') if person else dict(progress=0)))
    base.update({k: spec[k] for k in ('at', 'turn', 'tilt', 'scale', 'pose', 'mood', 'do', 'speed', 'hurt', 'value', 'progress', 'doors', 'brakes') if k in spec})
    base.setdefault('hands', spec.get('hands', .28)) if person else None
    things.append((o, prepare(spec.get('keys', [{'t': 0}]), base), spec))
    names[spec.get('name', spec.get('who', ''))] = o
cam_keys = prepare(shot.get('camera', [{}]), dict(t=0, at=[0, -5, 1.4], look=[0, 0, 1], lens=35, shake=0))


# Shadows of single hairs take two thirds of the render time and only show in close-ups (the head itself still casts one)
nearest = min((Vector(k['at']) - Vector(k['look'])).length * 35 / k['lens'] for k in cam_keys)
hair_shadows = shot.get('hair_shadows', nearest < 2.2)
for o in bpy.data.objects:
    if o.type == 'CURVES':
        o.visible_shadow = hair_shadows


def show(t):
    for o, keys, spec in things:
        k = at_time(keys, t, ('at', 'turn', 'tilt', 'scale', 'pose', 'progress', 'hands', 'hurt', 'doors', 'brakes', 'value'))
        if 'on' in spec:  # e.g. "hero.knee_l": stick to a joint; 'at' becomes an offset
            who, joint = spec['on'].split('.')
            bpy.context.view_layer.update()
            k = dict(k, at=names[who].j[joint].matrix_world.translation + Vector(k['at']))
        o.set(k, t)
        gone = not spec.get('from', 0) <= t < spec.get('until', 1e9)
        o.root.hide_render = gone
        for c in o.root.children_recursive if 'from' in spec or 'until' in spec else ():
            c.hide_render = gone
    k = at_time(cam_keys, t, ('at', 'look', 'lens', 'shake'))
    j = Vector((math.sin(t * 71), math.sin(t * 53 + 1), math.sin(t * 87 + 2))) * k['shake'] * .05
    S.camera.location = Vector(k['at']) + j
    S.camera.rotation_euler = (Vector(k['look']) + j * .5 - S.camera.location).to_track_quat('-Z', 'Y').to_euler()
    cam.lens = k['lens']


r = S.render
r.engine = 'BLENDER_EEVEE'
r.resolution_x, r.resolution_y, r.resolution_percentage = 1080, 1920, int(PERCENT)
r.image_settings.file_format = 'PNG'
r.image_settings.compression = 5
S.view_settings.view_transform = 'Standard'
S.eevee.taa_render_samples = int(SAMPLES)
S.eevee.use_raytracing = story.get('quality') == 'high'  # soft bounce light and reflections
os.makedirs(OUT, exist_ok=True)
if FRAMES == 'all':
    frames = [(i, i / FPS) for i in range(round(shot['seconds'] * FPS))]
else:
    frames = [(round(float(t) * FPS), float(t)) for t in FRAMES.split(',')]
for i, t in frames:
    show(t)
    r.filepath = os.path.join(os.path.abspath(OUT), f'{i:04d}.png')
    bpy.ops.render.render(write_still=True)
