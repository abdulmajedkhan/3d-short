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
| `scripts/realhead.py` | made-up faces: surface, eyes, ears, hair, beard, expressions |
| `scripts/photohead.py` | faces from a photo: outline, picture, hair direction, ears, mouth |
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
4. **Without a photo** (`realhead.py`) skin, eyes, brows, beard and hair are all made by formulas.
5. **With a photo** (`photohead.py`) the picture decides and formulas only add depth:
   - *Outline:* from a centre point, look outwards in every direction until the background starts. The skull swells to that line,
     so the hair has the person's own shape.
   - *Features:* a smooth warp (thin plate spline) moves every point of the model to where it is in the photo. After that,
     a point's position is its photo position, so the picture is projected straight on, at full sharpness.
   - *Clean picture:* the background is replaced by the nearest hair or skin, wall colour is taken out of black hair, and it is sharpened a little.
   - *Hair direction:* the lines in the picture (structure tensor) give the direction at each spot. Strands follow it and take
     the photo's colour, each a bit lighter or darker than its neighbour so single hairs stay visible.
   - *Unseen parts:* sides, back and ears are made by formula in colours taken from the photo.
   - *Light:* the photo already contains light, so half of it glows by itself (`glow`) and half reacts to the scene (`light`).
   - *Mouth:* a thin strip between the lips turns clear when the jaw drops; hollow, teeth and tongue sit behind it.
6. **Expression.** `express()` moves skin and the hair rooted in it together: smile, jaw, brows, blink.

## Body
1. Overlapping simple shapes are melted into one surface (voxel remesh, then smoothing), so no joints show.
2. It is built with the arms 62 degrees out, halfway between hanging and raised, so neither end stretches much.
3. Every point follows nearby bones by weight. A helper bone turns half as far as the arm and keeps the shoulder full,
   and the shoulder rises when the arm does.
4. Buttons, pocket and collar are placed by shooting rays at the shirt, so they follow its shape.

## Lessons learned
- **Hand-drawn features only look like "someone similar".** Likeness came from measuring the photo and using its
  pixels. Do that first, tune by hand after.
- **Do not rebuild what the photo already shows.** A guessed head with a soft copy of the photo on it looked like a mask. Taking outline,
  eyes, beard and hair straight from the picture was the step that made people recognisable.
- **Hair is a direction problem.** Random strands look like fur or a helmet; strands along the real hair lines look like the person's haircut.
- **Moving points need smooth limits.** Any sudden start or stop in a movement shows as a line across the face.
- **Compare side by side** at the same crop and scale. Problems that are invisible alone are obvious next to the photo.
- **Separate limbs look like a doll.** One surface plus a skeleton fixed what no amount of joint shaping could.
- **Test extremes:** arms straight up, elbow fully bent, back view, walking. Standing still hides the bugs.
- **Very shiny thin hair sparkles** in sunlight. Beards need more roughness and less shine than head hair.
- **Uniform hair looks like a helmet.** It needs locks, small brightness differences and a few loose strands.
- **Skin must match** across face, neck and hands: take one colour from the photo and use it for all.
- **Check a different person** (no beard, other skin tone) after every change to the face.

## Extending
- Pose: add to `POSES` in `kit.py`. Mood: `MOODS`. Prop: `Prop`. Set: `make_set`.
- Hair style for made-up faces: `RealHead.scalp()` is the only style today. Split it into named styles.
- Side photo: `PhotoHead` uses one front photo. A profile photo could replace the formula for nose depth, ears and side hair.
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
