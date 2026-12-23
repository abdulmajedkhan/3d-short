"""Blender side of the 3D short kit: a sample character, props, sets and a keyframe player.
Not run by hand; animate.py calls it:
Blender -b --factory-startup -P kit.py -- story.json shot_number outdir percent samples frames(all | t1,t2)"""
import bpy, json, math, os, random, sys
from mathutils import Vector

STORY, SHOT, OUT, PERCENT, SAMPLES, FRAMES = sys.argv[sys.argv.index('--') + 1:][:6]
story = json.load(open(STORY))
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
MOODS = {'neutral': (0, 0, 1, .034, .004, .2), 'happy': (.008, -4, .95, .046, .006, 1), 'scared': (.018, -16, 1.25, .034, .036, 0),
         'pain': (-.012, 20, .35, .044, .010, -1), 'angry': (-.012, 22, .8, .038, .005, -1), 'curious': (.014, 0, 1.1, .03, .008, 0)}
THIGH, SHIN, ANKLE = .43, .42, .09


class Character:
    def __init__(self, spec):
        c = dict(top='#F4B41A', trousers='#3D6493', shoes='#F2F2F2', skin='#D9A27C', hair='#2B1B14')
        c.update(spec.get('colors', {}))
        self.xray = spec.get('xray', False)
        x = xray_mat(spec.get('xray_color', '#27B4FF'))
        top, leg, shoe, skin, hair = (x,) * 5 if self.xray else (mat(c['top'], .8), mat(c['trousers'], .85), mat(c['shoes'], .5), mat(c['skin'], .5), mat(c['hair'], .7))
        self.root = empty()
        self.pelvis = empty(self.root)
        self.spine = empty(self.pelvis, (0, 0, .04))
        self.j = {'hips': self.pelvis, 'spine': empty(self.spine, (0, 0, .25)), 'chest': empty(self.spine, (0, -.02, .38))}
        # body
        tube([(-.13, .06, .06, 0), (-.10, .135, .105, 0), (0, .165, .118, 0), (.07, .158, .112, 0), (.10, .10, .08, 0)], leg, self.pelvis)
        tube([(-.05, .12, .09, 0), (-.045, .172, .128, 0), (.03, .176, .132, 0), (.18, .168, .125, -.004), (.34, .192, .13, -.004), (.43, .182, .115, 0),
              (.485, .12, .088, .005), (.51, .055, .05, .005)], top, self.spine)
        self.neck = empty(self.spine, (0, .005, .49))
        tube([(-.05, .058, .058, 0), (.10, .052, .052, 0), (.13, .03, .03, 0)], skin, self.neck)
        if not self.xray:  # hood, pocket, drawstrings
            h = torus(.095, .036, top, self.spine, (0, .035, .487), (rad(-24), 0, 0))
            h.scale = (1.08, 1.05, 1.1)
            box((.2, .03, .1), top, self.spine, (0, -.122, .07), bevel=.014)
            for s in (-1, 1):
                tube([(0, .005, .005, 0), (-.05, .005, .005, 0), (-.1, .006, .006, 0)], mat('#FFFFFF'), self.spine, (s * .04, -.128, .42), 8)
        # head
        self.head = empty(self.neck, (0, 0, .08))
        self.head.scale = (1.14,) * 3
        self.j['head'] = empty(self.head, (0, 0, .15))
        tube([(-.005, .03, .03, -.035), (.005, .062, .06, -.03), (.05, .098, .098, -.018), (.11, .118, .118, -.004), (.17, .124, .13, 0), (.23, .116, .124, .004),
              (.28, .082, .09, .006), (.30, .03, .034, .006)], skin, self.head, n=20)
        self.face = []
        if not self.xray:
            white, dark, iris = mat('#FFFFFF', .25), mat('#0C0C10', .2), mat('#4A2C17', .25)
            ball((.017, .024, .02), skin, self.head, (0, -.124, .105))
            for s in (-1, 1):
                ball((.016, .028, .036), skin, self.head, (s * .122, .004, .125))
                e = empty(self.head, (s * .046, -.104, .145))
                ball((.027, .019, .022), white, e)
                ball((.0135, .008, .0145), iris, e, (0, -.0145, 0))
                ball((.007, .005, .0075), dark, e, (0, -.0205, 0))
                ball((.0028, .002, .0028), mat('#FFFFFF', .2, 2), e, (.004, -.0255, .005))
                b = box((.05, .014, .011), hair, self.head, (s * .047, -.121, .186), bevel=.005)
                self.face.append((s, e, b))
            self.mouth = [ball(1, mat('#5A1F1C', .6), self.head) for _ in range(9)]  # a row of dots that can curve
            rnd = random.Random(4)
            for i in range(150):  # curls over the crown and back
                a, z = i * 2.39996, 1 - (i + .5) / 150 * 1.25
                r = math.sqrt(max(0, 1 - z * z))
                p = Vector((r * math.cos(a) * .124, r * math.sin(a) * .13 + .012, z * .125 + .185))
                if p.y < -.03 and p.z < .232 or p.z < .10:
                    continue
                ball(rnd.uniform(.022, .031), hair, self.head, p)
        # limbs
        self.limbs = {}
        for side, s in (('l', 1), ('r', -1)):
            sh = empty(self.spine, (s * .178, 0, .405))
            sh.rotation_mode = 'YXZ'  # sideways first, then forward: raised arms stay beside the head
            limb(.27, .066, .053, top, sh)
            el = empty(sh, (0, 0, -.27))
            limb(.21, .053, .043, top, el)
            wr = empty(el, (0, 0, -.235))
            wr.scale = (1.2,) * 3
            tube([(.02, .024, .024, 0), (-.02, .022, .036, 0), (-.06, .02, .043, 0), (-.085, .018, .04, 0), (-.095, .01, .02, 0)], skin, wr, n=12)
            for k in range(4):
                tube([(.01, .010, .010, 0), (-.03, .0105, .0105, 0), (-.058 + abs(k - 1.4) * .007, .009, .009, 0), (-.066 + abs(k - 1.4) * .007, .004, .004, 0)], skin, wr, (0, -.031 + k * .0205, -.085), 8)
            t = tube([(.01, .012, .012, 0), (-.03, .012, .012, 0), (-.055, .010, .010, 0), (-.062, .004, .004, 0)], skin, wr, (0, -.034, -.03), 8)
            t.rotation_euler = (rad(-38), 0, 0)
            hp = empty(self.pelvis, (s * .088, 0, -.02))
            limb(THIGH, .088, .066, leg, hp)
            kn = empty(hp, (0, 0, -THIGH))
            limb(SHIN - .04, .066, .054, leg, kn)
            an = empty(kn, (0, 0, -SHIN))
            tube([(-ANKLE + .005, .045, .125, -.055), (-ANKLE + .03, .052, .135, -.055), (-.035, .048, .112, -.04), (0, .045, .07, -.008), (.03, .036, .042, .006)], shoe, an)
            if not self.xray:
                box((.1, .275, .025), mat('#D9D9DE', .6), an, (0, -.055, -ANKLE + .0125), bevel=.012)
            self.limbs[side] = dict(s=s, shoulder=sh, elbow=el, wrist=wr, hip=hp, knee=kn, ankle=an)
            for n in ('shoulder', 'elbow', 'wrist', 'hip', 'knee', 'ankle'):
                self.j[f'{n}_{side}'] = self.limbs[side][n]
        if self.xray:
            self.bones()

    def bones(self):
        b = mat('#F4EFE2', .5, .35)

        def bone(p, length, r, top=0):
            tube([(top + r, r * .8, r * .8, 0), (top, r * 1.7, r * 1.5, 0), (top - r * 2, r, r, 0), (top - length / 2, r * .85, r * .85, 0),
                  (top - length + r * 2, r, r, 0), (top - length, r * 1.7, r * 1.5, 0), (top - length - r, r * .8, r * .8, 0)], b, p, n=10)
        for i in range(13):
            ball((.027, .024, .014), b, self.spine, (0, .035, -.03 + i * .042))
        for i in range(8):
            k = 1 - abs(i - 4) * .055
            torus(1, .062, b, self.spine, (0, -.004, .19 + i * .031), (rad(12), 0, 0)).scale = (.128 * k, .094 * k, .11)
        ball((.018, .008, .085), b, self.spine, (0, -.098, .31))
        for s in (-1, 1):
            ball((.075, .05, .065), b, self.pelvis, (s * .062, .02, 0), (0, rad(s * 28), 0))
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
            bone(L['hip'], THIGH - .03, .0185)
            ball((.024, .018, .026), b, L['knee'], (0, -.032, .01))
            bone(empty(L['knee'], (0, -.006, -.01)), SHIN - .04, .0155)
            bone(empty(L['knee'], (L['s'] * .026, .01, -.02)), SHIN - .06, .007)
            for k in range(4):
                bone(empty(L['ankle'], ((k - 1.5) * .017, .01, -.05)), .15, .006)
                L['ankle'].children[-1].rotation_euler = (rad(-82), 0, 0)
            ball((.024, .038, .026), b, L['ankle'], (0, .03, -.052))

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
        if not self.xray:
            up, slant, eye, mw, mh, curve = MOODS[k.get('mood', 'neutral')]
            blink = .12 if (t % 2.7) > 2.6 else 1
            for s, e, b in self.face:
                e.scale = (1, 1, eye * blink)
                b.location.z = .186 + up
                b.rotation_euler = (0, rad(s * slant * -1), rad(s * 16))
            for i, o in enumerate(self.mouth):
                q = (i - 4) / 4
                o.location = (q * mw * .8, -.116 + q * q * mw * .3, .05 + curve * (q * q - .5) * .016)
                o.scale = (mw * .22, .008, max(.0035, mh * math.sqrt(1 - q * q * .85)))
                if mh > .015:  # wide open: one smooth oval instead of a row
                    o.scale = (mw * .8, .012, mh) if i == 4 else (.0001,) * 3


# ---------------------------------------------------------------- props
def look_at_camera(o):
    c = o.constraints.new('COPY_ROTATION')
    c.target = S.camera


class Prop:
    """types: box, crate, wall, ball, car, tree, building, ring, arrow, text, burst"""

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
            add(c, r, turn=(rad(90), 0, 0), m=mat(col or '#FFFFFF', .4, .5))
        elif k == 'burst':  # explosion or splash: 'progress' goes 0 -> 1
            rnd = random.Random(spec.get('seed', 1))
            cols = [col] if col else ['#FFD34D', '#FF8A1E', '#F2541B', '#5B5350']
            self.parts = []
            for _ in range(90):
                d = Vector((rnd.gauss(0, 1), rnd.gauss(0, 1), abs(rnd.gauss(0, 1)) + .15)).normalized() * rnd.uniform(.35, 1)
                c = rnd.choice(cols)
                self.parts.append((ball(1, mat(c, .8, 0 if c == '#5B5350' else 1.4), r), d, rnd.uniform(.1, .24)))
        else:
            sys.exit(f'Unknown object type: {k}')

    def set(self, k, t):
        r = self.root
        r.location = k['at']
        if self.kind != 'ring':
            r.rotation_euler = (rad(k['tilt']), 0, rad(k['turn']))
        s = k['scale']
        if self.kind == 'ring':
            s *= 1 + .16 * math.sin(t * 12)
        r.scale = [max(s, .0001)] * 3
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
    else:
        sys.exit(f'Unknown set: {name} (studio, street, field, space)')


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
        spec = {**story.get('characters', {}).get(spec.get('who'), {}), **spec}
    o = Character(spec) if person else Prop(spec)
    base = dict(t=0, at=[0, 0, 0], turn=0, tilt=0, scale=1, **(dict(pose='stand') if person else dict(progress=0)))
    base.update({k: spec[k] for k in ('at', 'turn', 'tilt', 'scale', 'pose', 'mood', 'do', 'speed') if k in spec})
    things.append((o, prepare(spec.get('keys', [{'t': 0}]), base), spec))
    names[spec.get('name', spec.get('who', ''))] = o
cam_keys = prepare(shot.get('camera', [{}]), dict(t=0, at=[0, -5, 1.4], look=[0, 0, 1], lens=35, shake=0))


def show(t):
    for o, keys, spec in things:
        k = at_time(keys, t, ('at', 'turn', 'tilt', 'scale', 'pose', 'progress'))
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
os.makedirs(OUT, exist_ok=True)
if FRAMES == 'all':
    frames = [(i, i / FPS) for i in range(round(shot['seconds'] * FPS))]
else:
    frames = [(round(float(t) * FPS), float(t)) for t in FRAMES.split(',')]
for i, t in frames:
    show(t)
    r.filepath = os.path.join(os.path.abspath(OUT), f'{i:04d}.png')
    bpy.ops.render.render(write_still=True)
