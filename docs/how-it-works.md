# How it works

For developers, and for Claude before it changes the code.

## Files
| File | Job |
|---|---|
| `scripts/animate.py` | runs Blender once per shot, joins frames into clips |
| `scripts/kit.py` | inside Blender: characters, props, sets, poses, keyframes, saved characters |
| `scripts/avatar.py` | photo to `~/3d-characters/<name>/` |
| `scripts/face_marks.swift` | landmarks from a photo (Apple Vision, on device) |
| `scripts/facefit.py` | landmarks to measurements, and colour lookup in the photo |
| `scripts/realhead.py` | the face surface, eyes, ears, hair, beard, expressions |
| `scripts/realbody.py` | one-piece shirt, trousers, arms and hands, with a skeleton |
| `scripts/captions.py`, `make_short.py` | captions, sound, final video |

No meshes or textures are downloaded. Everything is made by code, using only Python's standard library and the
numpy inside Blender.

## Face
1. **Ruler.** The distance between the pupils is set to 63 mm, an average adult. All else is measured from it.
2. **Level and mirror.** The head tilt is removed, then left and right landmarks are averaged. The model is
   symmetrical; the photo does not have to be.
3. **Surface.** The skin is a formula, `surf(angle, height)`: rings for the skull plus bumps for brow, nose, lips
   and eye sockets. Changing a number reshapes the face, with the same points in the same order.
4. **Photo skin.** A smooth warp (thin plate spline) links each landmark on the model to the same landmark in the
   photo. Each front point takes its colour through that warp and fades to painted skin at the sides.
5. **Light.** Slow left/right brightness differences are removed, so the photo's lamp does not fight the scene's.
6. **Hair.** Brows and beard grow where the photo is dark on *both* sides, because a shadow falls on one side only.
   Head hair grows in locks: a few hundred guides, with each strand pulled towards its guide and fraying at the tip.
7. **Expression.** `express()` moves skin and the hair rooted in it together: smile, jaw, brows, blink.

## Body
1. Overlapping simple shapes are melted into one surface (voxel remesh, then smoothing), so no joints show.
2. It is built with the arms 62 degrees out, halfway between hanging and raised, so neither end stretches much.
3. Every point follows nearby bones by weight. A helper bone turns half as far as the arm and keeps the shoulder full,
   and the shoulder rises when the arm does.
4. Buttons, pocket and collar are placed by shooting rays at the shirt, so they follow its shape.

## Lessons learned
- **Hand-drawn features only look like "someone similar".** Likeness came from measuring the photo and using its
  pixels. Do that first, tune by hand after.
- **Compare side by side** at the same crop and scale. Problems that are invisible alone are obvious next to the photo.
- **Separate limbs look like a doll.** One surface plus a skeleton fixed what no amount of joint shaping could.
- **Test extremes:** arms straight up, elbow fully bent, back view, walking. Standing still hides the bugs.
- **Very shiny thin hair sparkles** in sunlight. Beards need more roughness and less shine than head hair.
- **Uniform hair looks like a helmet.** It needs locks, small brightness differences and a few loose strands.
- **Skin must match** across face, neck and hands: take one colour from the photo and use it for all.
- **Check a different person** (no beard, other skin tone) after every change to the face.

## Extending
- Pose: add to `POSES` in `kit.py`. Mood: `MOODS`. Prop: `Prop`. Set: `make_set`.
- Hair style: `RealHead.scalp()` is the only style today. Split it into named styles chosen by a `face` option.
- Clothes: `RealBody.shirt_parts()` and `Character.shirt()`.

Quick checks before committing:

```bash
python3 scripts/animate.py examples/knees --stills
```
```bash
python3 scripts/animate.py examples/avatars --stills
```

## Privacy rules for this repository
No photos, scans, saved characters or measurements of real people, including as default values or test files.
