"""A realistic head built from measurements: sculpted skin plus thousands of hair strands.
Metres. Origin between the pupils, +x = the character's left, -y = forward, +z = up."""
import bpy, math
import numpy as np
from mathutils import Vector

DEFAULT = dict(  # a made-up average adult; a photo scan or the character file overrides any of these
    # ring height, half width, centre y, front depth, back depth
    rings=[(-.114, .007, -.060, .010, .010), (-.111, .022, -.054, .026, .028), (-.103, .036, -.044, .044, .042), (-.088, .050, -.028, .062, .05), (-.062, .0635, -.008, .080, .06),
           (-.03, .0700, 0, .0855, .075), (0, .0735, .002, .0885, .088), (.03, .0750, .004, .0935, .096), (.055, .0730, .006, .092, .099), (.078, .0655, .008, .082, .094),
           (.096, .0505, .010, .063, .075), (.107, .030, .010, .038, .046), (.111, .005, .010, .007, .008)],
    pupils=.063, eye_width=.030, eye_open=.0088, nose_width=.036, nose_tip=-.030, nose_base=-.042, nose_out=.019, mouth=-.066, mouth_width=.050, mouth_curve=.0025, smile=1.0, scan=None,
    skin='#D2A07F', lips='#B8706A', hair='#2B1A12', iris='#5A4028', hairline=.071, top_length=.060, volume=.024, beard=1, brow_z=.0095, brow_thick=.0095, strands=1.0, seed=3)


def lin(h):
    h = h.lstrip('#')
    c = np.array([int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)])
    return np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)


def step(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def link(data, parent, m):
    o = bpy.data.objects.new('head', data)
    bpy.context.scene.collection.objects.link(o)
    o.parent = parent
    data.materials.append(m)
    return o


def principled(name, color, rough, **k):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*lin(color), 1)
    b.inputs['Roughness'].default_value = rough
    for n, v in k.items():
        b.inputs[n.replace('_', ' ')].default_value = v
    return m, b


class RealHead:
    photo_look = False   # True: the eyes are part of a photo laid on the skin
    deep_mouth = False   # True: there are teeth and a hollow behind the lips

    def __init__(self, parent, spec=None):
        spec = dict(spec or {})
        self.fit = None
        if spec.get('scan'):  # measured from a photo; hand-written values still win
            from facefit import FaceFit
            self.fit = FaceFit(spec['scan'])
            spec = {**self.fit.params, **spec}
            if 'skin' not in spec:
                c = np.clip(self.fit.cheek * [1, 1.06, .90] * .54 / max(self.fit.cheek[0], .3), 0, 1)
                spec['skin'] = '#' + ''.join('%02X' % round(255 * (12.92 * v if v <= .0031308 else 1.055 * v ** (1 / 2.4) - .055)) for v in c)
        self.f = f = {**DEFAULT, **spec}
        self.parent, self.rng = parent, np.random.default_rng(f['seed'])
        self.parts, self.now = [], None
        r = np.array(f['rings'])
        zz = np.linspace(r[0, 0], r[-1, 0], 500)
        k = np.exp(-np.linspace(-2, 2, 31) ** 2)
        self.zz = zz
        self.prof = []
        for i in (1, 2, 3, 4):
            v = np.interp(zz, r[:, 0], r[:, i])
            s = np.convolve(np.pad(v, 15, 'edge'), k / k.sum(), 'valid')
            w = step(0, .06, np.minimum(np.arange(500), 499 - np.arange(500)) / 499)
            self.prof.append(v * (1 - w) + s * w)
        self.skin()
        self.eyes()
        self.ears()
        self.hair_mat, self.beard_mat = self.strand_mat(.42, f.get('hair_gloss', .16)), self.strand_mat(.6, .09)
        self.brows()
        self.beard()
        self.scalp()

    def strand_mat(self, rough, shine):
        m, b = principled('strands', self.f['hair'], rough, Specular_IOR_Level=shine)
        nt = m.node_tree  # every hair a little lighter or darker than its neighbour
        info, ramp = nt.nodes.new('ShaderNodeHairInfo'), nt.nodes.new('ShaderNodeValToRGB')
        c = lin(self.f['hair'])
        ramp.color_ramp.elements[0].color, ramp.color_ramp.elements[1].color = (*c * .55, 1), (*np.minimum(c * 1.6, 1), 1)
        nt.links.new(info.outputs['Random'], ramp.inputs[0])
        at, mul = nt.nodes.new('ShaderNodeAttribute'), nt.nodes.new('ShaderNodeVectorMath')
        at.attribute_name, mul.operation = 'shade', 'SCALE'
        nt.links.new(ramp.outputs[0], mul.inputs[0])
        nt.links.new(at.outputs['Fac'], mul.inputs['Scale'])
        nt.links.new(mul.outputs[0], b.inputs['Base Color'])
        return m

    # ------------------------------------------------ the sculpted surface
    def surf(self, a, z):
        """a = angle from the face in radians, z = height -> points (n, 3)"""
        f = self.f
        a, z = np.broadcast_arrays(np.asarray(a, float), np.asarray(z, float))
        rx, cy, fr, bk = (np.interp(z, self.zz, p) for p in self.prof)
        s, c = np.sin(a), np.cos(a)
        e = 2 / 2.25
        x = rx * np.sign(s) * np.abs(s) ** e
        y = np.where(c > 0, cy - fr * np.abs(c) ** e, cy + bk * np.abs(c) ** (2 / 2.1))
        X = np.abs(x)
        G = lambda x0, z0, sx, sz, p=2: np.exp(-np.abs((X - x0) / sx) ** p - np.abs((z - z0) / sz) ** p)
        ex = f['pupils'] / 2
        d = np.zeros_like(x)
        d += .0045 * G(.028, .0135, .024, .0080) + .003 * G(0, .016, .013, .012)       # brow bone
        d -= .0095 * G(ex - .001, .001, .0165, .0105) + .0035 * G(.014, .001, .007, .010)  # sockets
        bend = z + 11 * (X - ex) ** 2  # the fold runs parallel to the lid
        d += .0025 * np.exp(-((X - ex) / .016) ** 2 - ((bend - .0065) / .0036) ** 2)     # upper lid fold
        d -= .0017 * np.exp(-((X - ex) / .013) ** 4 - ((bend - .0080) / .0012) ** 2)
        d += .0020 * G(ex, -.0082, .013, .0042)                                         # lower lid
        # nose
        tip, base, out = f['nose_tip'], f['nose_base'], f['nose_out']
        under = base + np.interp(X, [0, .004, .0095, .0145, .020, .03], [-.0034, -.0022, .0014, .0010, -.0004, .001])  # tip hangs, nostrils arch
        cut = step(under - .0012, under + f.get('nose_round', .0058) - .0016 * np.clip(X / .012, 0, 1), z)
        ridge = out * (.16 * step(.020, .004, z) + .50 * np.clip((.004 - z) / (.004 - tip), 0, 1.05) ** 1.15)
        w = np.interp(z, [tip, tip * .5, 0, .015], [.0122, .0092, .0078, .010])
        d += cut * (ridge * np.exp(-np.abs(X / w) ** 2) + out * .52 * G(0, tip + .0005, .0108, .0095, 2.2))
        d += .0025 * G(.013, tip * .62, .009, .012)  # sides of the nose run softly into the cheek
        wing = f['nose_width'] / 2
        d += .0098 * step(under - .001, under + .006, z) * G(wing - .0066, base + .0080, .0064, .0076, 2.2)
        d -= .0013 * G(wing + .0028, base + .008, .0040, .008) + .0013 * G(.0122, base + .0125, .0026, .0052)  # crease around the wing
        d -= .004 * G(.0082, base + .0022, .0040, .0022)                                # nostrils
        # cheeks and smile folds
        d += .0045 * G(.045, -.026, .018, .017) + .0032 * f['smile'] * G(.038, -.040, .013, .013) + .0025 * G(.050, -.055, .018, .02)
        fold = .024 + (base + .006 - z) * .62
        d -= .0010 * f['smile'] * np.exp(-((X - fold) / .0042) ** 2) * step(-.066, -.058, z) * step(base + .008, base - .004, z)
        # mouth
        mz, mw = f['mouth'], f['mouth_width'] / 2
        q = np.clip(X / mw, 0, 1.6)
        lz = z - mz - f['smile'] * f['mouth_curve'] * (q ** 2 - .35)
        self.lz, self.q = lz, q
        fade = step(1.12, .7, q)
        bow = .0036 + .0011 * np.exp(-((X - .006) / .005) ** 2) - .0006 * np.exp(-(X / .003) ** 2)
        d += .0040 * G(0, mz, .026, .012)
        d += .0018 * fade * np.exp(-((lz - bow * .55) / (bow * .62)) ** 2) + .0028 * fade * np.exp(-((lz + .0036) / .0031) ** 2)
        d -= .0022 * step(1.15, .9, q) * np.exp(-(lz / .0009) ** 2)
        d -= .0018 * np.exp(-((X - mw * 1.06) / .0035) ** 2 - (lz / .004) ** 2)
        d -= .0030 * G(0, mz - .0145, .017, .0045)
        d += .0050 * G(0, mz - .034, .019, .013)
        d += .0009 * G(.0035, (mz + base) / 2, .0016, .006) - .0009 * G(0, (mz + base) / 2, .0018, .006)
        # eye openings
        self.eye = self.almond(X, z)
        if not self.photo_look:
            d -= .010 * step(.9, 1.02, self.eye)  # opening for the eyeball
        else:
            d += .0085 * G(ex, -.0005, .0125, .0070)  # with a photo the eye is part of the skin
        front = step(-.05, .35, c)
        return np.stack([x, y - d * front, z], -1)

    def almond(self, X, z, grow=0):
        """1 on the lid line, larger inside the eye."""
        f = self.f
        u = (X - f['pupils'] / 2) / (f['eye_width'] / 2 + grow)
        tilt = .0008 * u
        up = f['eye_open'] * .54 * np.clip(1 - np.abs(u + .06) ** 2.3, 0, 1) ** .8 + grow
        dn = f['eye_open'] * .46 * np.clip(1 - np.abs(u - .1) ** 2.2, 0, 1) ** .9 + grow
        h = z - tilt
        inside = np.where(h > 0, 1 - h / np.maximum(up, 1e-5), 1 + h / np.maximum(dn, 1e-5))
        return np.where(np.abs(u) < 1, 1 + np.clip(inside, -1, 1) * 1.0, 0)

    def skin(self):
        f = self.f
        na, z0, z1 = 800 if self.fit else 560, self.zz[0], self.zz[-1]
        t = np.linspace(0, 1, 460)
        z = np.sort(np.concatenate([z0 + (z1 - z0) * t[::2], np.linspace(-.080, .030, 330 if self.fit else 290)]))
        u = np.linspace(-1, 1, na, endpoint=False)
        a = np.pi * (u * .42 + .58 * np.sign(u) * np.abs(u) ** 2.4)
        A, Z = np.meshgrid(a, z)
        P = self.surf(A, Z)
        nz = len(z)
        i, j = np.meshgrid(np.arange(na), np.arange(nz - 1))
        n = (i + 1) % na
        F = np.stack([j * na + i, j * na + n, (j + 1) * na + n, (j + 1) * na + i], -1).reshape(-1, 4)
        me = bpy.data.meshes.new('skin')
        me.from_pydata(P.reshape(-1, 3), [], F)
        me.polygons.foreach_set('use_smooth', np.ones(len(F), bool))
        col = self.paint(P, A, Z)
        if self.fit:
            self.photo_skin(col, P, np.abs(P[..., 0]), P[..., 0], Z, A, self.lz, self.q)
        at = me.color_attributes.new('col', 'FLOAT_COLOR', 'POINT')
        at.data.foreach_set('color', np.concatenate([np.clip(col, 0, 1), np.ones((*Z.shape, 1))], -1).astype(np.float32).ravel())
        self.skin_mat = self.skin_material()
        self.obj = link(me, self.parent, self.skin_mat)
        flat = P.reshape(-1, 3)
        self.parts.append((me.vertices, 'co', me, flat, flat, False))
        self.shut = self.eyes_shut(A, Z)

    def eyes_shut(self, A, Z):
        """The same skin with the eyes closed."""
        f = self.f
        keep, f['eye_open'] = f['eye_open'], .0006
        p = self.surf(A, Z).reshape(-1, 3)
        f['eye_open'] = keep
        return p

    def paint(self, P, A, Z, hair=None):
        """Skin colours by hand: cheeks, lids, lips, beard shadow. Call right after surf(A, Z)."""
        f = self.f
        x, X, y = P[..., 0], np.abs(P[..., 0]), P[..., 1]
        base, lip = lin(f['skin']), lin(f['lips'])
        col = np.broadcast_to(base, P.shape).copy()

        def tint(mask, c, k):
            m = np.clip(mask, 0, 1)[..., None] * k
            col[:] = col * (1 - m) + np.asarray(c) * m
        B = lambda x0, zc, sx, sz: np.exp(-((X - x0) / sx) ** 2 - ((Z - zc) / sz) ** 2) * (y < 0)
        tint(B(.046, -.03, .018, .016) + B(0, f['nose_tip'], .014, .009), base * [1.12, .74, .66], f.get('blush', .45))
        tint(B(0, .045, .04, .02), base * [1.12, 1.08, 1.05], .5)
        tint(B(f['pupils'] / 2, -.008, .015, .006) + B(.017, .003, .006, .007), base * [.62, .5, .5], .55)
        tint(B(f['pupils'] / 2, .006, .016, .004), base * [.62, .48, .45], .42)
        lz, q = self.lz, self.q
        inlip = step(1.06, .93, q) * step(-.0076, -.0062, lz) * step(.0052, .0040, lz) * (y < 0)
        tint(inlip, lip, .78)
        tint(B(.0225, f['nose_base'] + .010, .0025, .008) + B(0, f['nose_base'] - .001, .018, .002), base * [.55, .4, .38], .5)
        tint(np.exp(-(lz / .0007) ** 2) * step(1.12, .95, q) * (y < 0), base * [.16, .08, .08], .9)
        tint(B(.0092, f['nose_base'] + .0030, .0044, .0021), base * [.10, .03, .03], 1.0)
        tint(B(.0085, f['nose_base'] + .0015, .011, .0035), base * [.62, .34, .30], .6)  # warm shade under the nose
        tint(step(.8, 1.0, self.eye) * step(1.25, 1.0, self.eye), base * [.3, .16, .14], .8)
        dark = lin(f['hair']) * f.get('scalp_tone', 1.6)
        aa = np.abs(A)
        tint(self.beard_density(P.reshape(-1, 3), aa.reshape(-1)).reshape(X.shape), base * [.22, .18, .18], .72)
        tint(self.scalp_mask(aa, Z) if hair is None else hair, dark, .93)
        for q in range(14 if f.get('grain', 1) else 0):  # uneven skin tone
            w = self.rng.normal(0, 260, 3)
            col *= (1 + .012 * np.sin(P @ w + q))[..., None] * [1, 1 - .003 * (q % 3), 1]
        for mx, mz_, mr in f.get('moles', []):
            tint(np.exp(-((x - mx) ** 2 + (Z - mz_) ** 2) / mr ** 2) * (y < 0), base * [.35, .22, .18], .75)
        col *= (1 + self.rng.normal(0, .035, X.shape) * f.get('grain', 1))[..., None]
        return col

    def skin_material(self):
        f = self.f
        m, b = principled('skin', f['skin'], .47, Subsurface_Weight=.12, Subsurface_Scale=.006, Specular_IOR_Level=f.get('shine', .4))
        nt = m.node_tree
        N = nt.nodes.new
        c = N('ShaderNodeVertexColor')
        c.layer_name = 'col'
        nt.links.new(c.outputs[0], b.inputs['Base Color'])
        co, no, bu = N('ShaderNodeTexCoord'), N('ShaderNodeTexNoise'), N('ShaderNodeBump')
        no.inputs['Scale'].default_value, no.inputs['Detail'].default_value = 900, 3
        bu.inputs['Strength'].default_value, bu.inputs['Distance'].default_value = .12, .0006
        nt.links.new(co.outputs['Object'], no.inputs['Vector'])
        nt.links.new(no.outputs[0], bu.inputs['Height'])
        nt.links.new(bu.outputs[0], b.inputs['Normal'])
        return m

    def photo_skin(self, col, P, X, x, Z, A, lz, q):
        """Lay the photo over the front of the face and fade into the painted skin at the sides."""
        f, fit = self.f, self.fit
        rx = np.interp(Z, self.zz, self.prof[0])
        w = step(.93, .80, X / np.maximum(rx, .01)) * step(.105, .085, Z) * step(-.112, -.100, Z) * (P[..., 1] < 0)
        on = w > 0
        c = np.zeros_like(P)
        c[on] = fit.at(np.stack([x[on], Z[on]], -1))
        lum = np.log(np.maximum(c @ [.3, .6, .1], 1e-3))
        # even out side light: remove the part of the slow brightness that differs left to right
        skin = on * (lum > np.log(fit.cheek @ [.3, .6, .1]) - 1.0)

        def blur(v, n):
            for axis, r in ((1, n), (0, n // 2)):
                k = np.cumsum(np.concatenate([np.zeros_like(np.take(v, [0], axis)), np.pad(v, [(r, r) if a == axis else (0, 0) for a in (0, 1)], 'edge')], axis), axis)
                v = np.take(k, range(2 * r + 1, k.shape[axis]), axis) - np.take(k, range(0, k.shape[axis] - 2 * r - 1), axis)
            return v
        slow = blur(lum * skin, 45) / np.maximum(blur(skin.astype(float), 45), 1)
        have = blur(skin.astype(float), 45) > 40
        flip = lambda v: np.roll(v[:, ::-1], 1, 1)
        both = have & flip(have)
        gain = np.exp(blur(np.where(both, (flip(slow) - slow) * .5, 0), 60) / np.maximum(blur(both.astype(float), 60), 1))
        for _ in range(2):
            gain = blur(gain, 40) / (81 * 41)
        c *= gain[..., None]
        c *= (lin(f['skin']) / fit.cheek)[None, None] ** .85 * ((lin(f['skin']) @ [.3, .6, .1]) / (fit.cheek @ [.3, .6, .1])) ** .15
        # inside the eye opening the photo shows the eyeball: use lid colour there
        eye = step(1.02, 1.12, self.eye)[..., None]
        c = c * (1 - eye) + lin(f['skin']) * [.35, .2, .17] * eye
        w = w[..., None]
        col[:] = col * (1 - w) + c * w

    # ------------------------------------------------ eyes and ears
    def sphere(self, r, m, at, scale=(1, 1, 1), n=48):
        u, v = np.meshgrid(np.linspace(0, 2 * np.pi, n, endpoint=False), np.linspace(0, np.pi, n // 2 + 1))
        p = np.stack([np.sin(v) * np.cos(u), -np.cos(v), np.sin(v) * np.sin(u)], -1).reshape(-1, 3) * r * np.array(scale)
        f = [(j * n + (i + 1) % n, j * n + i, (j + 1) * n + i, (j + 1) * n + (i + 1) % n) for j in range(n // 2) for i in range(n)]
        me = bpy.data.meshes.new('ball')
        me.from_pydata(p, [], f)
        me.polygons.foreach_set('use_smooth', [True] * len(f))
        o = link(me, self.parent, m)
        o.location = at
        return o

    def eyes(self):
        f = self.f
        m, b = principled('eye', '#EFE9E3', .08, Specular_IOR_Level=.5)
        nt = m.node_tree
        N, L = nt.nodes.new, nt.links.new
        co, sep, dist, ramp = N('ShaderNodeTexCoord'), N('ShaderNodeVectorMath'), N('ShaderNodeVectorMath'), N('ShaderNodeValToRGB')
        sep.operation, dist.operation = 'MULTIPLY', 'LENGTH'
        sep.inputs[1].default_value = (100, 0, 100)
        L(co.outputs['Object'], sep.inputs[0])
        L(sep.outputs[0], dist.inputs[0])
        L(dist.outputs['Value'], ramp.inputs[0])
        el = ramp.color_ramp.elements
        iris = lin(f['iris'])
        el[0].position, el[0].color = .19, (.003, .002, .002, 1)
        el[1].position, el[1].color = .25, (*iris * 1.5, 1)
        for p, c in ((.50, iris * .9), (.60, iris * .2), (.65, lin('#E9E2DC')), (1.05, lin('#B79A90'))):
            e = el.new(p)
            e.color = (*c, 1)
        L(ramp.outputs[0], b.inputs['Base Color'])
        # the bright spot that makes an eye look alive
        off, far, spot = N('ShaderNodeVectorMath'), N('ShaderNodeVectorMath'), N('ShaderNodeMapRange')
        off.operation, far.operation = 'SUBTRACT', 'LENGTH'
        off.inputs[1].default_value = (-.20, 0, .20)
        L(sep.outputs[0], off.inputs[0])
        L(off.outputs[0], far.inputs[0])
        L(far.outputs['Value'], spot.inputs['Value'])
        for i, v in zip((1, 2, 3, 4), (.085, .055, 0, 1)):
            spot.inputs[i].default_value = v
        b.inputs['Emission Color'].default_value = (1, 1, 1, 1)
        L(spot.outputs[0], b.inputs['Emission Strength'])
        self.balls = []
        for s in (-1, 1):
            x = s * f['pupils'] / 2
            lid = self.surf(np.arcsin(np.clip(abs(x) / .0748, 0, 1) ** (2.25 / 2)), np.array(.0062))[1]
            self.balls.append(self.sphere(.0122, m, (x, lid + .0122 + .0005, .0012)))
        duct, _ = principled('duct', '#C78377', .25)
        for s in (-1, 1):  # tear duct: closes the inner corner of the eye
            X = np.array([f['pupils'] / 2 - f['eye_width'] * .478])
            c = self.at_x(X, np.array([-.0006]))[0]
            self.sphere(.0017, duct, (s * c[0], c[1] + .0012, c[2]), (1.25, .7, .8), 20)
        lash, _ = principled('lash', '#0B0706', .6)
        roots, tips = [], []
        for s in (-1, 1):
            u = np.linspace(-.97, .98, 130)
            zu = f['eye_open'] * .54 * np.clip(1 - np.abs(u + .06) ** 2.3, 0, 1) ** .8 + .0008 * u
            X = f['pupils'] / 2 + u * f['eye_width'] / 2
            p = self.at_x(X, zu + .0006) * [s, 1, 1] + [0, -.0003, 0]
            d = np.stack([s * u * .45, -np.ones_like(u), .45 + 0 * u], -1)
            roots.append(p)
            tips.append(p + d / np.linalg.norm(d, axis=1)[:, None] * (.0036 + .0016 * u)[:, None])
        a, b = np.concatenate(roots), np.concatenate(tips)
        t = np.linspace(0, 1, 5)[None, :, None]
        P = a[:, None] + (b - a)[:, None] * t
        P[..., 2] += (t[..., 0] ** 2 - t[..., 0]) * .002
        self.strands(P, .00015, lash)

    def at_x(self, X, z):
        """Point on the front of the face at a given x."""
        rx = np.interp(z, self.zz, self.prof[0])
        return self.surf(np.arcsin(np.clip(np.abs(X) / rx, 0, 1) ** (2.25 / 2)) * np.sign(X), z)

    def ears(self):
        n, k = 72, 30
        t, r = np.meshgrid(np.linspace(0, 2 * np.pi, n, endpoint=False), np.linspace(0, 1, k))
        wide = .0155 + .0035 * np.sin(t) - .002 * np.cos(2 * t)
        Y, Zz = r * wide * np.cos(t) + .004 * r * np.sin(t), r * .0285 * np.sin(t)
        rim = .0055 * np.exp(-((r - .88) / .09) ** 2) * (1 - .8 * np.exp(-((t - 3.4) / .7) ** 2)) + .003 * np.exp(-((r - .52) / .10) ** 2)
        bowl = -.007 * np.exp(-((Y + .003) / .0065) ** 2 - ((Zz + .003) / .010) ** 2)
        H = rim + bowl - .006 * step(.93, 1, r)
        F = [(j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i) for j in range(k - 1) for i in range(n)]
        for s in (-1, 1):
            flare = .34
            yy, hh = Y * math.cos(flare) - H * math.sin(flare) * 0, H + (Y + .0165) * math.sin(flare)
            P = np.stack([s * (.0715 + hh), .010 + yy + Zz * .18, -.021 + Zz], -1).reshape(-1, 3)
            me = bpy.data.meshes.new('ear')
            me.from_pydata(P, [], F if s > 0 else [q[::-1] for q in F])
            me.polygons.foreach_set('use_smooth', [True] * len(F))
            c = lin(self.f['skin']) * [1.02, .84, .80] * (1 + np.clip(bowl / .009, -.6, 0))[..., None]
            at = me.color_attributes.new('col', 'FLOAT_COLOR', 'POINT')
            at.data.foreach_set('color', np.concatenate([np.clip(c, 0, 1), np.ones((k, n, 1))], -1).astype(np.float32).ravel())
            o = link(me, self.parent, self.skin_mat)
            o.modifiers.new('t', 'SOLIDIFY').thickness = .003

    # ------------------------------------------------ expression
    def express(self, smile=0, jaw=0, brow=0, slant=0, blink=0):
        """Moves skin and hair together. smile -1..1 on top of the built-in one, jaw 0..1, brow in metres, slant + = worried."""
        want = tuple(round(v, 4) for v in (smile, jaw, brow, slant, blink))
        if want == self.now:
            return
        self.now = want
        mw, mz = self.f['mouth_width'] / 2, self.f['mouth']
        for data, name, owner, p0, root, lash in self.parts:
            p = p0
            if blink and owner is self.obj.data and self.photo_look:
                X_, z_ = np.abs(root[:, 0]), root[:, 2]
                e = self.f['eye_open']
                fold = np.exp(-((X_ - self.f['pupils'] / 2) / (self.f['eye_width'] * .56)) ** 4) * (root[:, 1] < 0)
                down = np.interp(z_, [-e * 1.1, e * .75, e * .75 + .009], [0, e * 1.82, 0]) * fold * blink
                p = p + np.stack([0 * down, -.0012 * np.clip(down / e, 0, 1), -down], -1)
            elif blink and owner is self.obj.data:
                p = p + (self.shut - p) * blink
                for b in self.balls:
                    c, R = b.location, .0129
                    h = R * R - (p[:, 0] - c.x) ** 2 - (p[:, 2] - c.z) ** 2
                    lid = c.y - np.sqrt(np.maximum(h, 0))
                    p[:, 1] = np.where((h > R * R * .15) & (p[:, 1] < 0), np.minimum(p[:, 1], lid), p[:, 1])
            x, y, z = root.T
            X, front = np.abs(x), step(.04, -.02, y)
            d = np.zeros_like(p0)
            corner = np.exp(-((X - mw) / .014) ** 2 - ((z - mz) / .013) ** 2) * front
            d[:, 2] += corner * smile * .0055
            d[:, 0] += np.sign(x) * corner * smile * .003
            if self.fit:  # brows of all shapes move as one piece
                top = np.exp(-((z - .0135) / .015) ** 4) * front * step(.001, .013 if self.photo_look else .007, z)
            else:
                top = np.exp(-((z - self.f['brow_z'] - .004) / .012) ** 2) * front * step(.007, .010, z)
            d[:, 2] += top * (brow + slant * np.interp(X, [.008, .03, .055], [1, 0, -.8]))
            if lash:
                d[:, 2] -= blink * (z + .0030) * .96  # down to the closed lid
                d[:, 1] -= blink * .0008
            p = p + d
            if jaw:
                soft = np.interp(X, [0, mw * .8, mw * 1.25, .07], [.0007, .0007, .012, .03])
                if self.deep_mouth:  # opening narrows towards the corners
                    soft = np.interp(X / mw, [0, .35, .65, .95, 1.3, 2.4], [.0008, .0011, .0028, .010, .016, .03])
                w = step(soft, -soft, z - self.mouth_line(X)) * step(.05, .0, y) * jaw
                ang = w * .20
                py, pz = p[:, 1] - .012, p[:, 2] + .025
                p = np.stack([p[:, 0], .012 + py * np.cos(ang) - pz * np.sin(ang), -.025 + py * np.sin(ang) + pz * np.cos(ang)], -1)
            data.foreach_set(name, p.astype(np.float32).ravel())
            owner.update_tag()
            if name == 'co':
                owner.update()

    # ------------------------------------------------ hair
    def strands(self, P, radius, m, taper=.25, shade=None):
        """shade (n, k): brightness along each hair; dark roots and lighter tips by default"""
        n, k = P.shape[:2]
        if not n:
            return
        cu = bpy.data.hair_curves.new('strands')
        cu.add_curves([k] * n)
        cu.attributes['position'].data.foreach_set('vector', P.astype(np.float32).ravel())
        r = cu.attributes.get('radius') or cu.attributes.new('radius', 'FLOAT', 'POINT')
        t = np.linspace(0, 1, k)
        r.data.foreach_set('value', np.tile(radius * (1 - (1 - taper) * t ** 2), n).astype(np.float32))
        if shade is None:
            shade = np.tile(.55 + .75 * t, (n, 1))
        cu.attributes.new('shade', 'FLOAT', 'POINT').data.foreach_set('value', shade.astype(np.float32).ravel())
        self.parts.append((cu.attributes['position'].data, 'vector', cu, P.reshape(-1, 3), np.repeat(P[:, 0], k, 0), m.name.startswith('lash')))
        return link(cu, self.parent, m)

    def roots(self, n, a0, a1, z0, z1, keep):
        a, z = self.rng.uniform(a0, a1, n), self.rng.uniform(z0, z1, n)
        p = self.surf(a, z)
        ok = self.rng.uniform(0, 1, n) < keep(p, a)
        a, z, p = a[ok], z[ok], p[ok]
        e = 1e-3
        nrm = np.cross(self.surf(a + .01, z) - p, self.surf(a, z + e) - p)
        nrm /= np.linalg.norm(nrm, axis=1)[:, None] + 1e-12
        return a, p, nrm

    def grow(self, p, nrm, flow, length, k=7, lift=.35, lay=.0, noise=.25, clump=0, size=.006):
        """Strands leave the skin along 'lift', then follow 'flow'."""
        r = self.rng
        n = len(p)
        flow = flow / (np.linalg.norm(flow, axis=1)[:, None] + 1e-9)
        flow = flow - nrm * np.sum(flow * nrm, 1)[:, None] * .8
        flow = flow + r.normal(0, noise, (n, 3)) * .5
        out = np.empty((n, k, 3))
        q = p - nrm * .0006
        out[:, 0] = q
        for i in range(1, k):
            t = i / (k - 1)
            d = nrm * (lift * (1 - t) - lay * t) + flow
            d /= np.linalg.norm(d, axis=1)[:, None]
            q = q + d * (length / (k - 1))[:, None]
            out[:, i] = q
        if clump:
            c = r.choice(n, max(1, n // clump), replace=False)
            near = np.empty(n, int)
            for i in range(0, n, 2000):
                near[i:i + 2000] = c[np.argmin(((p[i:i + 2000, None] - p[c][None]) ** 2).sum(-1), 1)]
            t = np.linspace(0, 1, k)[None, :, None]
            out = out * (1 - .62 * t ** 1.3) + (out[near] + (p - p[near])[:, None] * .35) * .62 * t ** 1.3
        return out

    def brows(self):
        f, r = self.f, self.rng
        if self.fit:
            n = int(30000 * f['strands'])
            X, z, s = r.uniform(.004, .066, n), r.uniform(-.002, .032, n), r.choice([-1, 1], n)
            keep = r.uniform(0, 1, n) < (self.fit.dark(np.stack([X * s, z], -1)) * self.fit.brow_mask(X, z)) ** f.get('brow_soft', 1.8)
            X, z, s = X[keep][:5200], z[keep][:5200], s[keep][:5200]
            b = self.fit.brow
            u = np.clip((X - .010) / .045, 0, 1)
            mid = np.interp(X, np.abs(b[[2, 1, 0], 0]), (b[[2, 1, 0], 1] + b[[3, 4, 5], 1]) / 2)
            v = np.clip((z - mid) / .006, -1, 1)
            p = self.at_x(X, z) * np.stack([s, 0 * s + 1, 0 * s + 1], -1)
            flow = np.stack([s * 1.0, .35 * u + .05, np.interp(u, [0, .15, .5, 1], [1.6, .7, .1, -.35]) - v * .6], -1)
            nrm = np.stack([s * u * .5, 0 * u - 1, 0 * u], -1)
            self.strands(self.grow(p, nrm, flow, r.uniform(.005, .0085, len(X)), 5, .25, .15, .22), .00013, self.beard_mat)
            return
        n = int(2300 * f['strands'])
        P = []
        for s in (-1, 1):
            u, v = r.beta(1.05, 1.15, n), r.triangular(-.8, 0, .8, n)
            X = .0125 + u * .045
            mid = f['brow_z'] + .0012 + .0038 * np.sin(np.pi * np.clip(u * .80, 0, 1)) - .0050 * u ** 3.5
            th = f['brow_thick'] * np.interp(u, [0, .15, .55, .85, 1], [.75, 1.0, .98, .62, .22])
            p = self.at_x(X, mid + v * th * .62) * [s, 1, 1]
            up = np.interp(u, [0, .2, .6, 1], [.75, .35, .05, -.35]) - v * .55
            flow = np.stack([s * np.ones(n), .35 * u + .05, up], -1)
            nrm = np.tile([0, -1.0, 0], (n, 1)) + np.stack([s * u * .5, 0 * u, 0 * u], -1)
            P.append(self.grow(p, nrm, flow, r.uniform(.006, .0095, n), 5, .30, .15, .22))
        self.strands(np.concatenate(P), .00020, self.hair_mat)

    def beard_density(self, p, a):
        X, z, f = np.abs(p[:, 0]), p[:, 2], self.f
        mz = f['mouth']
        if not f['beard'] and not self.fit:
            return np.zeros(len(p))
        top = np.interp(X, [0, .020, .030, .036, .048, .060, .068, .080], [mz - .0165, mz - .019, mz - .010, mz + .002, mz + .004, mz + .018, mz + .036, mz + .075])
        soft = np.interp(X, [.02, .036, .055, .07], [.004, .006, .016, .012])
        full = np.clip((top - z) / soft + .15, 0, 1) * step(1.75, 1.6, a)
        full *= np.where((a > 1.45) & (z > .01), 0, 1)
        dip = mz + .0118 - .0125 * np.clip(X / .034, 0, 1.2) ** 2.0
        must = 1.6 * np.exp(-(np.abs(z - dip) / .0072) ** 4) * step(.0375, .034, X) * step(0, .003, X + .0028)
        side = 1.4 * np.exp(-(np.abs(X - .0325) / .0052) ** 4) * step(mz + .004, mz - .002, z) * step(mz - .03, mz - .02, z)
        soul = 1.5 * np.exp(-(X / (.0065 + np.clip(mz - .0085 - z, 0, .02) * .8)) ** 4) * step(mz - .0080, mz - .010, z)
        lz = z - self.mouth_line(X)
        lips = (np.abs(self.q_at(X)) < 1.0) & (lz < .0004) & (lz > -.0078)
        d = np.maximum.reduce([full, must, side, soul * .85]) * (p[:, 1] < .03)
        if self.fit:  # the photo decides where the beard is, up to where the cheek turns away
            rx = np.interp(z, self.zz, self.prof[0])
            seen = step(.92, .78, X / np.maximum(rx, .01)) * step(-.108, -.098, z) * (p[:, 1] < 0)
            on = seen > 0
            ph = np.zeros(len(p))
            ph[on] = self.fit.dark(np.stack([p[on, 0], z[on]], -1))
            nb = f['nose_base']
            low = np.interp(X, [0, .012, .022, .034, .05, .075], [nb - .004, nb - .003, nb - .006, mz + .012, mz + .030, mz + .06])
            ph *= step(low + .002, low - .002, z)
            bare = np.exp(-((X - .0195) / .0085) ** 4 - ((z - mz + .0125) / .0085) ** 4)  # skin beside the soul patch
            ph = ph ** (1 + f.get('bare', 5) * bare)
            d = d * (1 - seen) + ph * 1.5 * seen
            if not f['beard']:  # clean chin: only a moustache can remain
                d = ph * 1.5 * seen * (z > mz - .002) * (X < .036)
        return np.where(lips | (z < -.1135), 0, np.clip(d, 0, 1.6))

    def mouth_line(self, X):
        q = np.clip(np.abs(X) / (self.f['mouth_width'] / 2), 0, 1.6)
        return self.f['mouth'] + self.f['smile'] * self.f['mouth_curve'] * (q ** 2 - .35)

    def q_at(self, X):
        return X / (self.f['mouth_width'] / 2)

    def beard(self):
        f, r = self.f, self.rng
        a, p, nrm = self.roots(int(90000 * f['strands']), -1.75, 1.75, -.119, .01, lambda p, a: self.beard_density(p, np.abs(a)))
        mz = f['mouth']  # a second, denser pass for the moustache and soul patch
        more = self.roots(int(42000 * f['strands']), -.62, .62, mz - .028, mz + .021, lambda p, a: self.beard_density(p, np.abs(a)))
        a, p, nrm = (np.concatenate(q) for q in zip((a, p, nrm), more))
        if len(p) < 300:  # nothing worth calling a beard
            return
        X, z, s = np.abs(p[:, 0]), p[:, 2], np.sign(p[:, 0])
        must = (z > f['mouth'] - .001) & (X < .036)
        down = np.stack([-.12 * p[:, 0] / .06, np.full(len(p), -.10), -np.ones(len(p))], -1)
        side = np.stack([s * (.10 + X * 30), np.full(len(p), .05), -1.0 - X * 24], -1)
        flow = np.where(must[:, None], side, down)
        L = np.interp(z, [-.119, -.10, -.075, -.045, 0], [.0125, .013, .0105, .006, .004]) * r.uniform(.6, 1.1, len(p))
        above = np.clip(z - self.mouth_line(X) + .0012, .0022, .0088)  # trimmed at the lip
        L = np.where(must, np.where(X < f['mouth_width'] / 2, above, .0088) * r.uniform(.75, 1.08, len(p)), L)
        L = L * (.40 + .60 * np.clip(self.beard_density(p, np.abs(a)), 0, 1))  # short at the edges: a trimmed line
        self.strands(self.grow(p, nrm, flow, L, 6, np.where(must, .3, .62)[:, None], .22, .42, 14), .00017, self.beard_mat, .25,
                     np.outer(self.patchy(p), np.linspace(.55, 1.35, 6)))

    def patchy(self, p):
        """Soft light and dark areas, so thick hair does not look like one flat colour."""
        r = np.random.default_rng(5)
        v = sum(np.sin(p @ r.normal(0, 420, 3) + r.uniform(0, 6)) for _ in range(6)) / 2.4
        return np.clip(.95 + .38 * v, .35, 1.7)

    LOW = [(0, 1), (.62, 1), (.74, .064), (.92, .050), (1.06, .034), (1.16, .0), (1.20, -.018), (1.40, -.020), (1.46, .014), (1.80, .016), (2.02, -.03), (2.4, -.066), (3.15, -.072)]

    def scalp_mask(self, a, z):
        """a >= 0. 1 where scalp hair grows."""
        f = self.f
        line = np.interp(a, [0, .35, .62, .74], [f['hairline'], f['hairline'] - .001, f['hairline'] - .004, .066])
        lo = np.where(a < .74, line, np.interp(a, *np.array(self.LOW).T))
        return step(-.0015, .003, z - lo)

    def locks(self, p, nrm, flow, length, k, group, tight, loose):
        """Grow strands, then gather them into locks: each strand follows its lock's guide and frays at the tip."""
        r, n = self.rng, len(p)
        c = r.choice(n, max(4, n // group), replace=False)
        near = np.empty(n, int)
        # uneven lock sizes look natural
        bias = r.uniform(.75, 1.3, len(c))
        for i in range(0, n, 2000):
            near[i:i + 2000] = np.argmin(((p[i:i + 2000, None] - p[c][None]) ** 2).sum(-1) * bias[None], 1)
        t = np.linspace(0, 1, k)[None, :, None]
        hold = tight * np.clip(t * 2.2, 0, 1) * (1 - loose * t ** 3)
        return near, c, hold

    def scalp(self):
        f, r = self.f, self.rng
        fit = self.fit

        def front(p, a, m):  # the photo decides where the forehead hairline is
            m = m * (.35 + .65 * step(0, .006, p[:, 2] - f['hairline'] + .002 * np.sin(p[:, 0] * 260)) * (np.abs(a) < .74) + .65 * (np.abs(a) >= .74))
            if fit:
                m = np.maximum(m, fit.dark(np.stack([p[:, 0], p[:, 2]], -1), 1) * (np.abs(a) < .9) * step(.052, .060, p[:, 2]))
            return m
        # short sides and back
        a, p, nrm = self.roots(int(62000 * f['strands']), -np.pi, np.pi, -.072, .108, lambda p, a: self.scalp_mask(np.abs(a), p[:, 2]) * (np.abs(a) > .62))
        s, x, y, z = np.sign(p[:, 0]), *p.T
        flow = np.stack([0 * s, np.where(np.abs(a) < 2, 1.0, .25), np.full(len(p), -.80)], -1)
        L = np.interp(z, [-.07, -.03, .0, .03, .06, .108], [.006, .008, .011, .021, .034, .045]) * r.uniform(.7, 1.1, len(p))
        wing = (s < 0) * step(.015, .045, z) * step(2.5, 1.7, np.abs(a)) * step(.75, 1.05, np.abs(a))
        near, c, hold = self.locks(p, nrm, flow, L, 7, 42, .62, .5)
        turn = r.normal(0, .16, (len(c), 3))
        P = self.grow(p, nrm, flow + turn[near], L * (1 + .12 * wing), 7, (.45 + .35 * wing)[:, None], .20, .06)
        self.strands(P + ((P[c][near] - p[c][near][:, None]) - (P - p[:, None])) * hold, .00017, self.hair_mat)
        # long top: lifts off the hairline, rolls over and lies to the character's left
        a, p, nrm = self.roots(int(60000 * f['strands']), -np.pi, np.pi, .046, .111, lambda p, a: front(p, a, self.scalp_mask(np.abs(a), p[:, 2])) * step(.050, .064, p[:, 2]))
        n, k = len(p), 18
        near, c, hold = self.locks(p, nrm, None, None, k, 150, .72, .55)
        m = len(c)
        gx, gy, gz = p[c].T
        g_front, g_right = step(.015, -.055, gy), step(.01, -.05, gx)
        base = np.stack([1.0 - .25 * step(.0, .07, gy), .42 - .30 * g_front + .25 * step(.0, .07, gy), -.05 + .12 * g_front], -1)
        base += r.normal(0, .075, (m, 3)) * [1, 1, .4]
        base /= np.linalg.norm(base, axis=1)[:, None]
        Lg = f['top_length'] * (.80 + .32 * g_front + .18 * g_right) * np.interp(gx, [-.07, -.03, .02, .045, .068], [1.1, 1.08, .95, .70, .40]) * r.uniform(.84, 1.10, m)
        lift = f['volume'] * (.35 + .65 * g_front) * r.uniform(.45, 1.0, m) + .003
        ph, amp = r.uniform(0, 6.28, m), r.uniform(.04, .17, m)
        mid, ax = np.array([0, .008, 0]), np.array([.0755, .098, .111])
        jit = r.normal(0, .07, (n, 3))
        own = r.uniform(.72, 1.06, n)
        h = lift[near] * r.uniform(.35, 1, n) ** .5
        q, out = p - nrm * .001, np.empty((n, k, 3))
        out[:, 0] = q
        for i in range(1, k):
            t = i / (k - 1)
            up = np.clip(1 - t * 2.3, 0, 1)
            fr = g_front[near]
            d = base[near] + jit + nrm * (up * (.75 + 1.0 * fr))[:, None]
            d[:, 1] -= .55 * fr * up                      # the front rolls forward first
            d[:, 2] += (1.25 * up * (.35 + .65 * g_right[near])) - 1.15 * t ** 2
            wave = amp[near] * np.sin(t * 5.2 + ph[near])
            d[:, 0] += wave * .5
            d[:, 1] += wave * .8
            d /= np.linalg.norm(d, axis=1)[:, None]
            q = q + d * (Lg[near] * own / (k - 1))[:, None]
            v = (q - mid) / ax
            R = np.linalg.norm(v, axis=1)
            want = 1 + h * min(1, t * 3.2) * (1 - .35 * t ** 2) / .1
            fix = np.where(R < want, want / R, np.where(R > want + .05, (want + .05) / R, 1))
            q = mid + (q - mid) * (1 + (fix - 1) * .7)[:, None]
            out[:, i] = q
        guide = out[c][near]
        out = out + (guide + (p - p[c][near])[:, None] * .30 - out) * hold
        self.strands(out, .00017, self.hair_mat)
        # a few loose hairs break the outline
        pick = r.choice(n, 260, replace=False)
        fly = out[pick] + (np.linspace(0, 1, k)[None, :, None] ** 2) * r.normal(0, .007, (260, 1, 3)) + nrm[pick][:, None] * .003 * np.linspace(0, 1, k)[None, :, None]
        self.strands(fly, .00010, self.hair_mat)
        # soft short hairs along the forehead
        a, p, nrm = self.roots(int(5000 * f['strands']), -.80, .80, .060, .086, lambda p, a: np.exp(-((p[:, 2] - f['hairline'] - .001) / .004) ** 2))
        self.strands(self.grow(p, nrm, np.stack([.7 + 0 * a, .3 + 0 * a, .8 + 0 * a], -1), r.uniform(.006, .016, len(p)), 5, .4, .1, .3), .00010, self.hair_mat)
