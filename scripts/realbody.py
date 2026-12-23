"""A one-piece body: shirt, trousers and skin are single smooth surfaces bent by a skeleton,
so shoulders, elbows and knuckles have no visible joints. Used when a character has "head": "real"."""
import bpy, math
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
from realhead import step, lin, principled

UPPER, FORE = .292, .250          # shoulder to elbow, elbow to wrist
ARM_REST, LEG_REST = 62, 5        # degrees outwards while the surface is built
# finger: across the palm (- = thumb side), knuckle height, three bone lengths, radius
FINGERS = [(-.0315, -.093, (.041, .025, .019), .0088), (-.0100, -.098, (.045, .029, .020), .0091), (.0115, -.094, (.041, .027, .020), .0086), (.0315, -.084, (.032, .020, .018), .0075)]


def rings(table, n=28, per=10):
    """(z, half x, half y, centre x, centre y) rows -> closed smooth tube"""
    t = np.array(table, float)
    s = np.arange(len(t))
    q = np.linspace(0, len(t) - 1, (len(t) - 1) * per + 1)
    i = np.clip(q.astype(int), 0, len(t) - 2)
    f = (q - i)[:, None]
    m = np.gradient(t, axis=0)
    h = lambda a, b, c, d: a * (2 * f**3 - 3 * f**2 + 1) + b * (f**3 - 2 * f**2 + f) + c * (3 * f**2 - 2 * f**3) + d * (f**3 - f**2)
    r = h(t[i], m[i], t[i + 1], m[i + 1])
    r[:, 1:3] = np.maximum(r[:, 1:3], .002)
    a = np.linspace(0, 2 * np.pi, n, endpoint=False)
    v = np.stack([r[:, 3:4] + r[:, 1:2] * np.cos(a), r[:, 4:5] + r[:, 2:3] * np.sin(a), np.repeat(r[:, :1], n, 1)], -1).reshape(-1, 3)
    k = len(r)
    F = [(j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i) for j in range(k - 1) for i in range(n)]
    F += [tuple(range(n))[::-1], tuple((k - 1) * n + i for i in range(n))]
    if r[0, 0] > r[-1, 0]:
        F = [q[::-1] for q in F]
    return v, F


def blob(size, at, turn=(0, 0, 0)):
    t = np.linspace(-1, 1, 9)
    v, F = rings([(z, math.sqrt(max(0, 1 - z * z)) + .02, math.sqrt(max(0, 1 - z * z)) + .02, 0, 0) for z in np.sin(t * np.pi / 2)], 20, 2)
    M = np.array(Matrix.Rotation(turn[2], 3, 'Z') @ Matrix.Rotation(turn[1], 3, 'Y') @ Matrix.Rotation(turn[0], 3, 'X'))
    return (v * size) @ M.T + at, F


class RealBody:
    def __init__(self, person, spec, colors, empty):
        self.p, self.spec, self.c, self.empty = person, spec, colors, empty
        L = person.limbs
        for s in L.values():
            s['shoulder'].rotation_euler = (0, -s['s'] * math.radians(ARM_REST), 0)
            s['hip'].rotation_euler = (0, -s['s'] * math.radians(LEG_REST), 0)
        for L_ in L.values():  # helper bone: turns half as far as the arm, keeps the shoulder full
            h = L_['half'] = empty(person.spine, L_['shoulder'].location)
            h.rotation_mode = 'QUATERNION'
            h.rotation_quaternion = L_['rest_q'] = L_['shoulder'].rotation_euler.to_quaternion()
        self.fingers()
        bpy.context.view_layer.update()
        self.at = {}
        for n, o in self.joints().items():
            self.at[n] = o.matrix_world.copy()
        self.skeleton()
        cloth = self.cloth(colors['top'], .82, 1.0)
        self.skin = self.skin_mat(colors['skin'])
        long = spec.get('sleeves') != 'rolled'
        self.shirt_parts(long, cloth)
        self.trousers(self.cloth(colors['trousers'], .9, .8))
        self.shoes(colors['shoes'], colors.get('sole', '#D9D9DE'))
        for side in L:
            self.arm(side, long)

    def joints(self):
        d = {'spine': self.p.spine, 'pelvis': self.p.pelvis}
        for side, L in self.p.limbs.items():
            d.update({f'{n}_{side}': L[n] for n in ('half', 'shoulder', 'elbow', 'wrist', 'hip', 'knee', 'ankle')})
            for i, f in enumerate(L['fingers']):
                d.update({f'f{i}{k}_{side}': e for k, e in enumerate(f)})
        return d

    def fingers(self):
        for L in self.p.limbs.values():
            L['fingers'] = []
            for y, z, ln, r in FINGERS:
                a = self.empty(L['wrist'], (0, y, z))
                a.rotation_euler = (y * 2.6, 0, 0)  # a little fan
                b = self.empty(a, (0, 0, -ln[0]))
                L['fingers'].append((a, b, self.empty(b, (0, 0, -ln[1]))))
            a = self.empty(L['wrist'], (-L['s'] * .006, -.026, -.026))
            a.rotation_euler = (-.72, 0, 0)
            b = self.empty(a, (0, 0, -.044))
            b.rotation_euler = (.30, 0, 0)
            L['fingers'].append((a, b, self.empty(b, (0, 0, -.034))))
            L['rest'] = [[e.rotation_euler.copy() for e in f] for f in L['fingers']]

    def follow(self, side):
        L = self.p.limbs[side]
        L['half'].location = L['shoulder'].location
        L['half'].rotation_quaternion = L['rest_q'].slerp(L['shoulder'].rotation_euler.to_quaternion(), .5)

    def curl(self, side, amount):
        """0 = flat open hand, .3 = relaxed, 1 = fist"""
        L = self.p.limbs[side]
        for i, (f, rest) in enumerate(zip(L['fingers'], L['rest'])):
            for k, e in enumerate(f):
                if i < 4:
                    turn = amount * (78, 98, 60)[k] * (.86 + .09 * i if amount < .8 else 1)
                    e.rotation_euler = (rest[k].x * (1 - amount), L['s'] * math.radians(turn), 0)
                else:
                    e.rotation_euler = (rest[k].x * (1 - .35 * amount), L['s'] * math.radians(amount * (42, 38, 50)[k]), 0)

    # ------------------------------------------------ skeleton
    def skeleton(self):
        a = bpy.data.armatures.new('rig')
        self.rig = o = bpy.data.objects.new('rig', a)
        bpy.context.scene.collection.objects.link(o)
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.mode_set(mode='EDIT')
        for n, M in self.at.items():
            b = a.edit_bones.new(n)
            b.head, b.tail = (0, 0, 0), (0, .05, 0)
            b.matrix = M.normalized()
        bpy.ops.object.mode_set(mode='OBJECT')
        for n, e in self.joints().items():
            c = o.pose.bones[n].constraints.new('COPY_TRANSFORMS')
            c.target = e
        o.parent = self.p.root
        o.hide_render = True

    def surface(self, parts, voxel, smooth, m, cut=None, thick=0):
        """Melt overlapping parts into one surface."""
        V, F, n = [], [], 0
        for v, f, joint in parts:
            M = np.array(self.at[joint])
            V.append(np.asarray(v) @ M[:3, :3].T + M[:3, 3])
            F += [tuple(i + n for i in q) for q in f]
            n += len(v)
        me = bpy.data.meshes.new('body')
        me.from_pydata(np.concatenate(V), [], F)
        o = bpy.data.objects.new('body', me)
        bpy.context.scene.collection.objects.link(o)
        r = o.modifiers.new('r', 'REMESH')
        r.mode, r.voxel_size, r.use_smooth_shade = 'VOXEL', voxel, True
        s = o.modifiers.new('s', 'SMOOTH')
        s.factor, s.iterations = .5, smooth
        me2 = bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get()))
        o.modifiers.clear()
        o.data = me2
        me2.materials.clear()
        me2.materials.append(m)
        co = np.empty(len(me2.vertices) * 3)
        me2.vertices.foreach_get('co', co)
        co = co.reshape(-1, 3)
        if cut is not None:
            import bmesh
            bm = bmesh.new()
            bm.from_mesh(me2)
            for point, normal in cut:
                g = list(bm.verts) + list(bm.edges) + list(bm.faces)
                bmesh.ops.bisect_plane(bm, geom=g, plane_co=point, plane_no=normal, clear_outer=True)
            bm.to_mesh(me2)
            bm.free()
            co = np.empty(len(me2.vertices) * 3)
            me2.vertices.foreach_get('co', co)
            co = co.reshape(-1, 3)
        me2.polygons.foreach_set('use_smooth', np.ones(len(me2.polygons), bool))
        return o, co

    def bind(self, o, W, relax=0, thick=0):
        """W: joint -> weight per vertex"""
        names = list(W)
        w = np.stack([W[n] for n in names], 1)
        if relax:
            e = np.empty(len(o.data.edges) * 2, int)
            o.data.edges.foreach_get('vertices', e)
            e = e.reshape(-1, 2)
            deg = np.bincount(e.ravel(), minlength=len(w))[:, None] + 1
            for _ in range(relax):
                acc = w.copy()
                np.add.at(acc, e[:, 0], w[e[:, 1]])
                np.add.at(acc, e[:, 1], w[e[:, 0]])
                w = acc / deg
        w /= w.sum(1)[:, None]
        q = np.round(w * 60).astype(int)
        for i, n in enumerate(names):
            g = o.vertex_groups.new(name=n)
            for k in range(1, 61):
                idx = np.nonzero(q[:, i] == k)[0]
                if len(idx):
                    g.add(idx.tolist(), k / 60, 'REPLACE')
        a = o.modifiers.new('a', 'ARMATURE')
        a.object = self.rig
        o.parent = self.p.root
        if thick:
            t = o.modifiers.new('t', 'SOLIDIFY')
            t.thickness, t.offset = thick, -1

    def local(self, co, joint):
        M = np.array(self.at[joint].inverted())
        return co @ M[:3, :3].T + M[:3, 3]

    # ------------------------------------------------ materials
    def cloth(self, color, rough, fold):
        m, b = principled('cloth', color, rough, Specular_IOR_Level=.2, Sheen_Weight=.15)
        nt = m.node_tree
        N, link = nt.nodes.new, nt.links.new
        co, mp, fo, we, b1, b2 = N('ShaderNodeTexCoord'), N('ShaderNodeMapping'), N('ShaderNodeTexNoise'), N('ShaderNodeTexNoise'), N('ShaderNodeBump'), N('ShaderNodeBump')
        mp.inputs['Rotation'].default_value, mp.inputs['Scale'].default_value = (.2, .5, 0), (9, 9, 3.2)
        fo.inputs['Scale'].default_value, fo.inputs['Detail'].default_value, fo.inputs['Distortion'].default_value = 1, 1.5, .8
        we.inputs['Scale'].default_value = 700
        b1.inputs['Strength'].default_value, b1.inputs['Distance'].default_value = .55 * fold, .03
        b2.inputs['Strength'].default_value, b2.inputs['Distance'].default_value = .10, .001
        link(co.outputs['Object'], mp.inputs[0])
        link(mp.outputs[0], fo.inputs['Vector'])
        link(co.outputs['Object'], we.inputs['Vector'])
        link(fo.outputs[0], b1.inputs['Height'])
        link(we.outputs[0], b2.inputs['Height'])
        link(b1.outputs[0], b2.inputs['Normal'])
        link(b2.outputs[0], b.inputs['Normal'])
        return m

    def skin_mat(self, color):
        m, b = principled('hands', color, .5, Subsurface_Weight=.12, Subsurface_Scale=.006, Specular_IOR_Level=.35)
        nt = m.node_tree
        N, link = nt.nodes.new, nt.links.new
        co, no, bu = N('ShaderNodeTexCoord'), N('ShaderNodeTexNoise'), N('ShaderNodeBump')
        no.inputs['Scale'].default_value, no.inputs['Detail'].default_value = 420, 3
        bu.inputs['Strength'].default_value, bu.inputs['Distance'].default_value = .15, .0008
        link(co.outputs['Object'], no.inputs['Vector'])
        link(no.outputs[0], bu.inputs['Height'])
        link(bu.outputs[0], b.inputs['Normal'])
        return m

    # ------------------------------------------------ clothes
    def shirt_parts(self, long, m):
        wide = 1.06 if self.spec.get('build') == 'sturdy' else 1
        parts = [(*rings([(-.16, .178 * wide, .136, 0, .004), (-.05, .177 * wide, .134, 0, .002), (.06, .172 * wide, .128, 0, -.002), (.18, .176 * wide, .130, 0, -.004), (.30, .186 * wide, .134, 0, -.004),
                          (.37, .176 * wide, .122, 0, 0), (.425, .130 * wide, .098, 0, .004), (.470, .084, .076, 0, .008), (.497, .064, .060, 0, .008)], 48), 'spine')]
        for s in (-1, 1):
            parts.append((*blob((.095, .034, .075), (s * .078, -.088, .305)), 'spine'))      # chest
            parts.append((*blob((.085, .040, .085), (s * .085, .080, .33)), 'spine'))         # shoulder blade
            parts.append((*blob((.122, .054, .034), (s * .108, .010, .418), (0, s * .30, 0)), 'spine'))  # slope from neck to shoulder
        for side in ('l', 'r'):
            s = self.p.limbs[side]['s']
            parts.append((*rings([(.045, .024, .034, 0, 0), (.028, .042, .052, 0, 0), (0, .055, .064, 0, 0), (-.07, .062, .066, 0, 0), (-.16, .058, .060, 0, 0), (-.25, .056, .058, 0, 0), (-UPPER - .03, .052, .054, 0, 0)]), f'shoulder_{side}'))
            end = -FORE + .012 if long else -.085
            parts.append((*rings([(.035, .050, .052, 0, 0), (0, .054, .058, 0, .003), (-.06, .054, .054, 0, 0), (end * .75 - .02, .047 if long else .054, .047 if long else .054, 0, 0), (end - .04, .036 if long else .053, .038 if long else .053, 0, 0)]), f'elbow_{side}'))
        cut = [((0, 0, self.at['spine'].translation.z - .105), (0, 0, -1))]
        for side in ('l', 'r'):
            M = self.at[f'elbow_{side}']
            # keep the plane local to the sleeve: it lies outside the torso in the rest pose
            cut.append((M @ Vector((0, 0, -FORE + .012 if long else -.085)), M.to_3x3() @ Vector((0, 0, -1))))
        o, co = self.surface(parts, .0075, 14, m, cut)
        me = self.shirt_mesh = o.data
        self.tree = BVHTree.FromPolygons([v.co for v in me.vertices], [p.vertices[:] for p in me.polygons])
        W = {'spine': np.ones(len(co))}
        for side in ('l', 'r'):
            s = self.p.limbs[side]['s']
            q = self.local(co, f'shoulder_{side}')
            perp = np.hypot(q[:, 0], q[:, 1])
            body = self.local(co, 'spine')
            arm = step(-.075, .110, -q[:, 2]) * step(.150, .070, perp) * step(.06, .15, s * body[:, 0])
            mid = 4 * arm * (1 - arm) * .8
            low = step(UPPER - .055, UPPER + .055, -q[:, 2]) * (arm > .5)
            W[f'shoulder_{side}'], W[f'elbow_{side}'] = arm * (1 - low), arm * low
            W[f'shoulder_{side}'] = W[f'shoulder_{side}'] * (1 - mid * .5)
            W[f'half_{side}'] = mid * .5 * (1 + arm * 0)
            W['spine'] = np.clip(W['spine'] - arm - mid * .25, 0, 1)
        self.bind(o, W, 14, .004)
        for side in ('l', 'r'):  # cuffs
            M = np.array(self.at[f'elbow_{side}'])
            z = -FORE + .030 if long else -.075
            r = .0405 if long else .0565
            h = .020 if long else .024
            t = [(z + h, r - .003, r - .003, 0, 0), (z + h * .9, r + .002, r + .002, 0, 0), (z, r + .003, r + .003, 0, 0), (z - h * .9, r + .002, r + .002, 0, 0), (z - h, r - .003, r - .003, 0, 0), (z - h * .8, r - .009, r - .009, 0, 0), (z, r - .010, r - .010, 0, 0)]
            v, F = rings(t, 40, 4)
            me = bpy.data.meshes.new('cuff')
            me.from_pydata(v @ M[:3, :3].T + M[:3, 3], [], F[:-2])
            me.polygons.foreach_set('use_smooth', [True] * len(me.polygons))
            me.materials.append(m)
            c = bpy.data.objects.new('cuff', me)
            bpy.context.scene.collection.objects.link(c)
            self.bind(c, {f'elbow_{side}': np.ones(len(v))})

    def front(self, x, z, out=0):
        """Point on the chest in spine space."""
        M = self.at['spine']
        hit = self.tree.ray_cast(M @ Vector((x, -1, z)), Vector((0, 1, 0)))[0]
        return M.inverted() @ hit + Vector((0, -out, 0)) if hit else Vector((x, -.05, z))

    def bare_neck(self, skin):
        """Cloth hidden inside a round neck takes the skin colour, so it can never show through."""
        me = self.shirt_mesh
        me.materials.append(skin)
        c = np.empty(len(me.polygons) * 3)
        me.polygons.foreach_get('center', c)
        q = self.local(c.reshape(-1, 3), 'spine')
        a = np.arctan2(q[:, 0], .008 - q[:, 1])
        me.polygons.foreach_set('material_index', (q[:, 2] > .462 - .026 * np.cos(a) + .006).astype(int))

    def round_neck(self, t, k):
        """Point on the shirt around the neck: t = degrees from the front, k = 0 at the collar, 1 at the neck."""
        M, a = self.at['spine'], math.radians(t)
        z = (.462 - .026 * math.cos(a)) * (1 - k) + .500 * k
        d = Vector((math.sin(a), -math.cos(a), 0))
        hit = None
        while hit is None:  # above the rim of the shirt: go down to it
            hit = self.tree.ray_cast(M @ (Vector((0, .008, z)) + d * .5), -d)[0]
            z -= .0015
        return M.inverted() @ hit + d * (.0025 + .0035 * k * k)

    def trousers(self, m):
        from_hip = self.p.THIGH
        shin = self.p.SHIN
        parts = [(*rings([(.11, .150, .108, 0, 0), (.04, .160, .114, 0, .002), (-.03, .158, .118, 0, .006), (-.09, .120, .108, 0, .008), (-.115, .06, .07, 0, .006)], 40), 'pelvis')]
        for s in (-1, 1):
            parts.append((*blob((.080, .062, .080), (s * .075, .050, -.075)), 'pelvis'))
        for side in ('l', 'r'):
            parts.append((*rings([(.05, .070, .080, 0, 0), (-.03, .081, .096, 0, .002), (-.14, .082, .092, 0, 0), (-.30, .070, .076, 0, 0), (-from_hip - .02, .062, .066, 0, -.003)]), f'hip_{side}'))
            parts.append((*rings([(.03, .060, .064, 0, 0), (-.03, .061, .066, 0, -.002), (-.14, .062, .068, 0, .008), (-.28, .056, .060, 0, .004), (-shin + .02, .055, .061, 0, -.004), (-shin - .05, .055, .062, 0, -.004)]), f'knee_{side}'))
        cut = [((0, 0, self.at['ankle_l'].translation.z - .032), (0, 0, -1))]
        o, co = self.surface(parts, .0085, 12, m, cut)
        W = {'pelvis': np.ones(len(co))}
        for side in ('l', 'r'):
            s = self.p.limbs[side]['s']
            q = self.local(co, f'hip_{side}')
            leg = step(-.03, .10, -q[:, 2]) * step(-.012, .012, s * co[:, 0])
            low = step(from_hip - .06, from_hip + .06, -q[:, 2])
            W[f'hip_{side}'], W[f'knee_{side}'] = leg * (1 - low), leg * low
            W['pelvis'] = np.clip(W['pelvis'] - leg, 0, 1)
        self.bind(o, W, 8, .004)

    def shoes(self, color, sole):
        up, _ = principled('shoe', color, .42)
        so, _ = principled('sole', sole, .75)
        floor = -.09
        #      along the foot, half width, half height, sideways, centre height
        t = [(-.082, .010, .012, 0, .035), (-.078, .024, .028, 0, .036), (-.060, .034, .044, 0, .046), (-.015, .037, .055, 0, .050), (.040, .041, .046, 0, .040), (.090, .047, .035, 0, .030),
             (.135, .048, .027, 0, .026), (.172, .039, .021, 0, .023), (.192, .024, .015, 0, .021), (.200, .008, .007, 0, .020)]
        for side, L in self.p.limbs.items():
            for m, grow, lo, hi in ((up, 0, .016, 9), (so, .005, 0, .020)):
                v, F = rings([(a, w + grow, h if m is up else .05, x + L['s'] * .006 * step(0., .15, a), y) for a, w, h, x, y in t], 40, 6)
                v = np.stack([v[:, 0], -v[:, 2], floor + np.clip(v[:, 1], lo, hi)], -1)
                me = bpy.data.meshes.new('shoe')
                me.from_pydata(v, [], F)
                me.polygons.foreach_set('use_smooth', [True] * len(F))
                me.materials.append(m)
                o = bpy.data.objects.new('shoe', me)
                bpy.context.scene.collection.objects.link(o)
                o.parent = L['ankle']
                if m is so:
                    b = o.modifiers.new('e', 'EDGE_SPLIT')
                    b.split_angle = .8

    # ------------------------------------------------ forearm and hand, one skin
    def arm(self, side, long):
        s = self.p.limbs[side]['s']
        el, wr = f'elbow_{side}', f'wrist_{side}'
        k = .82 if long else 1
        parts = [(*rings([(-.045, .036 * k, .038 * k, 0, 0), (-.065, .042 * k, .044 * k, 0, 0), (-.11, .038 * k, .041 * k, 0, 0), (-.18, .029 * k, .034 * k, 0, 0), (-FORE + .015, .0215, .0295, 0, 0), (-FORE - .012, .0205, .0300, 0, 0)], 32), el)]
        # palm: x = thickness, y = width, back of the hand on the outside
        parts.append((*rings([(.012, .0195, .0275, 0, 0), (-.018, .0180, .0330, 0, 0), (-.050, .0160, .0405, 0, .001), (-.078, .0138, .0425, 0, .001), (-.095, .0110, .0390, 0, 0)], 36), wr))
        parts.append((*blob((.0150, .0165, .034), (-s * .008, -.026, -.040), (-.42, 0, 0)), wr))   # ball of the thumb
        parts.append((*blob((.0115, .0135, .034), (-s * .007, .025, -.048)), wr))                  # heel of the hand
        for i, (y, z, ln, r) in enumerate(FINGERS):
            parts.append((*blob((r * 1.12, r * 1.12, r * 1.2), (s * .0018, y, z + .002)), wr))      # knuckle
            parts.append((*rings([(.030, r * .8, r * .8, 0, 0), (0, r * 1.05, r * 1.05, 0, 0), (-ln[0] / 2, r * .95, r * .96, 0, 0), (-ln[0], r * 1.0, r * 1.0, 0, 0)], 16, 5), f'f{i}0_{side}'))
            parts.append((*rings([(.006, r * .9, r * .95, 0, 0), (0, r * 1.0, r * 1.0, 0, 0), (-ln[1] / 2, r * .90, r * .92, 0, 0), (-ln[1], r * .92, r * .93, 0, 0)], 16, 5), f'f{i}1_{side}'))
            parts.append((*rings([(.005, r * .85, r * .88, 0, 0), (0, r * .92, r * .92, 0, 0), (-ln[2] * .6, r * .82, r * .86, 0, 0), (-ln[2] * .92, r * .58, r * .64, 0, 0), (-ln[2] * 1.05, r * .2, r * .25, 0, 0)], 16, 5), f'f{i}2_{side}'))
        t = 4
        parts.append((*rings([(.012, .011, .013, 0, 0), (-.012, .0122, .0140, 0, 0), (-.044, .0104, .0108, 0, 0)], 18, 5), f'f{t}0_{side}'))
        parts.append((*rings([(.006, .0095, .0100, 0, 0), (0, .0104, .0108, 0, 0), (-.017, .0092, .0098, 0, 0), (-.034, .0094, .0102, 0, 0)], 18, 5), f'f{t}1_{side}'))
        parts.append((*rings([(.005, .0088, .0095, 0, 0), (0, .0094, .0102, 0, 0), (-.015, .0082, .0096, 0, 0), (-.025, .0055, .0068, 0, 0), (-.029, .002, .003, 0, 0)], 18, 5), f'f{t}2_{side}'))
        o, co = self.surface(parts, .0021, 5, self.skin)
        q = self.local(co, el)
        W = {el: step(FORE + .032, FORE - .045, -q[:, 2])}
        hand = 1 - W[el]
        h = self.local(co, wr)
        W[wr] = hand.copy()
        # each vertex belongs to the closest finger
        bones = [(i, [self.at[f'f{i}{k}_{side}'].translation for k in range(3)] + [self.at[f'f{i}2_{side}'] @ Vector((0, 0, -(FINGERS[i][2][2] if i < 4 else .028)))]) for i in range(5)]
        dist = []
        for i, pts in bones:
            d = np.full(len(co), 9.)
            for a, b in zip(pts, pts[1:]):
                a, b = np.array(a), np.array(b)
                u = np.clip(((co - a) @ (b - a)) / ((b - a) @ (b - a)), 0, 1)
                d = np.minimum(d, np.linalg.norm(co - a - u[:, None] * (b - a), axis=1))
            dist.append(d)
        near = np.argmin(dist, 0)
        for i, pts in bones:
            ln = FINGERS[i][2] if i < 4 else (.044, .034, .028)
            along = -self.local(co, f'f{i}0_{side}')[:, 2]
            on = (near == i) * (step(-.009, .010, along) if i < 4 else step(-.012, .022, along) * step(.030, .017, dist[i]))
            a, b = step(ln[0] - .007, ln[0] + .007, along), 0
            along2 = -self.local(co, f'f{i}1_{side}')[:, 2]
            b = step(ln[1] - .006, ln[1] + .006, along2) * a
            W[f'f{i}0_{side}'], W[f'f{i}1_{side}'], W[f'f{i}2_{side}'] = on * (1 - a) * hand, on * (a - b) * hand, on * b * hand
            W[wr] = W[wr] - on * hand
        W[wr] = np.clip(W[wr], 0, 1)
        self.bind(o, W, 4)
        nail, _ = principled('nail', '#D9A898', .28)
        for i in range(5):
            n = blob((.0016, .0052 if i < 4 else .0066, .0062 if i < 4 else .0078), (0, 0, 0))
            me = bpy.data.meshes.new('nail')
            me.from_pydata(n[0], [], n[1])
            me.polygons.foreach_set('use_smooth', [True] * len(me.polygons))
            me.materials.append(nail)
            e = bpy.data.objects.new('nail', me)
            bpy.context.scene.collection.objects.link(e)
            e.parent = self.p.limbs[side]['fingers'][i][2]
            r = FINGERS[i][3] if i < 4 else .0095
            e.location = (s * r * .76, 0, -.0125 if i < 4 else -.0165)
