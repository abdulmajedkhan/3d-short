#!/usr/bin/env python3
"""Clips + voice -> captioned vertical short. See SKILL.md, step 6.
python3 make_short.py <project folder> [--keep-cues]"""
import difflib, glob, json, os, re, shutil, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
BLENDER = os.environ.get('BLENDER') or shutil.which('blender') or '/Applications/Blender.app/Contents/MacOS/Blender'
MODEL = os.environ.get('WHISPER_MODEL') or os.path.expanduser('~/.cache/whisper-cpp/ggml-large-v3-turbo-q5_0.bin')


def run(*cmd):
    p = subprocess.run([str(c) for c in cmd], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if p.returncode:
        sys.exit(f'FAILED: {cmd[0]}\n{p.stdout[-2500:]}')
    return p.stdout


def ff(*a):
    run('ffmpeg', '-v', 'error', '-y', *a)


def length(path):
    return float(run('ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', path))


def use_script(heard, script):
    """Keep whisper's timing but show the words of the script: right spelling, and captions end where sentences end."""
    plain = lambda w: re.sub(r'\W', '', w.lower())
    words, out = script.split(), []
    match = difflib.SequenceMatcher(None, [plain(h[0]) for h in heard], [plain(w) for w in words], autojunk=False)
    if match.ratio() < .5:
        print('WARNING: script.txt does not match the voice; captions use what was heard')
        return heard
    for kind, a, b, c, d in match.get_opcodes():
        if kind == 'equal':
            out += [(w, h[1], h[2]) for w, h in zip(words[c:d], heard[a:b])]
        elif d > c:  # "seventy" heard as "70": share the time between the words
            start = heard[a][1] if b > a else heard[a - 1][2] if a else 0
            end = heard[b - 1][2] if b > a else heard[a][1] if a < len(heard) else start + .3 * (d - c)
            step = (end - start) / (d - c)
            out += [(w, start + i * step, start + (i + 1) * step) for i, w in enumerate(words[c:d])]
    return out


def listen(voice, build):
    ff('-i', voice, '-ar', 16000, '-ac', 1, f'{build}/voice16k.wav')
    run('whisper-cli', '-m', MODEL, '-f', f'{build}/voice16k.wav', '-l', 'auto', '-ml', 1, '-sow', '-oj', '-of', f'{build}/words')
    heard = [(s['text'].strip(), s['offsets']['from'] / 1000, s['offsets']['to'] / 1000) for s in json.load(open(f'{build}/words.json'))['transcription']]
    return [h for h in heard if h[0] and h[0][0] not in '[(']


def make_cues(voice, build, script=None):
    """Group word timings into captions of 1-3 words. words.json in the project ([[word, start, end], ...]) wins over whisper."""
    exact = os.path.join(os.path.dirname(build), 'words.json')
    heard = json.load(open(exact)) if os.path.exists(exact) else listen(voice, build)
    cues = []
    for w, a, b in use_script(heard, script) if script and not os.path.exists(exact) else heard:
        c = cues[-1] if cues else None
        if (c and len(c['text'].split()) < 3 and len(c['text']) + len(w) < 18
                and c['text'][-1] not in '.,?!:;' and a - c['end'] < .35):
            c['text'] += ' ' + w
            c['end'] = b
        else:
            cues.append({'text': w, 'start': a, 'end': b})
    for c, n in zip(cues, cues[1:]):  # no flicker in short pauses
        if n['start'] - c['end'] < .35:
            c['end'] = n['start']
    json.dump(cues, open(f'{build}/cues.json', 'w'), indent=1, ensure_ascii=False)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    if len(args) != 1:
        sys.exit(__doc__)
    for tool in ('ffmpeg', 'ffprobe', 'whisper-cli', BLENDER):
        if not shutil.which(tool):
            sys.exit(f'Missing: {tool} (see "Install" in README.md)')
    if not os.path.exists(MODEL):
        sys.exit(f'Missing whisper model: {MODEL} (see "Install" in README.md)')
    P = os.path.abspath(args[0])
    B = f'{P}/build'
    os.makedirs(B, exist_ok=True)
    voice = next((f'{P}/voice.{e}' for e in ('wav', 'mp3', 'aiff', 'm4a') if os.path.exists(f'{P}/voice.{e}')), None)
    if not voice:
        sys.exit('No voice.wav/mp3/aiff/m4a in the project folder')
    total = length(voice) + .4

    shots = [l.rsplit(None, 2) for l in open(f'{P}/shots.txt') if l.strip() and l[0] != '#']
    planned = sum(float(s[2]) for s in shots)
    if abs(planned - total) > .5:
        print(f'WARNING: shots add up to {planned:.1f}s, voice needs {total:.1f}s (last frame is held or cut)')
    with open(f'{B}/clips.txt', 'w') as f:
        for i, (name, start, secs) in enumerate(shots):
            src = f'{P}/clips/{name}'
            if length(src) < float(start) + float(secs) - .05:
                sys.exit(f'{name} is too short for {start}+{secs}s')
            ff('-ss', start, '-t', secs, '-i', src, '-an', '-vf',
               'scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30,setsar=1',
               '-c:v', 'libx264', '-crf', 16, '-pix_fmt', 'yuv420p', f'{B}/shot{i:02d}.mp4')
            f.write(f"file 'shot{i:02d}.mp4'\n")

    if '--keep-cues' not in sys.argv:
        make_cues(voice, B, open(f'{P}/script.txt').read() if os.path.exists(f'{P}/script.txt') else None)
    cues = json.load(open(f'{B}/cues.json'))
    shutil.rmtree(f'{B}/cap', ignore_errors=True)
    run(BLENDER, '-b', '--factory-startup', '--python-exit-code', 1, '-P', f'{HERE}/captions.py', '--', f'{B}/cues.json', f'{B}/cap')
    if len(glob.glob(f'{B}/cap/*.png')) != len(cues) + 1:
        sys.exit('Caption render is incomplete')

    with open(f'{B}/caps.txt', 'w') as f:
        t = 0
        for i, c in enumerate(cues, 1):
            if c['start'] - t > .01:
                f.write(f"file 'cap/0000.png'\nduration {c['start'] - t:.3f}\n")
                t = c['start']
            f.write(f"file 'cap/{i:04d}.png'\nduration {max(c['end'] - t, .04):.3f}\n")
            t = max(c['end'], t + .04)
        f.write(f"file 'cap/0000.png'\nduration {max(total - t, .1):.3f}\nfile 'cap/0000.png'\n")

    inputs = ['-f', 'concat', '-i', f'{B}/clips.txt', '-f', 'concat', '-i', f'{B}/caps.txt', '-i', voice]
    fc = (f'[0:v]tpad=stop_mode=clone:stop_duration={total:.2f}[v0];[1:v]fps=30,format=rgba[c];'
          '[v0][c]overlay=eof_action=pass,format=yuv420p[v];'
          '[2:a]aresample=48000,aformat=channel_layouts=stereo,apad')
    mix, n = '[vo]', 3
    if os.path.exists(f'{P}/music.wav'):
        inputs += ['-stream_loop', -1, '-i', f'{P}/music.wav']
        fc += f',asplit[vo][key];[{n}:a]aresample=48000,aformat=channel_layouts=stereo,volume=0.25[m];[m][key]sidechaincompress=threshold=0.03:ratio=6:release=300[mu]'
        mix += '[mu]'
        n += 1
    else:
        fc += '[vo]'
    if os.path.exists(f'{P}/sfx.wav'):
        inputs += ['-i', f'{P}/sfx.wav']
        fc += f';[{n}:a]aresample=48000,aformat=channel_layouts=stereo,volume=0.6,apad[fx]'
        mix += '[fx]'
    fc += f';{mix}amix=inputs={mix.count("[")}:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[a]'
    ff(*inputs, '-filter_complex', fc, '-map', '[v]', '-map', '[a]', '-t', f'{total:.2f}',
       '-c:v', 'libx264', '-crf', 18, '-preset', 'medium', '-c:a', 'aac', '-b:a', '192k', '-movflags', '+faststart', f'{P}/final.mp4')
    print(f'{P}/final.mp4  {length(P + "/final.mp4"):.1f}s  {len(shots)} shots  {len(cues)} captions')


main()
