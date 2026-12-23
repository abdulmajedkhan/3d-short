# Photo to 3D character

```bash
python3 ~/.claude/skills/3d-short/scripts/avatar.py photo.jpg sara --top shirt --color "#F1F0F5"
```

Use your own photo, or one from a person who agreed. Everything runs on your computer.

It writes `~/3d-characters/sara/`:

| File | What it is |
|---|---|
| `character.json` | the character: edit this |
| `face-scan.json` | face landmarks in photo pixels |
| `face.jpg` | a copy of the photo, used for measuring |
| `avatar.png` | three test pictures |

Treat this folder as private: it holds a real person's face. Never commit it.

## A good photo
- Straight to the camera, head level, eyes open, mouth closed
- At least 120 pixels between the eyes; sharp; soft light from the front
- No glasses or cap, hair off the eyebrows
- A plain, one-colour background that is clearly lighter than the hair or a different colour: the outline of the hair is read from it
- The whole head with a little space above the hair

The tool prints a note when the head is turned or tilted, or the face is small.

## Reuse
```json
{"type": "character", "who": "sara", "at": [0, 0, 0], "turn": 20, "pose": "think", "mood": "curious"}
```
All poses, moods, walking, running, props and sets in [story-format.md](../reference/story-format.md) work.
Add `"xray": true` for the see-through version. Rendering is free: no AI credits.

Outfits go in `character.json`:
```json
"outfits": {
  "office": {"top": "shirt", "sleeves": "long", "colors": {"top": "#27457A", "trousers": "#C9B79A"}},
  "home": {"top": "tee", "sleeves": "long", "colors": {"top": "#5B4650", "shoes": "#F2F2F2"}}
}
```
and in a story: `"sara_work": {"saved": "sara", "outfit": "office"}`.

## Fixing the likeness
Put values in `face` inside `character.json`. They win over the scan. Lengths are metres.

| Looks wrong | Change |
|---|---|
| Nose too flat from the side | `nose_out` (how far it sticks out) |
| Eyebrows too thin or thick | `brow_full` (1 = as measured) |
| Hair too shiny or dull | `hair_gloss` (0 to 0.5) |
| You want the real photo on the face | `"style": "photo"`, tuned with `glow` and `light` |
| Beard appears or is missing | `beard`: 0 or 1 |
| Skin or hair colour | `skin` and `hair` inside `colors` |

## Known limits
- Short to medium dark hair works best. Long, light or grey hair and bald heads are not handled well yet.
- Busy backgrounds can spoil the outline of the hair.
- Beard and brows are found by darkness, so they need to be clearly darker than the skin.
- One front photo cannot show the sides: ears, side hair and the depth of the nose are estimated.
- The face is modelled evenly on both sides; moles, scars and small differences between left and right are left out.
- Landmark reading uses Apple's Vision, so it needs macOS. Elsewhere, produce `face-scan.json` with another
  landmark detector: `size`, `photo` and `marks`, with point order as in `scripts/face_marks.swift`
  (`_r` = the person's right side). This route is untested.
