# story.json

Units are metres, seconds and degrees. X = right, Y = away from the default camera, Z = up.
Characters face the camera; `turn: 90` faces them right, `-90` left.

```json
{
  "characters": {"hero": {"colors": {"top": "#F4B41A", "trousers": "#3D6493", "shoes": "#F2F2F2", "skin": "#D9A27C", "hair": "#2B1B14"}}},
  "shots": [
    {"seconds": 3, "set": "street",
     "camera": [{"t": 0, "at": [0, -5, 1.2], "look": [0, 0, 1]}, {"t": 3, "at": [0, -3, 1.4]}],
     "objects": [
       {"type": "character", "who": "hero", "turn": 90, "do": "run", "mood": "scared",
        "keys": [{"t": 0, "at": [-2, 0, 0]}, {"t": 3, "at": [2, 0, 0], "ease": "linear"}]}
     ]}
  ]
}
```

**Sets:** `studio` (plain blue, for x-rays), `street`, `field`, `space`

## Keys
`keys` is a list of moments. Each one keeps everything from the key before it, so only write what changes.

| Field | Meaning |
|---|---|
| `t` | time in the shot |
| `at` | position; for characters this is where the feet are, and the hips adjust to the legs |
| `turn`, `tilt`, `scale` | rotate around up, tip forward/back, size |
| `ease` | how it arrives at this key: `smooth` (default), `linear`, `fall` (speeds up), `stop` (slows down), `hold` |

An object without `keys` can carry `at`, `turn`, `tilt`, `scale`, `pose`, `mood` directly.
`from` / `until` show an object only during part of the shot.

## Characters
- `pose`: stand, ready, jump, fall, stiff, crouch, hands_up, think, point, shocked, sit, lie.
  `lie` is only straight limbs: add `"tilt": -90` to put the character on its back.
  `sit` measures `at` from the feet, so put the seat about 0.5 m up.
- Custom pose: `{"base": "stand", "arm_r": [forward, sideways, elbow], "leg_l": [forward, sideways, knee], "lean": 10, "nod": 5, "look": 20}`
- `mood`: neutral, happy, scared, pain, angry, curious
- `do`: `walk` or `run`, a leg cycle on the spot; also move `at`, about 1.2 m/s walking and 3 m/s
  running. Set `"do": null` in a later key to stop.
- `xray: true`: see-through body with a skeleton
- `colors`: top, trousers, shoes, sole, skin, hair, lips
- Looks: `hair`: curly (default), swept, none · `beard: true` · `brows: "thick"` · `eyelids: true` ·
  `nose: "broad"` · `jaw: "broad"` · `build: "sturdy"`
- `head: "real"`: realistic face with hair strands and a one-piece body with jointed fingers. Tune it with `face`:
  any value from `DEFAULT` in `scripts/realhead.py`, e.g. `{"nose_width": 0.040, "beard": 0}` (metres; `beard` 0 or 1)
- `hands` (realistic characters, also in keys): 0 flat open hand, 0.28 relaxed (default), 1 fist
- Clothes: `top`: hoodie (default), shirt, tee · `sleeves: "rolled"`

### Saved characters
A `who` that is not described in the story is looked up in `~/3d-characters/<who>/character.json` (change the
folder with the `SHORT_CHARACTERS` environment variable). To change something for one story only, or use the same
person twice, describe it with `saved`:

```json
"characters": {
  "sara_work": {"saved": "sara", "outfit": "office"},
  "sara_red": {"saved": "sara", "colors": {"top": "#B3262E"}}
}
```

Making one from a photo: [docs/avatar.md](../docs/avatar.md).

## Props
| Type | Options |
|---|---|
| `box`, `wall` | `size: [x, y, z]`, `color`, `xray` |
| `crate`, `ball` | `size` (one number) |
| `car`, `tree` | `color` |
| `building` | `size: [x, y, z]`, `color` |
| `ring` | pulsing impact mark, always faces the camera: `size`, `color` |
| `arrow` | points down at `at`: `color`, `scale` |
| `text` | floating 3D text: `text`, `size`, `color` |
| `burst` | explosion or splash: `size`, `color`, keys with `progress` 0 to 1 |

Attach a prop to a body part with `"on": "<name or who>.<joint>"`. Joints: head, chest, spine, hips and
shoulder, elbow, wrist, hip, knee, ankle with `_l` or `_r`. The character must come first in `objects`.

## Camera
Keys with `at`, `look` (the point it looks at), `lens` (20 wide, 35 normal, 60 close) and `shake` (0 to 1).
Low and wide feels dramatic. Leave the lower fifth of the frame free for captions.
