"""The 3D look for a person in a photo: a modelled face, not a picture.
The photo only gives measurements: positions, outline of the hair, direction of the hair, beard area and colours."""
import numpy as np
from mathutils.bvhtree import BVHTree
from photohead import PhotoHead, box_blur
from realhead import RealHead, link, lin, principled, step


class DesignHead(PhotoHead):
    photo_look, deep_mouth = False, True
    ear_tone = 1.0, .82, .78
    eyes = RealHead.eyes
    beard = RealHead.beard

    def beard_density(self, p, a):
        """Averaged over a few millimetres: no hard blocks, thin at the edges."""
        d = sum(RealHead.beard_density(self, p + [x, 0, z], a) for x, z in ((0, 0), (.0022, 0), (-.0022, 0), (0, .0020), (0, -.0020))) / 5
        lz = p[:, 2] - self.mouth_line(p[:, 0])
        X, m = np.abs(p[:, 0]), self.f['mouth']
        dip = m + .0118 - .0125 * np.clip(X / .034, 0, 1.2) ** 2
        must = np.exp(-(np.abs(p[:, 2] - dip) / .0068) ** 4) * step(.0365, .033, X) * (p[:, 1] < 0)
        if must.sum() > 50 and (d * must).sum() / must.sum() > .4:  # there is a moustache: fill the gaps light leaves in it
            d = np.maximum(d, 1.3 * must)
        lips = (np.abs(self.q_at(p[:, 0])) < .96) & (lz < .0004) & (lz > -.0074)
        return np.where(lips | (d < .10), 0, d)

    def __init__(self, parent, spec=None):
        self.given = spec or {}
        super().__init__(parent, {'grain': 0, 'shine': .3, 'blush': .22, 'scalp_tone': .4, 'bare': .7, 'hair_gloss': .10, **(spec or {})})

    def read_photo(self):
        super().read_photo()
        f, fit = self.f, self.fit
        # pure black hides all form: keep the hue, lift it enough for light to model the hair
        h = lin(f['hair'])
        lum = h @ [.3, .6, .1]
        if lum < .017:
            h = h * .4 + np.array([.0165, .0130, .0125]) * .8
            f['hair'] = self.hexed(h)
        if 'skin' not in self.given:  # photo skin looks pale once it is lit again: a little deeper and warmer
            f['skin'] = self.hexed(lin(f['skin']) * [.96, .84, .70])
        f['mouth_curve'] = max(f['mouth_curve'], .0024)  # a hint of a smile
        f['lips'] = self.hexed(np.clip(fit.lip / fit.cheek, [.45, .22, .22], [1.05, .75, .8]) * lin(f['skin']) * [1.0, .92, .95])

    @staticmethod
    def hexed(c):
        c = np.clip(c, 0, 1)
        return '#' + ''.join('%02X' % round(255 * (12.92 * v if v <= .0031308 else 1.055 * v ** (1 / 2.4) - .055)) for v in c)

    # ------------------------------------------------ skin
    def finish(self, me, P, A, Z):
        aa = np.abs(A)
        front = self.hair_front.reshape(Z.shape)
        side = self.scalp_mask(aa, Z) * step(.80, .95, aa)
        self.under_hair = np.maximum(front, side)
        plain = self.surf(A, Z)
        col = self.paint(plain, A, Z, self.under_hair)
        at = me.color_attributes.new('col', 'FLOAT_COLOR', 'POINT')
        at.data.foreach_set('color', np.concatenate([np.clip(col, 0, 1), np.ones((*Z.shape, 1))], -1).astype(np.float32).ravel())
        self.skin_mat = self.skin_material()
        self.obj = link(me, self.parent, self.skin_mat)
        me.materials.append(self.clear())
        plain = plain.reshape(-1, 3)
        self.parts.append((me.vertices, 'co', me, P, plain, False))
        self.shut = P + (self.eyes_shut(A, Z) - plain)
        me.update()
        self.tree = BVHTree.FromPolygons(P.tolist(), [tuple(p.vertices) for p in me.polygons])
        self.mouth()

    # ------------------------------------------------ brows: full and clean, placed on the real ones
    def brows(self):
        r, b = self.rng, self.fit.brow
        x = np.abs(b[:, 0])
        inner, outer = min(x[2], x[3]) - .0045, max(x[0], x[5]) - .004
        n = 6200
        # middle line and thickness of the real brow, column by column, made smooth
        cols = np.linspace(inner, outer, 28)
        guess = np.interp(cols, np.sort(x[:3]), b[:3, 1][np.argsort(x[:3])]) * .5 + np.interp(cols, np.sort(x[3:]), b[3:, 1][np.argsort(x[3:])]) * .5
        up = np.linspace(-.013, .009, 45)
        q = np.stack([np.repeat(cols, 45), (guess[:, None] + up).ravel()], -1)
        lum = sum(self.fit.at(q * [s, 1]) @ [.3, .6, .1] for s in (-1, 1)).reshape(28, 45) / 2
        bare = np.percentile(lum, 85, 1)[:, None]  # skin next to the brow, so side shadows do not count
        d = np.clip((.70 - lum / bare) / .22, 0, 1) * (guess[:, None] + up > .0065)
        some = d.sum(1) > 4
        if some.sum() > 10:
            t = (cols - inner) / (outer - inner)
            mid = np.polyval(np.polyfit(t[some], guess[some] + (d[some] * up).sum(1) / d[some].sum(1), 3), np.clip(t, t[some].min(), t[some].max()))
            wide = np.polyval(np.polyfit(t[some], d[some].sum(1) * (up[1] - up[0]) * 1.15, 2), np.clip(t, t[some].min(), t[some].max()))
        else:
            mid, wide = guess, np.full(28, .0085)
        wide = np.clip(wide * 1.35, .0105, .0155) * self.f.get('brow_full', 1)
        P, shade = [], []
        for s in (-1, 1):
            u, v = r.uniform(0, 1, n) ** 1.2, r.triangular(-1, 0, 1, n)
            X = inner + u * (outer - inner)
            thick = np.interp(X, cols, wide) * np.interp(u, [0, .08, .75, 1], [1, 1, .95, .35])
            z = np.interp(X, cols, mid) - .0008 + v * thick / 2
            z = np.maximum(z, np.interp(u, [0, .5, 1], [.0100, .0085, .0040]) + r.uniform(0, .0015, n))  # stay out of the eyelid fold
            p = self.at_x(X, z) * [s, 1, 1]
            flow = np.stack([s * np.ones(n), .35 * u, np.interp(u, [0, .15, .5, 1], [1.3, .7, .12, -.30]) - v * .45], -1)
            P.append(self.grow(p, np.stack([s * u * .5, 0 * u - 1, 0 * u], -1), flow, r.uniform(.0045, .008, n) * (1 - .3 * u), 6, .28, .12, .18, 10))
            shade.append(np.outer(r.uniform(.45, 1.15, n), np.linspace(.7, 1.2, 6)))
        self.strands(np.concatenate(P), .00012, self.beard_mat, .3, np.concatenate(shade))

    # ------------------------------------------------ hair: locks that follow the lines of the real hair
    def scalp(self):
        r = self.rng
        n, k = 2100, 14  # one guide for each lock
        x, z = r.uniform(-.108, .108, n * 6), r.uniform(-.004, .152, n * 6)
        p = np.stack([x, z], -1)
        on = r.uniform(0, 1, len(x)) < self.look(p, self.hairness) * (self.look(p, self.head) > .9) * self.hair_zone(x, z)
        x, z = x[on][:n], z[on][:n]
        G = self.follow(x, z, np.tile([1., .15], (len(x), 1)), r.uniform(.022, .050, len(x)), k, 0, .04)
        G = G[self.look(G[..., [0, 2]].reshape(-1, 2), self.hairness).reshape(G.shape[:2]).min(1) > .5]
        m, kids = len(G), 34
        t = np.linspace(0, 1, k)
        high = r.uniform(0, 1, m) ** 1.4  # some locks lie on top, others stay below
        rise = ((.0006 + .0085 * high)[:, None] * np.sin(np.pi * np.clip(t * .80 + .08, 0, 1)))[..., None]
        G = G - rise * [0, 1, 0] + rise * [0, 0, .35]
        off = r.normal(0, 1, (m, kids, 3)) * [.0023, .0013, .0023]
        t3 = t[None, None, :, None]
        P = G[:, None] + off[:, :, None] * (1 - .80 * t3 ** 1.4) + r.normal(0, .0009, (m, kids, 1, 3)) * t3 ** 3
        # deep locks are dark, top ones catch light in the middle of their curve
        rim = np.exp(-(np.linalg.norm(off, axis=2) / .0030) ** 2)
        shade = (.30 + 1.15 * high)[:, None, None] * (.55 + .75 * np.sin(np.pi * np.clip(t * .85 + .1, 0, 1)))[None, None] * (.55 + .7 * rim)[..., None]
        self.strands(P.reshape(-1, k, 3), .00017, self.hair_mat, .3, shade.reshape(-1, k))
        self.sides(-.066, -.036)
        # sideburns need more hairs than the rest of the side
        aa, a, zz = self.grid
        burn = self.scalp_mask(aa, zz) * step(.95, 1.10, aa) * step(1.65, 1.50, aa) * step(.045, .02, zz)
        self.side_hair(burn, 26000, lambda p, nr: np.tile([0, .15, -1.], (len(p), 1)), lambda p: np.full(len(p), .0062), .22, .00013)

    def coloured(self, P, radius, taper=.3, seen=None):
        self.strands(P, radius, self.hair_mat, taper)
