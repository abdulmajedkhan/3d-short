# Plan: photo-to-avatar mobile app

A plan only. Nothing here is built yet, and items marked *test first* are open questions.

**Goal:** a person takes a selfie and gets a 3D character they can turn, dress, pose and put in short videos.

## What carries over from this project
| Part | In an app |
|---|---|
| `face_marks.swift` | runs on iPhone almost as it is. Android needs another detector, such as MediaPipe Face Landmarker, and a table that maps its points to ours |
| `facefit.py` | plain maths; can be rewritten in Swift, Kotlin or TypeScript |
| `realhead.py` and `photohead.py` surface | plain maths plus one cleaned-up picture, which a phone can show as a normal texture; gives the same points for everyone, so expressions work for every face |
| `realbody.py` | build once in Blender, ship a few finished bodies and outfits |
| Hair strands | too heavy for phones: about 200,000 strands. Replace with flat textured strips ("hair cards") |
| `character.json` | the save format, and the link to video rendering |

## Two ways to build it
**A. Server makes the avatar.** The app sends the photo, a server runs Blender and returns a model file (GLB).
Quickest first version, since it reuses this code. Costs server time per avatar, and photos leave the phone.

**B. Phone makes the avatar.** Landmarks, fitting and the face surface run on the phone, with ready-made bodies and hair.
Private, instant and no server cost per avatar. More work up front.

**Recommendation:** use A to find out whether people want it, and move to B for the real product. Render full videos on
a server in both cases.

## Steps
1. **Export.** Save a character as GLB with skeleton and expressions. *Test first:* the face is coloured per point and must
   be baked to an image, and strand hair must become hair cards.
2. **Viewer.** Show that file on a phone: turn, zoom, change outfit, play a wave.
3. **Capture.** Live guide (face straight, enough light), consent screen, then one front photo. Later add left and
   right photos for a true profile.
4. **Variety.** At least 8 hair styles, glasses, body shapes, hijab and other head coverings, light and grey hair. Test with many
   skin tones, ages and genders before launch: today's code has been tried on very few faces.
5. **Edit.** Sliders for the values in `face`. Automatic results always need small fixes.
6. **Share.** Stickers and short clips first, full stories after.

## Must have
- A clear yes before a face is processed, and a way to delete everything
- "This is me, or I have permission" before each photo; no public figures and no children without a parent
- Photo kept only as long as needed, encrypted, never used for anything else
- Legal check before launch: face data has special rules in many places, and app stores have their own

## Measure
Time from photo to avatar, share of people who keep their avatar without editing, server cost per avatar, frames per second
on an older phone.
