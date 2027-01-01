"""What the Monsters tab shows from a monster's own tune file: enrage multipliers, ailment tolerances, trap times.
Called by build_data.py monsters().

Both files are read by running the game's own loaders (C:/MHGU-Extract/quest-stats-research/tune_emu.py): the dttune
(0x57684, object +0x64 = tune) and the dtbase (0x53800). Times are frames of 1/60 s. Code read:

- rage     tune+0x28: {s16 anger to enrage, s16 frames, f32 speed, f32 attack, f32 damage taken}. 0xc046c multiplies the
           quest's attack and damage-taken factors by the last two while enraged (P+0x518 == 1). Bloodbath Diablos's row
           is 1 / 1 / 1, so it says nothing and is left out. Zinogre's own version (0xeec8cc) only adds the Thunderlord's
           charged state, which is not this.
- ailments tune+0x34..0x54, a block each: {s16 initial, frames between decays, decay, duration, increase, max, +0xc, +0xe}.
           Decay 0xa3aa4 / 0xa3b20. Poison 0xa25a8: +0xc damage every +0xe frames until the duration ends. Blast 0xaab98:
           +0xc damage at once. These are the monster's own values; a quest scales them (build_quests.py).
- traps    tune+0x58: lists of three s16 frames {normal, enraged, exhausted}, [0] the pitfall, [2] the shock trap, picked by
           0xc0598 (called with 0 for the pitfall's action 0x60 and 1 for the shock trap's 0x6e). Whether a trap works at
           all is the dtbase's flag word +0x6c: 0x20 pitfall, 0x40 shock trap (0x819ac: the trap's own test). A list can hold
           times for a monster the flags rule out (Fatalis), so the flags decide.
           A later trap holds for less: pitfall -600 frames each, never under 480; shock trap -300, never under 300.
           Zinogre and the Thunderlord get no shock trap row: what their charged state does to one is NOT READ.
Not built: flash bomb (times are [1], flag 4) and sonic bomb (flag 0x10), because about 20 classes switch those flags with
the monster's state in their own code, which has not been read.

`python tools/build_monster_stats.py` compares everything with mhgu.db (community data: a check, never a source).
"""
import json, os, struct, sys

STATS_DIR = 'C:/MHGU-Extract/quest-stats-research/'
TAIL = ('poison', 'blast')
PITFALL, SHOCK = 0x20, 0x40
SHOCK_UNREAD = {'em057_00', 'em057_04'}


def _loaders(em, tune_row):
    """(the tune, the flag word) of one monster, loaded as the game loads them."""
    import monster_tune, tune_emu
    found = []
    for name, loader in ((tune_row['dttune'], 0x57684), (tune_row['dttune'].replace('dt_tune', 'dt_base').replace('dttune', 'dtbase'), 0x53800)):
        path = os.path.join(monster_tune.WORK, name.split('\\')[-1] + '.tmp')
        with open(path, 'wb') as f:
            f.write(monster_tune.dtt_bytes(em, name))
        found.append(tune_emu.Loader(path, loader))
        os.remove(path)
    tune, base = found
    return tune, base.u32(base.obj + 0x6c)


def seconds(frames):
    return float('%.4g' % (frames / 60))


def _whole(x):
    return int(x) if x == int(x) else x


def _ailment(label, kind, b):
    """[label, initial, increase, max, seconds it lasts, damage, [amount, every n seconds] lost]"""
    damage = b['word_c'] * (b['duration'] // b['word_e'] if b['word_e'] else 1) if kind in TAIL else 0
    decay = [b['decay_amount'], _whole(seconds(b['decay_interval']))] if b['decay_amount'] else None
    return [label, b['initial'], b['increase'], b['max'], _whole(seconds(b['duration'])) or None, damage or None, decay]


def build(status):
    """{em: {'rage', 'ailments', 'traps'}}; `status` is build_quests.STATUS, the ailments' order and labels."""
    sys.path.insert(0, STATS_DIR)
    import monster_tune
    tunes = json.load(open(STATS_DIR + 'work/monster_tune.json', encoding='utf8'))
    out = {}
    for em, row in tunes.items():
        tune, flags = _loaders(em, row)
        t, e = tune.obj + 0x64, {}
        at = lambda p, fmt: struct.unpack('<' + fmt, tune.rd(p, struct.calcsize('<' + fmt)))
        if p := tune.u32(t + 0x28):
            _anger, _frames, _speed, attack, taken = at(p, '2h3f')
            if (_speed, attack, taken) != (1, 1, 1):
                e['rage'] = {'atk': float('%.4g' % attack), 'def': float('%.4g' % taken)}
        e['ailments'] = [_ailment(label, k, row['blocks'][k]) for k, label in status if row['blocks'][k]]
        lists, traps = tune.u32(t + 0x58), []
        for item, i, flag in (('Pitfall Trap', 0, PITFALL), ('Shock Trap', 2, SHOCK)):
            if flag == SHOCK and em in SHOCK_UNREAD:
                continue
            p = tune.u32(lists + 4 * i) if lists else 0
            works = flags & flag
            assert p or not works, (em, item, 'works but has no times')
            traps.append([item, [_whole(seconds(x)) for x in at(p, '3h')] if works else None])
        e['traps'] = traps
        out[em] = e
    return out


def check():
    import sqlite3, build_quests
    db = sqlite3.connect('C:/Coding Repos/mhgu-collection-tracker/data-src/mhgu.db')
    names = {m['id']: m['name'] for m in json.load(open(os.path.join(os.path.dirname(__file__), '../public/data/monsters.json'), encoding='utf8'))['monsters']}
    ok, bad = 0, []
    for em, e in build(build_quests.STATUS).items():
        row = db.execute('select _id from monsters where name = ?', (names.get(em),)).fetchone()
        if not row:
            continue
        theirs = {r[0]: r[1:] for r in db.execute('select status, initial, increase, max, duration, damage from monster_status where monster_id = ?', row)}
        short = {'Stun': 'KO', 'Paralysis': 'Para'}
        for label, *v in e['ailments']:
            mine, want = tuple(x or 0 for x in v[:5]), theirs.get(short.get(label, label))
            if mine == want: ok += 1
            else: bad.append((names[em], label, mine, want))
        for col, item in (('pitfall_trap', 'Pitfall Trap'), ('shock_trap', 'Shock Trap')):
            want = max(r[0] for r in db.execute(f'select {col} from monster_weakness where monster_id = ?', row))
            for name, times in e['traps']:
                if name == item:
                    if bool(times) == bool(want): ok += 1
                    else: bad.append((names[em], item, times, want))
    print(ok, 'match mhgu.db;', len(bad), 'differ')
    for b in bad:
        print('  ', *b)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf8')
    check()
