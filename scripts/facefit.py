"""Turns face-scan.json (landmarks + photo) into head measurements and a photo lookup. Runs inside Blender (numpy)."""
import json, os
import bpy
import numpy as np

PUPILS = .063  # metres between the pupils: the ruler for everything else


def tps(src, dst, soft=1e-4):
    """Smooth warp that carries src points onto dst points (thin plate spline)."""
    def U(d2):
        return np.where(d2 > 0, d2 * np.log(d2 + 1e-12), 0)
    k = PUPILS
    s = src / k
    n = len(s)
    K = U(((s[:, None] - s[None]) ** 2).sum(-1)) + np.eye(n) * soft
    P = np.c_[np.ones(n), s]
    A = np.block([[K, P], [P.T, np.zeros((3, 3))]])
    w = np.linalg.solve(A, np.r_[dst, np.zeros((3, 2))])

    def f(p):
        q, out = p / k, np.empty((len(p), 2))
        for i in range(0, len(q), 20000):
            c = q[i:i + 20000]
            out[i:i + 20000] = U(((c[:, None] - s[None]) ** 2).sum(-1)) @ w[:n] + np.c_[np.ones(len(c)), c] @ w[n:]
        return out
    return f


class FaceFit:
    def __init__(self, path):
        d = json.load(open(path))
        m = {k: np.array(v, float) for k, v in d['marks'].items()}
        a, b = m['pupil_r'][0], m['pupil_l'][0]
        self.mid, v = (a + b) / 2, b - a
        self.scale = PUPILS / np.hypot(*v)
        c, s = v / np.hypot(*v)
        self.R = np.array([[c, s], [s, -c]])  # photo pixels (y down) -> level face (z up)
        q = {k: (p - self.mid) @ self.R.T * self.scale for k, p in m.items()}
        flip = lambda p: p * [-1, 1]
        both = lambda r, l: (r + flip(l)) / 2          # average the two sides, given for the character's right (-x)
        mirror = lambda p, order: (p + flip(p[order])) / 2
        eye, brow = both(q['eye_r'], q['eye_l']), both(q['brow_r'], q['brow_l'])
        nose = mirror(q['nose'], [0, 7, 6, 5, 4, 3, 2, 1])
        lips = mirror(q['lips'], [6, 5, 4, 3, 2, 1, 0, 13, 12, 11, 10, 9, 8, 7])
        inner = q['lips_in']
        width = np.ptp(eye[:, 0])
        corner = lips[[0, 13]].mean(0)
        mouth = inner[:, 1].mean()
        self.params = dict(
            eye_width=float(width), eye_open=float(np.clip(eye[1:3, 1].mean() - eye[4:6, 1].mean(), .0045, .0115)),
            nose_width=float(max(np.ptp(nose[:, 0]) * 1.12, .030)), nose_base=float(nose[3:6, 1].mean()), nose_tip=float(nose[3:6, 1].mean() + .0118),
            mouth=float(mouth), mouth_width=float(abs(corner[0]) * 2), mouth_curve=float(np.clip(corner[1] - mouth, -.002, .005)))
        self.brow = brow
        # where each landmark sits on the model, and where it is in the photo
        src, dst = [], []

        def pair(model, photo):
            src.extend(model)
            dst.extend(photo)
        e = eye.copy()
        e[:, 0] += -PUPILS / 2 - (eye[0, 0] + eye[3, 0]) / 2
        pair(e, m['eye_r'])
        pair(flip(e), m['eye_l'])
        pair(brow, m['brow_r'])
        pair(flip(brow), m['brow_l'])
        pair(nose, m['nose'])
        pair(lips, m['lips'])
        back = lambda p: np.asarray(p) / self.scale @ self.R + self.mid
        rim = q['contour']
        side = both(rim[::-1], rim)  # first point is the character's left
        self.rim = side[:9]
        pair(side[:9], m['contour'][::-1][:9])
        pair(flip(side[:8]), m['contour'][:8])
        far = np.array([[0, .06], [-.05, .055], [.05, .055], [0, .10]])
        pair(far, back(far))
        self.warp = tps(np.array(src), np.array(dst))
        self.marks = m
        img = self.image = bpy.data.images.load(os.path.join(os.path.dirname(os.path.abspath(path)), d['photo']))
        w, h = img.size
        px = np.empty(w * h * img.channels, np.float32)
        img.pixels.foreach_get(px)
        px = px.reshape(h, w, img.channels)[::-1, :, :3]
        self.px = np.where(px <= .04045, px / 12.92, ((px + .055) / 1.055) ** 2.4)
        self.zoom = np.array([w / d['size'][0], h / d['size'][1]])
        cheek = np.array([[-.036, -.024], [.036, -.024], [-.018, .040], [.018, .040], [0, .044], [-.044, -.012]])
        cheek = (cheek[:, None] + np.random.default_rng(1).normal(0, .003, (6, 200, 2))).reshape(-1, 2)
        self.cheek = np.median(self.at(cheek), 0)
        low = np.array([(x, mouth - .0045) for x in np.linspace(-.010, .010, 80)])
        self.lip = np.median(self.at(low), 0)
        lum = lambda c: c @ [.3, .6, .1]
        jaw = np.array([(s * x, z) for s in (-1, 1) for x in (.012, .024, .034) for z in (-.090, -.096, -.102)])
        self.params['beard'] = int(self.dark(jaw).mean() > .4)
        top = np.median(self.at(np.random.default_rng(2).uniform([-.03, .088], [.03, .102], (400, 2))), 0)
        if lum(top) < .5 * lum(self.cheek):  # hair is there and darker than the skin
            v = np.clip(top * .7, .002, 1)
            self.params['hair'] = '#' + ''.join('%02X' % round(255 * (12.92 * q if q <= .0031308 else 1.055 * q ** (1 / 2.4) - .055)) for q in v)

    def at(self, p):
        """Linear colour of the photo at model points (x, z)."""
        q = self.warp(np.asarray(p)) * self.zoom - .5
        h, w = self.px.shape[:2]
        x, y = np.clip(q[:, 0], 0, w - 2), np.clip(q[:, 1], 0, h - 2)
        i, j = x.astype(int), y.astype(int)
        u, v = (x - i)[:, None], (y - j)[:, None]
        P = self.px
        return (P[j, i] * (1 - u) + P[j, i + 1] * u) * (1 - v) + (P[j + 1, i] * (1 - u) + P[j + 1, i + 1] * u) * v

    def dark(self, p, sides=2):
        """0 on bare skin, 1 on hair."""
        def one(q):
            rel = self.at(q) @ [.3, .6, .1] / (self.cheek @ [.3, .6, .1])
            t = np.clip((.40 - rel) / .26, 0, 1)
            return t * t * (3 - 2 * t)
        # a shadow falls on one side only, hair grows on both
        return one(np.asarray(p)) if sides == 1 else np.sqrt(one(np.asarray(p)) * one(np.asarray(p) * [-1, 1]))

    def brow_mask(self, X, z):
        b = self.brow
        x = np.abs(b[:, 0])
        up = np.interp(X, [x[2], x[1], x[0]], [b[2, 1], b[1, 1], b[0, 1]])
        dn = np.interp(X, [x[3], x[4], x[5]], [b[3, 1], b[4, 1], b[5, 1]])
        s = lambda a, b_, v: np.clip((v - a) / (b_ - a), 0, 1)
        return s(.007, -.001, z - up) * s(-.005, -.001, z - dn) * s(x[3] - .010, x[3] - .003, X) * s(x[0] + .001, x[0] - .006, X)
