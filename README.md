# 3d-short

A [Claude Code](https://claude.com/claude-code) skill that turns one idea into a vertical 3D explainer
short: script, shots, animation, voice timing, captions, final mp4.

![Sample frames](docs/sample.jpg)

These frames come from [examples/knees/story.json](examples/knees/story.json). The character, props and
x-ray skeleton are built by code in Blender: no downloaded assets, no Blender skills needed.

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
- A sample character with 12 poses, 6 moods, walk and run cycles, changeable colours and an x-ray mode
- 11 props and 4 sets
- Keyframes, camera moves and shake from a plain JSON file
- Word-timed captions, music ducking and loudness levelling
- Optional: the skill can also use a paid AI video service for a more realistic look

## Limits
Cartoon look only, simple hands, no lip sync, no cloth or liquid simulation.

## Credit
The fast "weird question" 3D format was popularised by Zack D. Films. This project is independent and
not affiliated with or endorsed by them. Make original stories, and don't copy other creators' videos or voices.

## License
[MIT](LICENSE)
