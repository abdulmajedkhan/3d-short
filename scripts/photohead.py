"""Heads measured from a photo.
PhotoHead (face style "photo"): the picture itself is laid on the front.
It also reads the outline and the hair direction, which designhead.py uses for the 3D look."""
import math
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from realhead import RealHead, link, lin, principled, step

LUM = np.array([.3, .6, .1])


def box_blur(v, r):
    for axis in (0, 1):
        k = np.cumsum(np.concatenate([np.zeros_like(np.take(v, [0], axis)), np.pad(v, [(r, r) if a == axis else (0, 0) for a in range(v.ndim)], 'edge')], axis), axis)
        v = (np.take(k, range(2 * r + 1, k.shape[axis]), axis) - np.take(k, range(0, k.shape[axis] - 2 * r - 1), axis)) / (2 * r + 1)
    return v


class PhotoHead(RealHead):
    photo_look = deep_mouth = True
    ear_tone = .82, .67, .67

    def to_px(self, p):
        """Level face coordinates (x, z in metres) -> photo pixels."""
        f = self.fit
        return (np.asarray(p) / f.scale @ f.R + f.mid) * f.zoom

    def from_px(self, q):
        f = self.fit
        return (np.asarray(q) / f.zoom - f.mid) @ f.R.T * f.scale

    def look(self, p, img=None):
        """Photo value at level coordinates."""
        q = self.to_px(p) - .5
        P = self.fit.px if img is None else img
        h, w = P.shape[:2]
        x, y = np.clip(q[:, 0], 0, w - 2), np.clip(q[:, 1], 0, h - 2)
        i, j = x.astype(int), y.astype(int)
        u, v = x - i, y - j
        if P.ndim == 3:
            u, v = u[:, None], v[:, None]
        return (P[j, i] * (1 - u) + P[j, i + 1] * u) * (1 - v) + (P[j + 1, i] * (1 - u) + P[j + 1, i + 1] * u) * v

    # ------------------------------------------------ what the photo tells us
    def read_photo(self):
        px, fit = self.fit.px, self.fit
        lum = px @ LUM
        skin = fit.cheek @ LUM
        h, w = lum.shape
        # background: the colour along the top and upper sides of the picture
        edge = np.concatenate([px[:h // 12].reshape(-1, 3), px[:h // 3, :w // 30].reshape(-1, 3), px[:h // 3, -w // 30:].reshape(-1, 3)])
        bg = np.median(edge, 0)
        chroma = lambda c: c / (c.sum(-1, keepdims=True) + 1e-3)
        same = np.linalg.norm(chroma(px) - chroma(bg), axis=-1) < .10
        self.head = 1 - np.where(same & (lum > .30 * (bg @ LUM)), 1., 0.)
        self.head = box_blur(self.head, 2)
        self.hairness = box_blur(np.clip((.36 * skin - lum) / (.16 * skin), 0, 1), 1)
        # outline of the hair, as a distance from a centre point, for every direction
        self.centre = np.array([0, .02])
        self.angles = np.radians(np.arange(-14, 195, 1.5))
        r = np.arange(.05, .16, .0004)
        out = []
        for a in self.angles:
            ray = self.centre + r[:, None] * [math.cos(a), math.sin(a)]
            v = self.look(ray, self.head)
            gone = np.nonzero(np.convolve(v < .5, np.ones(10), 'valid') >= 10)[0]
            out.append(r[gone[0]] if len(gone) else np.nan)
        out = np.array(out)
        ok = ~np.isnan(out)
        out = np.interp(self.angles, self.angles[ok], out[ok])
        out = np.median(np.stack([np.roll(out, k) for k in range(-2, 3)]), 0)
        self.outline = np.convolve(np.pad(out, 2, 'edge'), np.ones(5) / 5, 'valid')
        # direction of the hair: along the lines of the picture (structure tensor)
        L = np.log(np.maximum(lum, 2e-3))
        gy, gx = np.gradient(box_blur(L, 1))
        a, b, c = (box_blur(v, 5) for v in (gx * gx, gx * gy, gy * gy))
        ang = .5 * np.arctan2(2 * b, a - c) + np.pi / 2
        self.dir2 = np.stack([np.cos(2 * ang), np.sin(2 * ang)], -1)
        self.dir2 = box_blur(self.dir2 * np.sqrt((a - c) ** 2 + 4 * b * b)[..., None], 4)

    def scalp_mask(self, a, z):
        """Hair on the sides: a tapering sideburn into the beard, close over the ear, down to the neck behind it."""
        line = self.f['hairline']
        z = z + .0022 * np.sin(a * 61) * np.sin(a * 23 + 1) + .0012 * np.sin(a * 140 + z * 900)
        lo = np.interp(a, [0, .62, .80, 1.02, 1.14, 1.24, 1.36, 1.46, 1.52, 1.64, 1.98, 2.10, 2.25, 2.6, 3.15],
                       [line, line - .004, .060, .034, .006, -.022, -.036, -.036, -.006, -.006, -.008, -.026, -.048, -.070, -.074])
        return step(-.002, .004, z - lo)

    BOX = (-.130, .130, -.160, .170)  # part of the level face plane kept as the skin picture

    def make_picture(self):
        """The photo, levelled, sharpened, and with the background replaced by the nearest hair or skin."""
        x0, x1, z0, z1 = self.BOX
        W, H = 1300, 1650
        X, Z = np.meshgrid(x0 + (np.arange(W) + .5) / W * (x1 - x0), z0 + (np.arange(H) + .5) / H * (z1 - z0))
        p = np.stack([X.ravel(), Z.ravel()], -1)
        T = self.look(p).reshape(H, W, 3)
        soft = box_blur(T, 3)
        T = np.clip(T + .9 * (T - soft), T * .5, T * 1.7)
        # black hair picks up the colour of the wall behind it: pull it back to neutral
        h = np.clip(self.look(p, self.hairness), 0, 1).reshape(H, W, 1) * step(-.05, .20, T[..., 1:2] / (T[..., :1] + 1e-4) - 1)  # shadows on skin are red, wall light is not
        T = T * (1 - h) + (T @ LUM)[..., None] * [1.06, .97, 1.0] * h
        m = (box_blur(self.look(p, self.head).reshape(H, W), 5) > .985).astype(float)
        out, have = T * m[..., None], m.copy()
        for r in (3, 9, 27, 80, 200):
            b, c = box_blur(T * m[..., None], r), box_blur(m, r)
            fill = (have == 0) & (c > .02)
            out[fill] = (b / np.maximum(c, 1e-6)[..., None])[fill]
            have[fill] = 1
        out[have == 0] = lin(self.f['hair'])
        self.pic = out
        self.pic_soft = box_blur(out, 22)
        im = self.image = bpy.data.images.new('face', W, H, float_buffer=True)
        im.colorspace_settings.name = 'Non-Color'
        im.pixels.foreach_set(np.dstack([np.clip(out, 0, 1), np.ones((H, W))]).astype(np.float32).ravel())
        im.pack()

    def hair_zone(self, x, z):
        """Where dark in the photo means head hair: above the brows, and lower down at the temples."""
        return np.maximum(step(.030, .045, z), step(.066, .071, np.abs(x)) * step(-.004, .010, z))

    def seam_faces(self, A, Z, F):
        """The strip between the lips that stretches when the jaw drops: it turns clear and shows the mouth behind it."""
        s = (np.abs(self.lz) < .0010) & (self.q < 1.0) & (np.abs(A) < .7)
        self.seam, self.open = s.ravel()[F].any(1).astype(np.int32), False

    def clear(self):
        m = bpy.data.materials.new('open')
        m.use_nodes = True
        nt = m.node_tree
        nt.links.new(nt.nodes.new('ShaderNodeBsdfTransparent').outputs[0], nt.nodes['Material Output'].inputs[0])
        return m

    def pic_uv(self, p):
        x0, x1, z0, z1 = self.BOX
        return np.stack([(p[:, 0] - x0) / (x1 - x0), (p[:, 1] - z0) / (z1 - z0)], -1)

    def pic_at(self, p, img=None):
        img = self.pic if img is None else img
        h, w = img.shape[:2]
        uv = self.pic_uv(p)
        return img[np.clip((uv[:, 1] * h).astype(int), 0, h - 1), np.clip((uv[:, 0] * w).astype(int), 0, w - 1)]

    def flow(self, p, prefer):
        """Unit direction of the hair in the picture at level points; 'prefer' picks which way along the line."""
        d = self.look(p, self.dir2)
        t = .5 * np.arctan2(d[:, 1], d[:, 0])
        v = np.stack([np.cos(t), np.sin(t)], -1) @ self.fit.R.T  # pixels -> level
        s = np.sign((v * prefer).sum(1))
        return v * np.where(s == 0, 1, s)[:, None]

    def around(self, x, z):
        q = np.stack([x, z], -1) - self.centre
        return np.arctan2(q[..., 1], q[..., 0]), np.linalg.norm(q, axis=-1)

    # ------------------------------------------------ surface
    def skin(self):
        f = self.f
        self.read_photo()
        if self.photo_look:
            self.make_picture()
        na = 900
        z = np.linspace(self.zz[0], self.zz[-1], 640)  # even rows: uneven ones show as lines across the face
        u = np.linspace(-1, 1, na, endpoint=False)
        a = np.pi * (u * .45 + .55 * np.sign(u) * np.abs(u) ** 2.2)
        A, Z = np.meshgrid(a, z)
        # rows of points run along the lips, so the mouth opens with a clean edge
        mz = f['mouth']
        x0 = np.abs(self.surf(a, np.full(na, mz))[:, 0])
        Z = Z + (self.mouth_line(x0) - mz)[None] * (np.abs(a) < 1.2) * np.exp(-((Z - mz) / .011) ** 2)
        P = self.surf(A, Z)
        lz, q = self.lz, self.q
        shape = Z.shape
        P = P.reshape(-1, 3)
        aa, zz = np.abs(A.ravel()), Z.ravel()
        # 1. every feature moves to where it is in the photo
        w = self.from_px(self.fit.warp(P[:, [0, 2]]) * self.fit.zoom) if self.photo_look else P[:, [0, 2]]
        hold = step(.085, .055, zz)[:, None] * step(-.119, -.108, zz)[:, None]
        P[:, [0, 2]] = P[:, [0, 2]] * (1 - hold) + w * hold
        # 2. the skull swells to the outline of the hair
        t, r = self.around(P[:, 0], P[:, 2])
        tb = np.linspace(self.angles[0], self.angles[-1], 140)
        skull = np.zeros(140)
        k = np.clip(np.round((t - tb[0]) / (tb[1] - tb[0])).astype(int), 0, 139)
        inside = (t > tb[0]) & (t < tb[-1])
        np.maximum.at(skull, k[inside], r[inside])
        skull = np.convolve(np.pad(np.where(skull > 0, skull, np.median(skull)), 2, 'edge'), np.ones(5) / 5, 'valid')
        t2 = np.where(t < tb[0], t + 2 * np.pi, t)
        rs = np.interp(t2, tb, skull)
        ro = np.interp(t2, self.angles, self.outline)
        calm = np.convolve(np.pad(self.outline, 20, 'edge'), np.ones(41) / 41, 'valid')
        back = step(.0, .05, P[:, 1])
        ro = ro * (1 - back) + np.minimum(ro, np.interp(t2, self.angles, calm)) * back
        scalp = self.scalp_mask(aa, zz)
        up = step(-.004, .018, P[:, 2])
        rho = r / rs
        grow = 1 + (np.clip(ro / rs, .97, 1.35) - 1) * step(.55, 1.0, rho) * up
        covered = np.maximum(self.look(P[:, [0, 2]], box_blur(self.hairness, 5)) * self.hair_zone(P[:, 0], P[:, 2]), step(-.02, .005, P[:, 1]))
        grow = 1 + (grow - 1) * covered  # bare temples keep the shape of the skull
        c = self.centre
        P[:, 0] = c[0] + (P[:, 0] - c[0]) * grow
        P[:, 2] = c[1] + (P[:, 2] - c[1]) * grow
        # 3. hair has thickness towards the front and back as well
        front = P[:, 1] < .0
        hair = self.look(P[:, [0, 2]], box_blur(self.hairness * 1., 6)) * self.hair_zone(P[:, 0], P[:, 2]) * front
        self.hair_front = hair
        puff = hair * (.004 + .016 * step(.050, .085, P[:, 2]) * step(.128, .09, P[:, 2]))
        P[:, 1] -= puff
        P[:, 1] += np.where(front, 0, scalp * .013 * step(-.07, .0, zz) * step(0, .06, P[:, 1]))
        side = scalp * step(1.0, 1.5, aa) * step(2.6, 1.7, aa)
        self.grid, self.shape = (aa, A.ravel(), zz), shape
        self.P = P
        n = shape[1]
        i, j = np.meshgrid(np.arange(n), np.arange(shape[0] - 1))
        F = np.stack([j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i], -1).reshape(-1, 4)
        me = bpy.data.meshes.new('skin')
        me.from_pydata(P, [], F)
        me.polygons.foreach_set('use_smooth', np.ones(len(F), bool))
        self.seam_faces(A, Z, F)
        if not self.photo_look:
            return self.finish(me, P, A, Z)
        # photo coordinates; past the edge of the face the picture is held, not stretched off it
        half = np.zeros((shape[0], 2))
        X = P[:, 0].reshape(shape)
        half[:, 0], half[:, 1] = X.min(1), X.max(1)
        lo, hi = np.repeat(half[:, 0], n), np.repeat(half[:, 1], n)
        cx, hw = (lo + hi) / 2, np.maximum((hi - lo) / 2, 1e-4)
        rel = (P[:, 0] - cx) / hw
        keep = np.clip(rel, -.95, .95)
        q2 = np.stack([cx + keep * hw, np.maximum(P[:, 2], -.114)], -1)
        uv = self.pic_uv(q2)
        lay = me.uv_layers.new(name='photo')
        lay.data.foreach_set('uv', uv[F.ravel()].astype(np.float32).ravel())
        # beyond the edge the soft colours of the edge go on, then plain skin or hair
        edge = self.pic_at(np.stack([cx + np.clip(rel, -.84, .84) * hw, np.clip(P[:, 2], -.104, .14)], -1), self.pic_soft)
        skin_c, hair_c = lin(f['skin']), lin(f['hair'])
        far = step(-.008, .022, P[:, 1])[:, None]
        col = edge * (1 - far) + skin_c * far
        col = col * (1 - scalp[:, None]) + hair_c * .6 * scalp[:, None]
        if f['beard']:
            thick = np.clip(self.beard_density(self.surf(A, Z).reshape(-1, 3), aa), 0, 1) * step(.75, 1.0, aa) * step(.045, .02, P[:, 1])
            col = col * (1 - .62 * thick[:, None]) + hair_c * .62 * thick[:, None]
            chin = (step(-.098, -.110, zz) * step(.012, -.012, P[:, 1]))[:, None]
            col = col * (1 - chin) + hair_c * 1.3 * chin
        w = step(.97, .84, np.abs(rel)) * step(.03, -.01, P[:, 1]) * step(-.116, -.108, zz)
        at = me.color_attributes.new('col', 'FLOAT_COLOR', 'POINT')
        at.data.foreach_set('color', np.c_[np.clip(col, 0, 1), w].astype(np.float32).ravel())
        self.skin_mat = self.photo_material()
        inside_m = self.clear()
        self.obj = link(me, self.parent, self.skin_mat)
        me.materials.append(inside_m)
        flat = np.stack([self.surf(A, Z)[..., 0].ravel(), P[:, 1], zz], -1)  # expressions use the plain coordinates
        self.parts.append((me.vertices, 'co', me, P, flat, False))
        me.update()
        self.tree = BVHTree.FromPolygons(P.tolist(), F.tolist())
        self.mouth()

    def mouth(self):
        """Dark hollow, upper teeth and tongue. Hidden behind the lips until the jaw drops."""
        mz = self.f['mouth']
        y0 = float(np.nan_to_num(self.on_front(np.array([0.]), np.array([mz + .004]))[0], nan=-.09))

        def shell(name, X, Y, Z, colour, rough):
            r, c = X.shape
            f = [(j * c + i, j * c + i + 1, (j + 1) * c + i + 1, (j + 1) * c + i) for j in range(r - 1) for i in range(c - 1)]
            me = bpy.data.meshes.new(name)
            me.from_pydata(np.stack([X, Y, Z], -1).reshape(-1, 3), [], f)
            me.polygons.foreach_set('use_smooth', [True] * len(f))
            o = link(me, self.parent, principled(name, colour, rough)[0])
            o.hide_render = True
            return o
        u, v = np.meshgrid(np.linspace(0, 2 * np.pi, 48), np.linspace(.0, 1, 16))
        w = self.f['mouth_width'] / 2
        rad = np.sqrt(1 - v ** 2)
        X = rad * np.cos(u) * (w + .004)
        hollow = shell('hollow', X, y0 + .0075 + 8 * X ** 2 + v * .030, mz - .010 + rad * np.sin(u) * .021, '#2A0909', .8)
        x, t = np.meshgrid(np.linspace(-.021, .021, 121), np.linspace(0, 1, 8))
        gap = np.abs(np.sin(x / .0072 * np.pi)) ** .35
        teeth = shell('teeth', x, y0 + .0062 + 13 * x ** 2 + .0008 * (1 - gap), mz + .006 - t * (.0085 - 6 * x ** 2 - .0010 * (1 - gap)), '#D9D2C4', .3)
        a, b = np.meshgrid(np.linspace(0, 2 * np.pi, 32), np.linspace(0, 1, 10))
        tongue = shell('tongue', b * .015 * np.cos(a), y0 + .022 - b * .012 * np.sin(a), mz - .021 + .006 * np.sqrt(1 - b ** 2), '#A8504E', .45)
        self.inner = hollow, teeth, tongue

    def photo_material(self):
        """The photo already contains its light, so part of it shines by itself and the scene adds only part of its shading."""
        m, b = principled('photo', self.f['skin'], .55, Specular_IOR_Level=.07)
        nt = m.node_tree
        N, L = nt.nodes.new, nt.links.new
        im, uv, vc, mix = N('ShaderNodeTexImage'), N('ShaderNodeUVMap'), N('ShaderNodeVertexColor'), N('ShaderNodeMix')
        im.image, im.interpolation, im.extension = self.image, 'Cubic', 'EXTEND'
        uv.uv_map, vc.layer_name = 'photo', 'col'
        mix.data_type = 'RGBA'
        L(uv.outputs[0], im.inputs[0])
        L(vc.outputs['Alpha'], mix.inputs[0])
        L(vc.outputs['Color'], mix.inputs[6])
        L(im.outputs[0], mix.inputs[7])
        dim = N('ShaderNodeVectorMath')
        dim.operation = 'SCALE'
        dim.inputs['Scale'].default_value = self.f.get('light', .55)
        L(mix.outputs[2], dim.inputs[0])
        L(dim.outputs[0], b.inputs['Base Color'])
        L(mix.outputs[2], b.inputs['Emission Color'])
        b.inputs['Emission Strength'].default_value = self.f.get('glow', .5)
        return m

    def eyes(self):
        self.balls = []

    def express(self, smile=0, jaw=0, brow=0, slant=0, blink=0):
        super().express(smile, jaw, brow, slant, blink)
        if self.open != (jaw > .04):  # the dark inside only shows while the mouth is open
            self.open = not self.open
            self.obj.data.polygons.foreach_set('material_index', self.seam * int(self.open))
            self.obj.data.update()
            for o in self.inner:
                o.hide_render = not self.open

    # ------------------------------------------------ ears: size and distance from the photo, folds from a formula
    def ears(self):
        n, k = 96, 44
        t, r = np.meshgrid(np.linspace(0, 2 * np.pi, n, endpoint=False), np.linspace(0, 1, k))
        c, s_ = np.cos(t), np.sin(t)
        G = lambda x, m, w: np.exp(-((x - m) / w) ** 2)
        wide = .0158 * (1 - .34 * step(.1, -1, s_)) * (1 + .05 * s_)
        Y, V = r * wide * c - .0025 * step(0, -1, r * s_), r * s_  # Y back, V up (-1..1)
        ang = np.arctan2(s_, c)  # 0 back, pi/2 top, pi front
        helix = .0050 * G(r, .90, .085) * step(-1.3, -.5, ang) * step(3.05, 2.5, np.where(ang < -2, ang + 2 * np.pi, ang))
        anti = .0040 * G(r, .56, .11) * step(-1.5, -.7, ang) * step(2.3, 1.5, ang)
        bowl = -.0085 * G(Y, -.0030, .0062) * G(V, -.12, .30)
        tragus = .0045 * G(Y, -.0125, .0030) * G(V, -.14, .14)
        lobe = .0022 * G(V, -.80, .20)
        H = helix + anti + bowl + tragus + lobe - .004 * step(.95, 1, r)
        F = [(j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i) for j in range(k - 1) for i in range(n)]
        skin = lin(self.f['skin']) * self.ear_tone
        shade = 1 - .55 * step(0, -.008, H) - .22 * G(r, .74, .07) * step(-1, 0, ang)
        zs = np.arange(-.075, .020, .001)
        xs = np.arange(.055, .115, .0005)
        near = np.abs(self.P[:, 1] - .012) < .018
        found = []
        for s in (-1, 1):
            g = self.look(np.stack(np.meshgrid(s * xs, zs), -1).reshape(-1, 2), self.head).reshape(len(zs), len(xs)) > .5
            reach = np.where(g.any(1), xs[np.argmin(np.where(np.cumprod(g, 1) > 0, 1, 0), 1)], .055)
            face = np.array([np.max(s * self.P[near & (np.abs(self.P[:, 2] - z) < .003), 0], initial=.06) for z in zs])
            on = (reach - face > .004) & (zs < .012)
            if on.sum() > 12:
                found.append((zs[on].max(), zs[on].min(), np.percentile((reach - face)[on], 85)))
        top, bot, out = np.mean(found, 0) if found else (.008, -.048, .012)
        half = np.clip((top - bot) / 2, .025, .0285)
        mid = np.clip((top + bot) / 2, -.024, -.016)
        out = np.clip(out * .8, .006, .0105)
        for s in (-1, 1):
            z = mid + V * half
            face = np.array([np.max(s * self.P[near & (np.abs(self.P[:, 2] - q) < .004), 0], initial=.06) for q in np.linspace(mid - half, mid + half, 24)])
            root = np.interp(z, np.linspace(mid - half, mid + half, 24), np.minimum(face, np.median(face) + .003)) - .0025
            rise = np.clip((Y + .0165) / .034, 0, 1)
            pts = np.stack([s * (root + rise ** .8 * out + H * .7), .016 + Y * .95 + (z - mid) * .20, z], -1).reshape(-1, 3)
            me = bpy.data.meshes.new('ear')
            me.from_pydata(pts, [], F if s > 0 else [q[::-1] for q in F])
            me.polygons.foreach_set('use_smooth', [True] * len(F))
            me.uv_layers.new(name='photo')
            col = me.color_attributes.new('col', 'FLOAT_COLOR', 'POINT')
            col.data.foreach_set('color', np.c_[skin[None] * shade.reshape(-1, 1), np.zeros(n * k)].astype(np.float32).ravel())
            o = link(me, self.parent, self.skin_mat)
            o.modifiers.new('t', 'SOLIDIFY').thickness = .0035

    # ------------------------------------------------ hair coloured by the photo
    def tinted(self):
        m, b = principled('strands', self.f['hair'], .5, Specular_IOR_Level=.12)
        nt = m.node_tree
        at = nt.nodes.new('ShaderNodeAttribute')
        at.attribute_name = 'tint'
        dim = nt.nodes.new('ShaderNodeVectorMath')
        dim.operation = 'SCALE'
        dim.inputs['Scale'].default_value = self.f.get('light', .55)
        nt.links.new(at.outputs['Color'], dim.inputs[0])
        nt.links.new(dim.outputs[0], b.inputs['Base Color'])
        nt.links.new(at.outputs['Color'], b.inputs['Emission Color'])
        b.inputs['Emission Strength'].default_value = self.f.get('glow', .5)
        return m

    def coloured(self, P, radius, taper=.3, seen=None):
        """seen: 1 = colour of the picture, 0 = plain hair colour"""
        if not len(P):
            return
        o = self.strands(P, radius, self.tint_mat, taper)
        n, k = P.shape[:2]
        flat = P.reshape(-1, 3)
        plain = lin(self.f['hair'])[None] * np.repeat(self.rng.uniform(.6, 2.2, n), k)[:, None]
        if seen is None:
            seen = np.zeros(n)
        s = np.repeat(seen, k)[:, None]
        # neighbouring hairs are never equally bright: this keeps single strands visible
        vary = np.repeat(self.rng.choice([.45, .7, .9, 1.1, 1.5], n), k)[:, None]
        c = self.pic_at(flat[:, [0, 2]]) * vary * s + plain * (1 - s) if s.any() else plain
        at = o.data.attributes.new('tint', 'FLOAT_COLOR', 'POINT')
        at.data.foreach_set('color', np.c_[np.clip(c, 0, 1), np.ones(len(c))].astype(np.float32).ravel())

    def on_front(self, x, z):
        """Depth of the surface seen from the front, for arrays of points (nan where nothing is hit)."""
        d, o = Vector((0, 1, 0)), self.tree.ray_cast
        y = np.empty(len(x))
        for i, (a, b) in enumerate(zip(x.tolist(), z.tolist())):
            h = o((a, -1, b), d)[0]
            y[i] = h.y if h else np.nan
        return y

    def follow(self, x, z, prefer, length, k, lift, noise=.12):
        """Strands that run along the hair lines of the photo and float just above the surface."""
        r, n = self.rng, len(x)
        q = np.stack([x, z], -1)
        pts = [q]
        jit = r.normal(0, noise, (n, 2))
        d = None
        for _ in range(k - 1):
            v = self.flow(q, prefer if d is None else d) + jit
            v /= np.linalg.norm(v, axis=1)[:, None]
            d = v if d is None else d * .5 + v * .5
            q = q + d * (length / (k - 1))[:, None]
            pts.append(q)
        q = np.stack(pts, 1)
        y = self.on_front(q[..., 0].ravel(), q[..., 1].ravel()).reshape(n, k)
        ok = ~np.isnan(y).any(1)
        q, y = q[ok], y[ok]
        t = np.linspace(0, 1, k)[None]
        y = np.minimum.accumulate(np.minimum(y, y[:, :1] + .012), 1) * .0 + y - np.sin(np.pi * np.clip(t * .8, 0, 1)) * lift * r.uniform(.3, 1, (len(q), 1)) + .0003 * (t == 0)
        # no strand may jump over an edge
        ok = np.abs(np.diff(y, axis=1)).max(1) < length[ok] / (k - 1) * 2.2
        return np.stack([q[..., 0], y, q[..., 1]], -1)[ok]

    def brows(self):
        self.tint_mat = self.tinted()
        r = self.rng
        n = 9000
        x, z = r.uniform(-.064, .064, n), r.uniform(-.004, .034, n)
        b = self.fit.brow
        p = np.stack([x, z], -1)
        m = np.zeros(n)
        for s in (-1, 1):  # around the brow landmarks of each side, in level coordinates
            c = self.from_px(self.fit.marks['brow_r' if s < 0 else 'brow_l'] * self.fit.zoom)
            d = np.min([np.linalg.norm(p - (c[i] * (1 - u) + c[j] * u), axis=1) for i, j in ((0, 1), (1, 2), (2, 3), (3, 4), (4, 5), (0, 4), (1, 3)) for u in (0, .33, .66, 1)], 0)
            m = np.maximum(m, step(.006, .002, d))
        on = r.uniform(0, 1, n) < m * self.look(p, self.hairness)
        x, z = x[on], z[on]
        P = self.follow(x, z, np.stack([np.sign(x), .25 + 0 * x], -1), r.uniform(.004, .007, len(x)), 5, .0010)
        self.coloured(P, .00008, seen=np.ones(len(P)))

    def on_lips(self, p):
        """Inside the outline of the lips in the photo?"""
        c = self.from_px(self.fit.marks['lips'] * self.fit.zoom)
        c = c[np.argsort(np.arctan2(*(c - c.mean(0)).T[::-1]))]
        inside = np.zeros(len(p), bool)
        for a, b in zip(c, np.roll(c, -1, 0)):
            cross = (a[1] > p[:, 1]) != (b[1] > p[:, 1])
            inside ^= cross & (p[:, 0] < (b[0] - a[0]) * (p[:, 1] - a[1]) / (b[1] - a[1] + 1e-12) + a[0])
        return inside

    def beard(self):
        if not self.f['beard']:
            return
        r = self.rng
        n = 60000
        x, z = r.uniform(-.075, .075, n), r.uniform(-.118, self.f['nose_base'] + .004, n)
        on = r.uniform(0, 1, n) < self.look(np.stack([x, z], -1), self.hairness)
        x, z = x[on][:26000], z[on][:26000]
        P = self.follow(x, z, np.stack([x * 6, -1 + 0 * x], -1), r.uniform(.003, .0075, len(x)), 5, .0018, .2)
        # hairs on the lips would hang in the open mouth like threads
        P = P[~self.on_lips(P[..., [0, 2]].reshape(-1, 2)).reshape(P.shape[:2]).any(1)]
        self.coloured(P, .00008, seen=np.ones(len(P)))
        # sides, where the picture is too steep
        aa, a, zz = self.grid
        d = self.beard_density(self.surf(a, zz), aa) * step(.72, .95, aa) * (self.P[:, 1] < .035)
        self.side_hair(d, 75000, lambda p, nr: np.stack([0 * p[:, 0], .15 + 0 * p[:, 0], -1 + 0 * p[:, 0]], -1), lambda p: np.interp(p[:, 2], [-.11, -.06, 0], [.009, .006, .004]), .22, .00008)
        # under the chin
        under = step(-.096, -.108, zz) * step(.022, .0, self.P[:, 1])
        self.side_hair(under, 9000, lambda p, nr: np.stack([p[:, 0] * 4, -.35 + 0 * p[:, 0], -1 + 0 * p[:, 0]], -1), lambda p: np.full(len(p), .0085), .25, .00009)

    def side_hair(self, density, n, flow, length, lift, radius):
        r = self.rng
        P, w = self.P, self.shape[1]
        d = np.clip(density, 0, 1)
        g = P.reshape(*self.shape, 3)
        area = np.linalg.norm(np.cross(np.roll(g, -1, 1) - g, np.gradient(g, axis=0)), axis=-1).ravel()
        pr = d * area
        if pr.sum() <= 0:
            return
        i = r.choice(len(P), n, p=pr / pr.sum())
        nr = np.cross(np.roll(g, -1, 1) - np.roll(g, 1, 1), np.gradient(g, axis=0)).reshape(-1, 3)[i]
        nr /= np.linalg.norm(nr, axis=1)[:, None] + 1e-12
        p = P[i] + r.normal(0, .0006, (n, 3))
        S = self.grow(p, nr, flow(p, nr), length(p) * r.uniform(.7, 1.15, n), 7, lift, .22, .14, 30)
        self.coloured(S, radius)

    def scalp(self):
        r = self.rng
        # front: along the real hair lines, in the real colours
        n = 90000
        x, z = r.uniform(-.105, .105, n), r.uniform(.028, .150, n)
        p = np.stack([x, z], -1)
        on = r.uniform(0, 1, n) < self.look(p, self.hairness) * (self.look(p, self.head) > .9) * step(.030, .045, z)
        x, z = x[on][:34000], z[on][:34000]
        P = self.follow(x, z, np.tile([1., .15], (len(x), 1)), r.uniform(.012, .030, len(x)), 9, .0035, .07)
        # no strand may take the colour of bare forehead
        P = P[self.look(P[..., [0, 2]].reshape(-1, 2), self.hairness).reshape(P.shape[:2]).min(1) > .75]
        self.coloured(P, .00011, seen=np.ones(len(P)))
        self.sides()

    def sides(self, y0=-.045, y1=-.015):
        aa, a, zz = self.grid
        m = self.scalp_mask(aa, zz) * step(y0, y1, self.P[:, 1])
        s = lambda p: np.sign(p[:, 0])
        burn = lambda p: step(.018, .004, p[:, 1]) * step(.034, .012, p[:, 2])  # sideburns: short and straight down

        def way(p, nr):
            b = burn(p)
            y = np.where(p[:, 1] < .05, 1., .15) * (1 - b) + .12 * b
            z = (-.55 - .8 * step(.0, .08, p[:, 1])) * (1 - b) - b
            return np.stack([(.25 * step(.05, .09, p[:, 2]) - s(p) * .1 * step(.03, .08, p[:, 1])) * (1 - b), y, z], -1)

        def long(p):
            return np.interp(p[:, 2], [-.07, -.03, .0, .04, .09, .13], [.007, .009, .013, .022, .030, .034]) * (1 - burn(p)) + .005 * burn(p)
        self.side_hair(m, 70000, way, long, .22, .00013)
