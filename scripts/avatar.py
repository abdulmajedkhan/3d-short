#!/usr/bin/env python3
"""Photo -> reusable 3D avatar.   avatar.py <photo> <name> [--top shirt|tee] [--color "#F1F0F5"]

Measures the face on this Mac (nothing is uploaded) and saves the character in ~/3d-characters/<name>/
(change the place with SHORT_CHARACTERS). Any story can then use it with "who": "<name>".
Re-running with a new photo keeps your edits in character.json."""
import argparse, json, math, os, shutil, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
BLENDER = os.environ.get('BLENDER') or shutil.which('blender') or '/Applications/Blender.app/Contents/MacOS/Blender'


LIBRARY = os.path.expanduser(os.environ.get('SHORT_CHARACTERS', '~/3d-characters'))


def scan(photo):
    """Landmarks in pixels, plus plain-language reasons why a photo will not work well."""
    if sys.platform != 'darwin':
        sys.exit('The built-in face reader needs macOS. On other systems write face-scan.json yourself, see docs/avatar.md.')
    r = subprocess.run(['swift', os.path.join(HERE, 'face_marks.swift'), photo], capture_output=True, text=True)
    if r.returncode:
        sys.exit(r.stderr.strip()[-400:])
    s = json.loads(r.stdout)
    if not s.get('marks'):
        sys.exit('No face found. Use a sharp front photo with the whole face visible.')
    m, notes = s['marks'], []
    (ax, ay), (bx, by) = m['pupil_r'][0], m['pupil_l'][0]
    gap = math.hypot(bx - ax, by - ay)
    nose = sum(p[0] for p in m['nose'][3:6]) / 3
    side = abs((nose - ax) / (bx - ax) - .5)
    if s['faces'] > 1:
        notes.append('More than one face: the largest was used.')
    if gap < 90:
        notes.append(f'The face is small ({gap:.0f} px between the eyes, 120+ is better).')
    if side > .1:
        notes.append('The head is turned. A straight front photo gives a better likeness.')
    if abs(math.degrees(math.atan2(by - ay, bx - ax))) > 12:
        notes.append('The head is tilted a lot.')
    return s, notes


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('photo')
    a.add_argument('name', help='short name, letters and digits')
    a.add_argument('--top', default='shirt', choices=['shirt', 'tee'])
    a.add_argument('--color', default='#F1F0F5')
    a.add_argument('--no-render', action='store_true')
    o = a.parse_args()
    if not o.name.replace('-', '').replace('_', '').isalnum():
        sys.exit('Use only letters, digits, - and _ in the name.')
    folder, photo = os.path.join(LIBRARY, o.name), os.path.abspath(o.photo)
    if not os.path.isfile(photo):
        sys.exit(f'No such photo: {photo}')
    os.makedirs(folder, exist_ok=True)
    s, notes = scan(photo)
    local = os.path.join(folder, 'face' + os.path.splitext(photo)[1].lower())
    if photo != local:
        shutil.copyfile(photo, local)
    json.dump(dict(s, photo=os.path.basename(local)), open(os.path.join(folder, 'face-scan.json'), 'w'))
    path = os.path.join(folder, 'character.json')
    who = json.load(open(path)) if os.path.exists(path) else {
        'head': 'real', 'top': o.top, 'sleeves': 'rolled' if o.top == 'shirt' else 'long',
        'colors': {'top': o.color, 'trousers': '#2C3444', 'shoes': '#3A2C26', 'sole': '#1E1714'}}
    who.setdefault('face', {})['scan'] = 'face-scan.json'
    json.dump(who, open(path, 'w'), indent=1)
    test = os.path.join(folder, 'build', 'test.json')
    os.makedirs(os.path.dirname(test), exist_ok=True)
    story = {'shots': [{
        'seconds': 4, 'set': 'studio', 'camera': [{'t': 0, 'at': [0, -2.6, 1.6], 'look': [0, 0, 1.45], 'lens': 62}],
        'objects': [{'type': 'character', 'who': o.name, 'mood': 'happy',
                     'keys': [{'t': 0, 'turn': 0}, {'t': 1}, {'t': 2, 'turn': 40}, {'t': 3, 'turn': -40, 'pose': 'shocked', 'mood': 'scared'}]}]}]}
    json.dump(story, open(test, 'w'))
    for n in notes:
        print('Note:', n)
    print('Saved', path)
    if not o.no_render:
        build = os.path.join(folder, 'build', 'avatar')
        r = subprocess.run([BLENDER, '-b', '--factory-startup', '--python-exit-code', '1', '-P', os.path.join(HERE, 'kit.py'), '--', test, '0', build, '60', '32', '0.5,2,3'], capture_output=True, text=True)
        if r.returncode:
            sys.exit((r.stdout + r.stderr)[-1500:])
        f = sorted(os.path.join(build, n) for n in os.listdir(build) if n.endswith('.png'))
        subprocess.run(['ffmpeg', '-v', 'error', '-y', *[x for p in f for x in ('-i', p)], '-filter_complex', f'hstack={len(f)}', os.path.join(folder, 'avatar.png')], check=True)
        print('Look at', os.path.join(folder, 'avatar.png'))


if __name__ == '__main__':
    main()
