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
| `scripts/designhead.py` | faces from a photo in the 3D look (default) |
| `scripts/photohead.py` | reads outline and hair direction from a photo; ears and mouth; the photo look |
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
5. **With a photo, 3D look** (`designhead.py`, the default). Everything is modelled. The photo only gives measurements:
   - *Outline:* from a centre point, look outwards in every direction until the background starts. The skull swells to that line,
     so the hair has the person's own shape.
   - *Hair direction:* the lines in the picture (structure tensor) give the direction at each spot. About 2,000 locks follow it.
     Each lock has its own height; low ones are dark, high ones catch light. That contrast is what makes hair look sculpted.
   - *Brows:* middle line and thickness are measured column by column, then smoothed and drawn full and clean.
   - *Beard:* grows where the photo is dark on both sides, averaged over a few millimetres, short at the edges.
   - *Colours:* skin, lips and hair are single colours taken from the photo. Pure black hair is lifted a little, because black hides all form.
   - *Mouth:* a thin strip between the lips turns clear when the jaw drops; hollow, teeth and tongue sit behind it.
     The rows of points run along the lips, so the edge stays clean.
6. **With a photo, photo look** (`photohead.py`, `"style": "photo"`). The cleaned and sharpened picture is laid on the front and strands take its colours.
   Very like the person, but it reads as a photo on a head. `designhead.py` builds on its outline and hair reading.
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
- **Measure from the photo, do not paste it.** Three versions were tried. A guessed face looked like somebody else. The real photo on the head
  was recognisable but looked like a photo, not a character. Modelling everything from the photo's measurements gave both: a 3D design that is still the person.
- **Likeness sits in a few shapes:** outline of the hair, hairline, brow thickness and angle, beard line. Get those right first.
- **Eyes need a bright spot, bright whites and a pink inner corner.** Without them the face looks dead.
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
