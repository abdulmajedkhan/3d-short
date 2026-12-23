#!/usr/bin/env python3
"""story.json -> clips/01.mp4, 02.mp4 ... + shots.txt, using Blender (no Blender knowledge needed).
python3 animate.py <project folder> --stills         3 test pictures per shot -> stills.png
python3 animate.py <project folder> [--draft]        all clips (--draft: half size, faster)
python3 animate.py <project folder> --shots 2,4      only these shots"""
import concurrent.futures, glob, json, os, shutil, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
BLENDER = os.environ.get('BLENDER') or shutil.which('blender') or '/Applications/Blender.app/Contents/MacOS/Blender'


def run(*cmd):
    p = subprocess.run([str(c) for c in cmd], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if p.returncode:
        sys.exit(f'FAILED: {cmd[0]}\n{p.stdout[-2500:]}')


def main():
    args = sys.argv[1:]
    only = None
    if '--shots' in args:
        i = args.index('--shots')
        only = [int(x) - 1 for x in args[i + 1].split(',')]
        del args[i:i + 2]
    folder = [a for a in args if not a.startswith('--')]
    if len(folder) != 1:
        sys.exit(__doc__)
    P = os.path.abspath(folder[0])
    story = json.load(open(f'{P}/story.json'))
    shots = story['shots']
    todo = only or list(range(len(shots)))
    stills, draft = '--stills' in args, '--draft' in args
    percent, samples = (30, 16) if stills else (50, 12) if draft else (100, 24)
    os.makedirs(f'{P}/clips', exist_ok=True)

    def one(i):
        t0, secs = time.time(), shots[i]['seconds']
        out = f'{P}/build/{"stills" if stills else "frames"}/{i + 1:02d}'
        shutil.rmtree(out, ignore_errors=True)
        when = ','.join(f'{secs * x:.3f}' for x in (.08, .5, .92)) if stills else 'all'
        run(BLENDER, '-b', '--factory-startup', '--python-exit-code', 1, '-P', f'{HERE}/kit.py', '--', f'{P}/story.json', i, out, percent, samples, when)
        if not stills:
            run('ffmpeg', '-v', 'error', '-y', '-framerate', 30, '-i', f'{out}/%04d.png', '-c:v', 'libx264', '-crf', 14, '-pix_fmt', 'yuv420p', f'{P}/clips/{i + 1:02d}.mp4')
            shutil.rmtree(out)
        print(f'shot {i + 1}: {time.time() - t0:.0f}s', flush=True)

    with concurrent.futures.ThreadPoolExecutor(2) as pool:  # two Blenders share the GPU well; more do not help
        list(pool.map(one, todo))

    if stills:
        tmp = f'{P}/build/stills/all'
        shutil.rmtree(tmp, ignore_errors=True)
        os.makedirs(tmp)
        files = [f for i in todo for f in sorted(glob.glob(f'{P}/build/stills/{i + 1:02d}/*.png'))]
        for n, f in enumerate(files):
            shutil.copy(f, f'{tmp}/{n:03d}.png')
        cols = 6 if len(files) > 3 else 3
        run('ffmpeg', '-v', 'error', '-y', '-i', f'{tmp}/%03d.png', '-vf', f'tile={cols}x{-(-len(files) // cols)}', '-frames:v', 1, f'{P}/stills.png')
        print(f'{P}/stills.png')
    else:
        with open(f'{P}/shots.txt', 'w') as f:
            f.writelines(f'{i + 1:02d}.mp4 0 {s["seconds"]}\n' for i, s in enumerate(shots))
        print(f'{P}/clips ({sum(s["seconds"] for s in shots):.1f}s in total)')


main()
