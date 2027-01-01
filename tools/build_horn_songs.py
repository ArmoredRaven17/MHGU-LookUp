"""The Hunting Horn's songs -> public/data/horn-songs.json (Raven, 2026-11-21: songs per horn and a full song list,
"Follow how the MHFU LookUP app handled it"; "color code the notes"; a horn plays a song when "Every note in its set").

Read from the ROM (the Armor Viewer's C:/MHGU-Extract/add-horn-songs.py traced the same files):
- songs: table/fueMusicScData.fms, n x 5 bytes after the 8-byte header: cFueMusicScBase mTone[0..3] + mMusicInfType.
  The class matches mTone[0] against the newest note played (0x11c63bc), so the play order is mTone[count-1] .. mTone[0].
- names: eng/table/fueMusicInfData_eng.gmd, three strings per song effect (mMusicInfType): name, effect, and the
  effect when the song is played again (shown as 'Encore', the MHFU LookUp's word). '@' = an unused effect.
- note names: build_weapons.NOTE (the Armor Viewer's colour names for the note numbers 1..8).
- note colours: the effect manager's colour slot 1 (loc/arc/resident.arc effect/pec/pec_001), note n = entry n - 1
  (0x11c7b94 ...), decoded by the Armor Viewer into docs/weapons/w12-songs.json `noteColours` (u32, bytes R G B A).
- note icons (Raven, 2026-11-21: "we would want the note icons in place of words"): the game's one note glyph, the
  quaver in the common icon sheet eng/GUI/99_texture/HD_cmn_icon_GSM_NOMIP at x 484..497, y 710..737 (in the 32-pixel
  cell (15, 22) the Collection Tracker's scripts/extract-note-icons.py found), tinted with each note's colour the way
  the item icons are (texel x colour, build_icons.tint) -> public/icons/note/<note>.png.
- durations (Raven, 2027-01-01: "Decode the durations"): table/fueMusicInfData.fmi, per song effect mFirst / mRepeat /
  mFirstSkill / mRepeatSkill (u16, 1/60 s). Applied at 0x2af7c4 through 0x2af308 / 0x2af5c0: the first play sets the
  effect's timer ([player+0x29fc + 4 x slot]) to mFirst; playing it again while it runs adds mRepeat to what is left, never
  past the full first time ([player+0x2a70 + 4 x slot]). The Skill pair is used instead when the player has Horn Maestro or
  Flying Pub Soul (0x11c6914, 0x11c6928). The timers count down by the frame's time in 1/60 s (0x29d924 -> 0x539d5c).
  `times` is [first, repeat, first with the skill, repeat with the skill] in seconds, left out for an instant effect.
- Finale (42) adds its time to every song effect still running, up to each one's full time (0x2b0898): `extends`.
- two effects are two others in one (COMBINED): the code times them by those effects' records and shows those effects' texts
  (0x2b01e0: 1 and 3; 0x2b03d4: 25 and 9), while their own are zeros and "Test A44". Their `times` has both, in order.
`python tools/build_horn_songs.py` compares the durations with mhgu.db (community data: a check, never a source).
"""
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_weapons import NOTE                   # noqa: E402

SONGS_AV = 'C:/Coding Repos/mhgu-armor-viewer/docs/weapons/w12-songs.json'


COMBINED = {44: (1, 3), 50: (25, 9)}     # Att. & Def. Boost (S); Hearing (S) + Wind Res.
FINALE = 42

NOTE_GLYPH = (478, 708, 510, 740)        # the glyph is x 484..497, y 710..737


def note_slug(name):
    return name.lower().replace(' ', '-')


def seconds(rows):
    """{song effect: [first, repeat, first with the skill, repeat with the skill]}, without the instant ones."""
    out = {}
    for i, r in enumerate(rows('fueMusicInfData.fmi', 12)):
        e, *frames = struct.unpack('<I4H', bytes(r))
        assert e == i and not any(f % 60 for f in frames), (i, e, frames)
        if any(frames):
            out[e] = [f // 60 for f in frames]
    return out


def build(gmd, rows, write, out_root):
    names = gmd('fueMusicInfData_eng.gmd')
    av = json.load(open(SONGS_AV, encoding='utf8'))['noteColours']
    # '%08x' of the stored u32 reads A B G R
    colour = {NOTE[n]: '#%s%s%s' % (av[n - 1][6:8], av[n - 1][4:6], av[n - 1][2:4]) for n in range(1, 9)}
    time = seconds(rows)
    songs = []
    for r in rows('fueMusicScData.fms', 5):
        tones = [b for b in r[:4] if b]
        e = r[4]
        if names[3 * e] == '@':
            continue
        parts = COMBINED.get(e, (e,))
        song = {'notes': [NOTE[t] for t in tones[::-1]], 'name': names[3 * e],
                'effect': ' + '.join(names[3 * p + 1] for p in parts), 'encore': ' + '.join(names[3 * p + 2] for p in parts)}
        if all(p in time for p in parts):
            song['times'] = [time[p] for p in parts]
        if e == FINALE:
            song['extends'] = True
        songs.append(song)
    # the note icons
    import tempfile
    import build_icons
    with tempfile.TemporaryDirectory() as tmp:
        glyph = build_icons.sheet(tmp).convert('RGBA').crop(NOTE_GLYPH)
    os.makedirs(os.path.join(out_root, 'icons', 'note'), exist_ok=True)
    for name, hexc in colour.items():
        v = int(hexc[1:3], 16) | int(hexc[3:5], 16) << 8 | int(hexc[5:7], 16) << 16
        build_icons.tint(glyph, v).save(os.path.join(out_root, 'icons', 'note', note_slug(name) + '.png'))
    write('horn-songs.json', {'colours': colour, 'songs': songs})
    print('  horn songs', len(songs))


def check():
    """The built times against the community's, song by song."""
    import sqlite3
    here = os.path.dirname(os.path.abspath(__file__))
    songs = json.load(open(os.path.join(here, '..', 'public', 'data', 'horn-songs.json'), encoding='utf8'))['songs']
    db = sqlite3.connect('C:/Coding Repos/mhgu-collection-tracker/data-src/mhgu.db')
    theirs = dict((n, (d, x)) for n, d, x in db.execute('select name, duration, extension from horn_melodies'))
    ok = 0
    for s in {s['name']: s for s in songs}.values():
        a, b, c, d = s.get('times', [[0] * 4])[0]
        if theirs.get(s['name']) == ('%d (%d)' % (a, c), '%d (%d)' % (b, d)):
            ok += 1
        else:
            print(' ', s['name'], s.get('times'), 'mhgu.db', theirs.get(s['name']))
    print(ok, 'songs match mhgu.db')


if __name__ == '__main__':
    check()
