"""The Weapons tab's info sheets -> public/data/weapon-info.json (Raven, 2026-12: "The MHFU weapon tab has info tabs
for things like Shot Types, HH Songs"). The sheets follow the MHFU LookUp's; every number is read from the MHGU ROM.

Sharpness: the damage code's two rows of 7 floats, red .. purple: raw 0x161e37c, element 0x161e398 (used at 0x17443c
  and 0x177bc4).
Hit rows: rHitDataShell, a 16-byte header then 56-byte rows, copied into the hit by 0x168a2c: u16 +4 power, u32 +0x10
  element / status flags (ELEMENT below), u8 +0x18 its value, s8 +0x1d stun, u8 +0x23 exhaust. A shell's mode M is a pair
  of rFreeUseParam files: ..._hitM (int 0 = its hit row, int 1 = its explosion's) and ..._shM (behaviour).
Bow: shot type 1..20 (Rapid, Spread, Pierce, Heavy, Lv1-5 each) -> up to five arrow modes, rodata 0x1624c78, 5 bytes a type
  (0x29 = none). _sh int 2 = 2 marks a piercing arrow, which hits up to int 3 times.
Gunlance: modes 0..14 = Normal, Wide, Long x shell level 1..5 in the _hit file's ints 0..4; 9..11 = Wyvern's Fire. Fixed
  damage: the shell's setup (0x4756b0) multiplies the row's power by its own factors and Artillery, never by attack. Its
  factor for Long's Wyvern's Fire (mode 11; picked by shelling type at 0x11ad784) is float 0 of the shell's common file,
  1.2; Normal's and Wide's have none. How often Wyvern's Fire hits is not read.
Bowgun: ammo number -> bullet kind, rodata 0x16a6150 (u32, kind of ammo a = entry a - 1; ammo 0 = kind 0); kind = mode.
  _sh int 4 = behaviour, int 5 = its count: 8 pierces up to count times (0x46c764), 6 ricochets, count hits (0x46c638),
  9 a spray (Pellet S: count pellets; the code that makes them is not read, the counts are the known 3 / 4 / 5), 7 count
  bombs of kind 39 (0x46c674), 3 / 4 / 5 sticks and explodes (the _hit file's second row), 11 sticks, then a child shell
  that hits count times (CHILD; 0x46d038 .. 0x46d1e0, 0x46d93c), 0 one hit.
  Elemental ammo (kinds 15-19, 50-62; 0x470204): element = value x f(attack / 100), f(x) = 0.95 x up to x = 3, then
  2.85 + 0.78 (x - 3) up to 3.74, then 3.4272 + 0.55 (x - 3.74); when the ammo's record has its rapid fire bit:
  0.78 x, 2.34 + 0.45 (x - 3), 2.673 + 0.2 (x - 3.74). Capped at 400. Statuses and explosions do not use attack.
  Recoil and reload: table/bowgunShellData.bgsd, u16 mRecoil, u16 mReloadSpeed per ammo number.
Texts: the Hunter's Notes, eng/table/HN_WeaponControlsMsg_eng: 247 the arrow types, 263 the shell types, 647..650 the ammo
  that are not items (itemData has 'Program Data' for them); the other ammo have their item text.
Recoil: adjusted = mRecoil - (9 - the gun's code); under 9, 9-10 and 11 up are the three reactions. Reload: adjusted =
  mReloadSpeed - (code - 3); under 5 plays at x1.25, 5-7 at x1, 8 up at x0.75 (C:/MHGU-Extract/skills-ledger/notes/
  E-gunner.md). The codes' names are StartMenuMsg 284 + recoil code and 304 - reload code, as in build_weapons.py.
"""
import re
import struct
import sys

from build_weapons import SHELL, u16

sys.path.insert(0, 'C:/MHGU-RE/offline/decode/lib')
import mh                                             # noqa: E402

ARC = 'C:/MHGU-ROM/romfs/nativeNX/arc/'
RODATA = 0x13EF000
ELEMENT = {(0, 1): 'Sleep', (0, 2): 'Poison', (0, 4): 'Paralysis', (0, 8): 'Anesthesia', (0, 16): 'Fire', (0, 32): 'Water',
           (0, 64): 'Thunder', (0, 128): 'Dragon', (1, 2): 'Ice', (2, 2): 'Blast'}
CHILD = {31: 41, 42: 77, 68: 79, 69: 80}              # the sticking shots' child shells
BOMB = 39                                             # Clust S
ATTACK_SCALED = set(range(15, 20)) | set(range(50, 63))
RECOVER = (20, 21)                                    # the row's power is what they heal


def modes(arc, prefix):
    """(the hit rows, {mode: (hit ints, sh ints)}, the common file's floats) of a shell."""
    d, ents = mh.arc_entries(ARC + arc)
    fup, hit = mh.thash('rFreeUseParam'), mh.thash('rHitDataShell')
    files = {}
    for e in ents:
        name = e[0].split('\\')[-1].lower()
        if name.startswith(prefix) and e[1] in (fup, hit):
            files[name[len(prefix):].lstrip('_'), e[1] == hit] = mh.arc_extract(d, e)
    b = files['hitdata', True]
    rows = [b[16 + i * 56:72 + i * 56] for i in range((len(b) - 16) // 56)]

    def ints(b):
        assert b[:4] == b'FUP\0'
        return struct.unpack_from('<%di' % struct.unpack_from('<I', b, 8)[0], b, 20)
    out = {}
    for (name, is_hit), b in files.items():
        m = re.fullmatch(r'hit(\d{3})', name)
        if m and not is_hit:
            sh = files.get(('sh' + m[1], False))
            out[int(m[1])] = (ints(b), ints(sh) if sh else ())
    b = files['', False]
    n, f = struct.unpack_from('<2I', b, 8)
    return rows, out, struct.unpack_from('<%df' % f, b, 20 + 4 * n)


def plain(s):
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]*>', '', s)).strip()


def effects(r):
    """The row's element or status, stun and exhaust: [[name, value]]."""
    out = [[name, r[24]] for (byte, bit), name in ELEMENT.items() if r[16 + byte] & bit and r[24]]
    if r[29]:
        out.append(['Stun', r[29]])
    if r[35]:
        out.append(['Exhaust', r[35]])
    return out


def build(gmd, table_rows, write):
    ro = open('C:/MHGU-ROM/exefs/main.rodata', 'rb').read()
    menu = gmd('StartMenuMsg_eng.gmd')
    items = gmd('itemData_eng.gmd')

    def rd(a, fmt):
        return struct.unpack_from(fmt, ro, a - RODATA)

    sharp = [[round(v, 4) for v in rd(a, '<7f')] for a in (0x161e37c, 0x161e398)]

    # Bow
    hn = gmd('HN_WeaponControlsMsg_eng.gmd')

    def kinds(s):
        """'・Name: text' entries of a Hunter's Notes page."""
        return dict(re.findall(r'・(\w+): ([^・]+)', plain(s)))
    arrow_text, shell_text = kinds(hn[247]), kinds(hn[263])
    rows, mode, _ = modes('shell/pl/w10.arc', 'pl_w10_000')
    bow = []
    for i in range(20):
        name, lv = re.fullmatch(r'(\w+) Lv(\d)', menu[354 + i + 1] if i < 15 else menu[411 + i + 1]).groups()
        assert int(lv) == i % 5 + 1
        if lv == '1':
            bow.append({'name': name, 'desc': arrow_text[name].strip(), 'levels': []})
        powers = []
        for m in rd(0x1624c78 + 5 * (i + 1), '<5B'):
            if m < 0x29:
                hit, sh = mode[m]
                powers += [u16(rows[hit[0]], 4)] * (sh[3] if sh[2] == 2 and name == 'Pierce' else 1)
        bow[-1]['levels'].append(powers)

    # Gunlance
    rows, mode, factor = modes('shell/pl/w09.arc', 'pl_w09_000')

    def shell(m):
        return [[u16(rows[h], 4), rows[h][24]] for h in mode[m][0][:5]]
    shells = [{'name': n, 'desc': shell_text[n].strip(), 'levels': shell(i)} for i, n in enumerate(SHELL)]
    assert shell(9) == shell(10) == shell(11)
    fire = {'levels': shell(9), 'long': [[int(p * factor[0] + 1e-4), v] for p, v in shell(11)]}

    # Bowguns
    rows, mode, _ = modes('player/quest/wbc.arc', 'pl_w04_000')
    notes = {}
    for s in hn[647:651]:
        for name, text in re.findall(r'<COL 008000FF>([^<]+)</COL>: ([^\n<]+)', s):
            notes[name.replace('Affinity', 'Aff')] = text.strip()
    table = [struct.unpack_from('<2H', r, 0) for r in table_rows('bowgunShellData.bgsd', 4)]
    item_of = {}
    for i in range(80):
        it, a = rd(0x16218b4 + 4 * i, '<HH')
        if not it:
            break
        item_of.setdefault(a, it)
    ammo = {}
    for a in sorted(item_of):
        full, desc = items[2 * item_of[a]], items[2 * item_of[a] + 1]
        m = re.fullmatch(r'(.+?)(?: Lv(\d))?', full)
        kind = rd(0x16a6150 + 4 * (a - 1), '<I')[0] if a else 0
        hit, sh = mode[kind]
        row = rows[hit[0]] if hit[0] >= 0 else bytes(56)
        what, count = sh[4], sh[5]
        lv = {'power': u16(row, 4), 'recoil': table[a][0], 'reload': table[a][1], 'effects': effects(row)}
        if m[2]:
            lv['lv'] = int(m[2])
        if kind in RECOVER:
            lv['effects'] = [['Recovery', lv['power']]]
            lv['power'] = 0
        elif what in (6, 8) or what == 9 and sh[0] == 4:
            lv['hits'] = count
        elif what in (0, 3, 4, 5, 7, 11, 12) and hit[0] >= 0 and sh[1] != 254:
            lv['hits'] = 1                            # the rest: support shots, and sprays whose hits are not read
        if kind in ATTACK_SCALED:
            lv['attack'] = True
        burst = None
        if what in (3, 4, 5, 12) and hit[1] >= 0:
            burst = rows[hit[1]], 1
        elif what == 7:
            burst = rows[mode[BOMB][0][1]], count
        elif what == 11:
            child = mode[CHILD[kind]]
            burst = rows[child[0][0]], child[1][5]
        if burst:
            lv['burst'] = {'power': u16(burst[0], 4), 'hits': burst[1], 'effects': effects(burst[0])}
        if desc == 'Program Data':
            desc = notes.get(m[1]) or notes[full]
        e = ammo.setdefault(m[1], {'name': m[1], 'desc': plain(re.sub(r'\s*Capacity: \d+\s*$', '', desc)), 'levels': []})
        e['levels'].append(lv)
    for e in ammo.values():
        e['levels'].sort(key=lambda l: l.get('lv', 0))

    recoil = [[menu[284 + c], 9 - c] for c in range(3, 11)]
    reload_ = [[menu[304 - c], c - 3] for c in range(8, 0, -1)]
    write('weapon-info.json', {'sharpness': [{'raw': a, 'element': b} for a, b in zip(*sharp)], 'bow': bow,
                               'shells': shells, 'wyvernsFire': fire, 'ammo': list(ammo.values()), 'recoil': recoil, 'reload': reload_})
    print('  ammo', len(ammo), 'levels', sum(len(e['levels']) for e in ammo.values()))
