---
name: 3d-short
description: Make a vertical 3D-animated "weird question" explainer short (the style popularised by Zack D. Films) from one idea - script, character sheet, storyboard, clips, voice, captions, final mp4. Also turns a photo into a reusable 3D character (avatar). Use when the user asks for a Zack D style short, a 3D explainer short or reel, a faceless 3D video, or a 3D avatar or character from a photo.
---

# 3D explainer short

Input: one idea ("hiding behind a car door in a shootout") and a length (default 15s).
Output: a 1080x1920, 30fps mp4 with voice and burned-in captions.

Borrow the format, not the identity: original character, script and voice. Never copy a specific
Zack D. Films video, use the name or logo in the video, or clone their narrator's voice.

## 1. Script
- About 2.5 words per second: 15s = 35-40 words, 30s = 70-80.
- Line 1 is the weird question or an impossible situation, under 2 seconds. No greeting.
- Then: what you expect -> what really happens inside -> the consequence -> a last-line twist.
- One concrete fact per sentence. Check every fact with a source before generating anything.
- Second person, present tense, short words.

## 2. Shot list
One shot per 2-3 seconds; 6 shots for 15s. Use this arc:
1. Hook: character already in trouble, low wide-angle camera
2. The threat or the cause
3. **X-ray / cutaway**: the object turns translucent blue, red glowing ring at the impact point
4. Close-up of the mechanism or of the character's reaction
5. The twist or the escalation
6. Payoff: big physical result, wide shot

Show the user the script and shot list, and wait for approval, before spending credits.

## 3. Look (put this in every prompt)
> Stylized semi-realistic 3D animation, game-cinematic character with slightly simplified features,
> clean uncluttered set, bright daylight, plain gradient sky, saturated colours, soft shadows,
> wide-angle lens, exaggerated physical motion, vertical 9:16, no text, no captions, no logos.

- Character: one bold plain garment colour (e.g. yellow hoodie), blue jeans, white shoes.
- Anatomy/mechanism shots: flat light-blue background, subject isolated, damage in glowing red.
- No gore: show injuries as clean bones or x-rays.

## 4. Make the clips - choose an engine
Default to B (free). Use A only when the user wants the realistic look and accepts the cost.

### Engine A: AI video (matches the look best, costs credits)
Uses the ElevenLabs connector (load its `creative_*` tools). Any other image-to-video service works
too: export the clips and continue at step 5.
1. `account_get_usage`: remaining = character_limit - character_count. Stop if it is not enough.
2. `creative_create_flow`; pass its flow_id to every later call.
3. Character sheet, one image: front, three-quarter, side, back, plus neutral and scared faces, grey background.
4. One storyboard still per shot, 9:16, with `connect_from` the character sheet. Look at every still
   and fix it now: images are far cheaper than video.
5. Price the video with `estimate_only: true`, tell the user the cost, wait for a yes.
6. Clips: `bytedance-seedance-v2.5-flash` for drafts, `bytedance-seedance-v2.5` for finals, 9:16, 720p.
   Minimum clip is 4s, so generate 4s and trim. Describe only the motion, one continuous action per
   clip, plus "maintain exact appearance from reference image".
   Never re-call a generation to retry: it charges again.

Prices seen 2026-12-23 (always re-estimate): image 190 credits; 15s of video 12.8k (flash 480p),
27.5k (flash 720p), 42k (full 720p).
Six separate 4s clips bill 24s, not 15s: about 44k (flash 720p) or 20k (flash 480p). Cheapest first
test: one 15s generation with the storyboard stills as references and the shots listed in order;
less control per shot, so check it for drift.

### Engine B: Blender (free, clean cartoon 3D look)
No Blender knowledge or downloaded assets needed: write `story.json`, the kit builds the character,
props, sets, x-ray skeleton, camera and animation.

    python3 ~/.claude/skills/3d-short/scripts/animate.py <project folder> --stills   # look at stills.png first
    python3 ~/.claude/skills/3d-short/scripts/animate.py <project folder>            # all clips + shots.txt
    python3 ~/.claude/skills/3d-short/scripts/animate.py <project folder> --shots 2  # redo one shot

Order that saves time: `--stills`, fix, `--draft` for motion, user's yes, then full size. Look at one full-size still
before the draft: washed-out skin or cut-off text does not show in the small pictures. Realistic characters take
several seconds per frame, so run long renders in the background and tell the user how long they take.

Read `reference/story-format.md` before writing a story, and start from `examples/knees/story.json`.
Record the voice first and set each shot's `seconds` from it. If something is missing (a prop, a
pose, a set), add it to `scripts/kit.py` as a reusable type, not as one-off code, so the kit grows.
Weak spots: cloth folds, liquids, long hair, lip sync. Use engine A for those.

#### Characters from a photo
    python3 ~/.claude/skills/3d-short/scripts/avatar.py <photo> <name>

Saves `~/3d-characters/<name>/` once; every story then uses `"who": "<name>"`. Check there first and reuse:
never rebuild a character that exists, and never spend AI credits on one. Read `docs/avatar.md` before
making or fixing an avatar, and `docs/how-it-works.md` before changing the code.
- Only photos of the user or of someone who agreed. Nothing is uploaded.
- Default is a modelled 3D character (`scripts/designhead.py`): measure shapes and colours from the photo, never paste the photo
  on the face. Use `"style": "photo"` only if the user asks for a photo-like face.
- Compare the result with the photo side by side at the same crop, name the differences, fix the biggest
  first. Show the user stills and get a yes before animating.
- Photos, `~/3d-characters` and measurements of real people never go into this repository. After changing
  code, check that no default value comes from a real person.

## 5. Voice
Fast, flat, matter-of-fact narrator. ElevenLabs `creative_generate_speech`, or the user's own
recording. `say -o voice.aiff` is good enough for timing tests only.
Credits: finish the whole video with the free voice first. Then tell the user the character count and cost, get a
yes, and generate the voice once, in one take. Never generate it again without asking.

For an excited voice: model `eleven_v4`, an energetic social media voice, direction tags such as `[excited]`, `[amazed]`,
`[relieved]` at the start of a line, capitals on the word to stress. Tags count as characters. With the ElevenLabs CLI,
`elevenlabs text-to-speech convert_with_timestamps ... --dry-run` checks the request for free; the real call returns
the audio and the time of every letter in one go. Save that answer to a file, build `words.json` from it, then set
each shot's `seconds` from the line starts. The CLI and the connector can be two different accounts: check the
credits of both (`elevenlabs user subscription get`). A real voice may be faster than the test voice, so time the
final shots only after it exists.

## 6. Assemble
Project folder:

    clips/        one mp4 per shot
    voice.mp3     (or .wav / .aiff / .m4a)
    script.txt    the exact spoken words; captions use them, whisper only gives the timing.
                  A word in CAPITALS makes its caption big and yellow: use it for 2-4 key words
    words.json    optional [[word, start, end], ...]: exact timings, used instead of whisper
    music.wav     optional, ducked under the voice
    sfx.wav       optional, full-length effects track
    shots.txt     one line per shot: <file> <start-in-clip> <seconds>

Run:

    python3 ~/.claude/skills/3d-short/scripts/make_short.py <project folder>

It transcribes the voice locally for word timing, renders 1-3 word captions in Blender, cuts the
clips, mixes the audio and writes `final.mp4`. Shot seconds should add up to the voice length; the
script warns if not. To fix a misheard word, edit `build/cues.json` and re-run with `--keep-cues`.

## 7. Check before showing it
Extract a frame per second and look at them: same character in every shot, no warped hands or text,
captions match the voice, first frame already interesting. Tell the user what is still weak.
Remind them to turn on YouTube's altered/synthetic content disclosure when the video looks realistic.
