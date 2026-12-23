# 3d-short

A [Claude Code](https://claude.com/claude-code) skill that turns one idea into a vertical 3D explainer
short: script, shots, animation, voice timing, captions, final mp4. It can also turn **one photo into a
reusable 3D character** that walks, runs and acts in any story.

![Sample frames](docs/sample.jpg)

These frames come from [examples/knees/story.json](examples/knees/story.json). The character, props and
x-ray skeleton are built by code in Blender: no downloaded assets, no Blender skills needed.

![Realistic characters](docs/avatars.jpg)

These two people do not exist: they are the built-in face with different settings
([examples/avatars/story.json](examples/avatars/story.json)).

## Install
You need [Blender](https://www.blender.org) 5.x, ffmpeg, whisper.cpp and Python 3.9+.
Built and tested on macOS with Apple silicon and Blender 5.1; other systems are untested.

```bash
brew install --cask blender
```
```bash
brew install ffmpeg whisper-cpp
```
```bash
git clone https://github.com/abdulmajedkhan/3d-short.git ~/.claude/skills/3d-short
```

Captions need a whisper model (about 550 MB):

```bash
curl -L --create-dirs -o ~/.cache/whisper-cpp/ggml-large-v3-turbo-q5_0.bin https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-large-v3-turbo-q5_0.bin
```

Paths can be changed with the `BLENDER`, `WHISPER_MODEL` and `CAPTION_FONT` environment variables.

## Make a character from a photo
Use a photo of yourself, or of someone who agreed to it. macOS only for now.

```bash
python3 ~/.claude/skills/3d-short/scripts/avatar.py photo.jpg sara
```

The character is saved in `~/3d-characters/sara/`, outside this repository. The photo is read on your own
computer and is never uploaded. From then on any story can use it, free of charge:

```json
{"type": "character", "who": "sara", "pose": "hands_up", "mood": "happy"}
```

Outfits, fixes and good-photo tips: [docs/avatar.md](docs/avatar.md).

## Use
In Claude Code:

    /3d-short why do your ears pop on a plane?

Or without Claude: put a `story.json` and a `voice.mp3` in a folder, then

```bash
python3 ~/.claude/skills/3d-short/scripts/animate.py my-short
```
```bash
python3 ~/.claude/skills/3d-short/scripts/make_short.py my-short
```

`my-short/final.mp4` is the result. The format is described in
[reference/story-format.md](reference/story-format.md).

## What is inside
- Photo to 3D character: a modelled 3D design whose hair, brows, beard and proportions are measured from the photo; mouth that opens, blinking eyes, jointed fingers
- A saved-character library with outfits
- A sample cartoon character with 12 poses, 6 moods, walk and run cycles, changeable colours and an x-ray mode
- 11 props and 4 sets
- Keyframes, camera moves and shake from a plain JSON file
- Word-timed captions, music ducking and loudness levelling
- Optional: the skill can also use a paid AI video service for a more realistic look

## Limits
No lip sync, no cloth or liquid simulation. Characters from a photo: best with short to medium dark hair and a
plain background, no glasses, sides and ears are estimated, and photo reading needs macOS. They also render slower
than the cartoon character.

## Documentation
| File | For |
|---|---|
| [reference/story-format.md](reference/story-format.md) | writing `story.json`: every option |
| [docs/avatar.md](docs/avatar.md) | photo to character, reuse, outfits, troubleshooting |
| [docs/how-it-works.md](docs/how-it-works.md) | developers: files, methods, lessons learned, how to extend |
| [docs/mobile-app.md](docs/mobile-app.md) | plan for a photo-to-avatar mobile app |
| [SKILL.md](SKILL.md) | the instructions Claude Code follows |

## Credit
The fast "weird question" 3D format was popularised by Zack D. Films. This project is independent and
not affiliated with or endorsed by them. Make original stories, and don't copy other creators' videos or voices.

## License
[MIT](LICENSE)
