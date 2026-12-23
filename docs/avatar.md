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
| `face.jpg` | a copy of the photo, used as the skin |
| `avatar.png` | three test pictures |

Treat this folder as private: it holds a real person's face. Never commit it.

## A good photo
- Straight to the camera, head level, eyes open, mouth closed
- At least 120 pixels between the eyes; sharp; soft light from the front
- No glasses or cap, hair off the eyebrows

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
| Nose too wide / flat | `nose_width`, `nose_out` (how far it sticks out) |
| Eyes too open or narrow | `eye_open`, `eye_width` |
| Mouth | `mouth_width`, `smile` (0 to 1) |
| Beard appears or is missing | `beard`: 0 or 1 |
| Hair too flat or tall | `volume`, `top_length`, `hairline` (height above the pupils) |
| Face too wide or narrow | `rings` in `scripts/realhead.py` explains the outline |
| Skin or hair colour | `skin` and `hair` inside `colors` |

## Known limits
- One hair style. Long, very curly, grey or light hair and bald heads are not handled well.
- Beard and brows are found by darkness, so they need to be clearly darker than the skin.
- The photo covers the front; the sides are painted to match and the profile of the nose is a guess.
- Light in the photo is evened out left to right, but strong shadows still show.
- Landmark reading uses Apple's Vision, so it needs macOS. Elsewhere, produce `face-scan.json` with another
  landmark detector: `size`, `photo` and `marks`, with point order as in `scripts/face_marks.swift`
  (`_r` = the person's right side). This route is untested.
