"""Quests, read from the ROM: public/data/quests.json. Called by build_data.py.

Every quest is one packed cQuestData (loc/quest/questData/questData_NNNNNNN.ext), read by the reader the Monster
Viewer work wrote from cQuestData's own property registration (C:/MHGU-RE/offline/decode/lib/questdata.py: field names
mQuestLv, mMonsterLv, mMapNo, mContract, ... and the five boss slots, mEmType's variant in the high byte).
The quests listed are the ones the quest boards list (rQuestGroup, quest/quest_group in loc/arc/village/
common.arc: [u32 quest, u8 attribute 1, u8 attribute 2, u8 mTitleVer]) whose own title is not a placeholder (and,
here, whose main objective is not one either: PLACEHOLDER_TEXT):
1,468 (1,479 less the 11 placeholder slots below). Each quest's text is eng/quest/questData/questData_NNNNNNN_eng.gmd: title, client, description, other
monsters, main objective, failure, subquest.

Columns LOCATED against the Quest Randomizer's QuestData.json (Kiranico-scraped: a check, never a source),
joined by title and type -- `python tools/check_quests.py` re-runs every count:
  category = the quest number's band (number // 10000): 0, 10 Village; 1, 11 Hub; 2, 12, 102, 112 Arena;
             4 Special Permit; 101, 111 Event; 3, 13 Training (not in the Randomizer)
  stars    = mQuestLv: 1..10 = 1..10 stars, 11..14 = G1..G4 stars, 101..116 = Special Permit level 1..16
  rank     = mMonsterLv: 0 Village Low, 1 Low, 3 High, 5 G (named by cOtQuestExpBias); a Village 10-star quest
             at G is the Randomizer's "10-star Advanced"
  locale   = mMapNo -> eng/GUI/06_msg/questMessage_eng.gmd's locale strings (4..28, 114..119; maps 101..104 are
             the night versions, "(N)")
  key      = quest group attribute 1 in 1..24 (the fit; what the byte means is not read)
  objective= the quest text's main objective, as written
Requirements: mEntryType_1 / _2 -> questMessage_eng.gmd string 48 + code (0 "None", "HR n and up", "... only",
  48 "Two players max").
Main monsters: every boss slot's mEmType (the quest's large monsters, targets and the others), named as the
  Monsters tab names them; the Randomizer's targets are among them in every joined quest.
Main target (`target`, the list's icon; Raven, 2026-11-14: "an icon for the main target"): mIsClearParam_1 with
  mClearID_1, LOCATED against the objective text over the 1,479 quests: 1 hunt/slay, 2 capture, 4 slay a total of
  (mClearID_2 the second monster), 8 wound/break -- mClearID_1 a monster key (em + variant << 8, + 0x1000 small,
  every one of them a Monsters tab id); 5 deliver item mClearID_1; 7 survive or deliver a Paw Pass Ticket; 3 hunt all
  large monsters (no one target: the first boss slot's monster is used); 6 earn Wycademy Points (no target).
Rewards: the quest's link file (loc/quest/questLink/questLink_NNNNNNN.qdl) names five rRem tables, in the order of
  mhgu.db's reward slots A, B, C, D, Sub (rem_000000 = none); each is in loc/arc/quest/qNNNNNNN.arc: f32 1.0, u32 1,
  then one cRemData (its own field names, registered at 0x37d01c): +8 eight pairs [u8 mFlag, u8 mFlagNum], +0x18 up to
  32 rows [u16 mItemId, u8 mNum, u8 mRate]. Each pair with a flag is a LIST of mFlagNum rows, one 0xff row after each
  (0x37bbfc). `items` is the first list, `more` the others; both with their `flag`:
  - 1 (A, B, Sub): the first pick is always the list's first item, the rest are rolled (0x381818: a roll of 0 for pick
    0) -- `guaranteed`. The subquest's own code (0x382480) rolls every pick, so it gets none.
  - 2 (A, B, Sub): every pick is rolled.  4 (A, Sub): another list, for sQuest state 0x52 = 1 or 2 (0x3a524c).
  - 3 (C, D): the list is one reward, always (0x381c14). So several 3s are several rewards.
  - 5, 6..15, 16..24, 25..35, 36, 37, 38..47, 48 (C, D): only under a condition (0x381cc8's table): a count against a
    threshold, or the quest's state. What the counts are has not been read, so such lists carry their flag only.
  mhgu.db has the first list of each table only.
Not read yet: small-monster counts, the boss tables (VitalTblNo etc.).
"""
import os, re, struct, sys

sys.path.insert(0, 'C:/MHGU-RE/offline/decode/lib')
import questdata                          # noqa: E402  (the shared cQuestData reader)

# Quests whose main objective is placeholder text are empty slots: 11 have real-looking titles, so the shared title
# filter keeps them (Hunter Low-rank 2/3, Hunter High-rank 9/10, Prowler Low-rank 2/3, Prowler High-rank 3/4, Prowler
# G-rank Quest 7/8, Quest Template). No boss slot, a 0z fee, and none is in the Quest Randomizer's list. Dropped here
# only (Raven, 2026-11-14: "Remove them"); the shared reader is unchanged.
PLACEHOLDER_TEXT = {'dummy', 'dummy data', '@', 'not used'}
import mh                                 # noqa: E402

COMMON_ARC = 'C:/MHGU-ROM/romfs/nativeNX/loc/arc/village/common.arc'
BAND = {0: 'Village', 10: 'Village', 1: 'Hub', 11: 'Hub', 2: 'Arena', 12: 'Arena', 102: 'Arena', 112: 'Arena',
        4: 'Special Permit', 101: 'Event', 111: 'Event', 3: 'Training', 13: 'Training'}
RANK = {0: 'Village Low Rank', 1: 'Low Rank', 3: 'High Rank', 5: 'G Rank'}
# mMapNo -> questMessage_eng.gmd string (located against the Randomizer's locale names)
MAP = {1: 4, 101: 5, 2: 6, 102: 7, 3: 8, 103: 9, 4: 10, 104: 11, 5: 12, 6: 13, 7: 14, 8: 15, 9: 26, 10: 27,
       11: 16, 12: 19, 13: 17, 14: 18, 15: 28, 16: 21, 17: 20, 18: 24, 19: 22, 20: 23, 21: 25, 22: 114, 23: 115,
       24: 116, 25: 117, 26: 118, 27: 119}


def board():
    d, ents = mh.arc_entries(COMMON_ARC)
    e = [e for e in ents if e[1] == mh.thash('rQuestGroup')][0]
    g = mh.arc_extract(d, e)
    n = struct.unpack_from('<I', g, 4)[0]
    return {struct.unpack_from('<I', g, 8 + 7 * i)[0]: (i,) + struct.unpack_from('<BBB', g, 12 + 7 * i) for i in range(n)}


QUEST_ARC = 'C:/MHGU-ROM/romfs/nativeNX/loc/arc/quest/q%07d.arc'
QUEST_LINK = 'C:/MHGU-ROM/romfs/nativeNX/loc/quest/questLink/questLink_%07d.qdl'
SLOTS = ['A', 'B', 'C', 'D', 'Sub']


def rewards(no, item, flat=None, label=''):
    names = [x.decode() for x in re.findall(rb'rem_[0-9]{6}', open(QUEST_LINK % no, 'rb').read())]
    d, ents = mh.arc_entries(QUEST_ARC % no)
    h = mh.thash('rRem')
    tables = {e[0].split(chr(92))[-1]: e for e in ents if e[1] == h}
    out = []
    for slot, name in zip(SLOTS, names):
        if name == 'rem_000000' or name not in tables:
            continue
        r = mh.arc_extract(d, tables[name])
        lists, at = [], 0x18
        for f, n in zip(r[8:24:2], r[9:24:2]):
            if not f:
                continue
            lists.append((f, [struct.unpack_from('<HBB', r, at + 4 * i) for i in range(n)]))
            at += 4 * (n + 1)                  # the 0xff row that ends the list
        if not lists:
            continue
        flag, ents_ = lists[0]
        rows = lambda es: [[item[i], q, p] for i, q, p in es]
        entry = {'slot': slot, 'flag': flag, 'items': rows(ents_)}
        if lists[1:]:
            entry['more'] = [{'flag': f, 'items': rows(es)} for f, es in lists[1:]]
        if flat is not None:                   # an item's sources: the first list, and each further certain reward
            flat += [(i, label, slot, q, p) for k, (f, es) in enumerate(lists) if k == 0 or f == 3 for i, q, p in es]
        if flag == 1 and ents_ and slot != 'Sub':           # mhgu.db: never on the subquest's table
            entry['guaranteed'] = [item[ents_[0][0]], ents_[0][1]]
        out.append(entry)
    return out


def stars(lv):
    if 101 <= lv <= 116:
        return f'Permit Lv {lv - 100}'
    if 11 <= lv <= 14:
        return f'G{lv - 10}★'
    return f'{lv}★' if lv else ''


def quest_label(category, stars_text, title):
    """'Hub 3★: Title', and 'Special Permit: Title' (Raven, 2026-11-14); the page uses src/data/questPrefix.ts."""
    head = category if category == 'Special Permit' else f'{category} {stars_text}'.strip()
    return f'{head}: {title}'


STATS_DIR = 'C:/MHGU-Extract/quest-stats-research/'
STATUS = [('ko', 'Stun'), ('exhaust', 'Exhaust'), ('mount', 'Mount'), ('poison', 'Poison'), ('sleep', 'Sleep'),
          ('paralysis', 'Paralysis'), ('blast', 'Blast')]


def quest_stats():
    """Each boss slot's stats as the game sets them, by the research script (C:/MHGU-Extract/quest-stats-research/
    quest_stats.py and NOTES.md: em_nando_tbl rows from VitalTblNo / AttackTblNo / OtherTblNo, max HP = trunc(base HP
    from the monster's dttune +0x38 x the HP row's multiplier), Difficulty's random row offsets, the status thresholds
    after each proc). Rerun on every build (about 25 s) so it follows the ROM."""
    import json, subprocess
    subprocess.run([sys.executable, 'quest_stats.py'], cwd=STATS_DIR, check=True, capture_output=True)
    return json.load(open(STATS_DIR + 'out/quest_stats.json', encoding='utf8'))


def slot_stats(s):
    """What the page shows (Raven, 2026-11-14: HP with its range, Atk / Def multipliers, status thresholds, stagger;
    the size as in the MHFU LookUp, 2027-01-01)."""
    m, hp = s['multipliers'], [r['hp'] for r in s.get('hp_range') or []] or [s['hp']]
    return {'hp': s['hp'], 'hpMin': min(hp), 'hpMax': max(hp), 'atk': m['attack'], 'def': m['defense'],
            'stagger': m['part_durability'], 'size': size_range(s['size']),
            'status': [[label, *status_ism(s['blocks'][k], m['status'] if k in ('poison', 'sleep', 'paralysis', 'blast')
                                             else m[k], s['thresholds'][k])]
                       for k, label in STATUS if (s.get('blocks') or {}).get(k) and s['thresholds'].get(k)]}


def size_range(size):
    """[smallest, largest] percent the quest can roll: its size table's ends, or the one size it sets."""
    sizes = [x for x, weight in size['table'] if weight] if 'table' in size else [size['value']]
    return [round(100 * f(sizes)) for f in (min, max)]


def status_ism(block, m, ladder):
    """[initial, step, max] (Raven, 2026-11-15: "list the initial, step, max"): initial and max are the first and last of
    the thresholds the research script computes as the code does (quest_stats.py ladder, f32 like the game), the step the
    increase scaled by the quest's multiplier, which can be fractional (Blast 55 x 1.3 = 71.5)."""
    f = lambda x: struct.unpack('<f', struct.pack('<f', x))[0]
    return [ladder[0], float('%.6g' % f(f(m) * f(block['increase']))), ladder[-1]]


def build(gmd_path, write, monster_names, item):
    msg = gmd_path('GUI/06_msg/questMessage_eng.gmd')
    groups = board()
    qs = quest_stats()
    stats_for = lambda no, em: next((slot_stats(x) for x in qs.get(str(no), []) if x['em'] == em), None)
    PAW_PASS = next(i for i, n in item.items() if n == 'Paw Pass Ticket')
    out, flat = [], []                              # flat: (item id, quest label, slot, quantity, percent)
    for q in questdata.real_quests():
        no = q['mQuestNo']
        t = [x.replace('\r\n', '\n') for x in gmd_path(f'quest/questData/questData_{no:07d}_eng.gmd')]
        t += [''] * (7 - len(t))
        if t[4].strip().lower() in PLACEHOLDER_TEXT:      # an empty slot with a real-looking title (see the docstring)
            continue
        g = groups[no]
        bosses = []
        for b in q['boss']:
            if b['EmType']:
                em = 'em%03d_%02d' % (b['EmType'] & 0xff, b['EmType'] >> 8)
                if [em, monster_names.get(em, em)] not in bosses:
                    bosses.append([em, monster_names.get(em, em)] + ([stats_for(no, em)] if stats_for(no, em) else []))
        req = [msg[48 + q[k]] for k in ('mEntryType_1', 'mEntryType_2') if q[k] and 48 + q[k] < len(msg)]
        p, cid = q['mIsClearParam_1'], q['mClearID_1']
        if p in (1, 2, 4, 8):
            target = {'monster': '%s%03d_%02d' % ('ems' if cid & 0x1000 else 'em', cid & 0xFF, (cid >> 8) & 0xF)}
        elif p == 5:
            target = {'item': cid}
        elif p == 7:
            target = {'item': PAW_PASS}
        elif p == 3 and bosses:
            target = {'monster': bosses[0][0]}
        else:
            target = None
        out.append({
            'id': no, 'title': t[0], 'client': t[1], 'desc': t[2], 'others': t[3], 'objective': t[4],
            'failure': t[5], 'subquest': t[6] if t[6] not in ('None', '') else '',
            'category': BAND.get(no // 10000, 'Other'), 'stars': stars(q['mQuestLv']), 'level': q['mQuestLv'],
            'rank': RANK.get(q['mMonsterLv'], ''), 'key': 1 <= g[1] <= 24, 'order': g[0],
            'locale': msg[MAP[q['mMapNo']]] if q['mMapNo'] in MAP else '',
            'time': q['mQuestTime'], 'fee': q['mContract'], 'reward': q['mRemMoney'],
            'hrp': q['mClearRemHuterPoint'], 'subReward': q['mSubRemMoney'], 'subHrp': q['mSubRemHuterPoint'],
            'requirements': req, 'monsters': bosses, 'target': target, 'rewards': rewards(no, item, flat, quest_label(BAND.get(no // 10000, 'Other'), stars(q['mQuestLv']), t[0])), '_map': q['mMapNo'] % 100,
            '_rankfile': {0: 'low', 1: 'low', 3: 'high', 5: 'g'}.get(q['mMonsterLv']),
        })
    out.sort(key=lambda x: x['order'])
    reachable = {(q.pop('_map'), q.pop('_rankfile')) for q in out}
    write('quests.json', out)
    print('  quests', len(out))
    return reachable, flat
