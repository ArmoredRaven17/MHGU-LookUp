"""The Veggie Elder: what he trades and gives, where he stands and on which quests -> public/data/veggie-elder.json.
Called by build_data.py. Decoded 2027-01-01; he is "Sansaijiji" in the code, "Jiji" in the quest files.

{trades: [[ticket, item, quantity]], maps: [{map, trades, gifts: [[item, percent]], spots: [{area, night, at}]}],
notOn: [quest id], talkAgain: [percent]}

Files, in arc/npc/qnpc_sansai.arc, f32 1.0, u32 count, then packed rows:
- quest/sansaijiji/exchangeCommon, exchangeMapNN (rSansaijijiExchange): [u16 ticket, u16 item, u8 quantity]. Common is
  traded on every map, MapNN (the six VE tickets) only there. Which files a map loads: the table at main.rodata 0x1621510.
- quest/sansaijiji/presentMapNN (rSansaijijiPresent): [u16 item, u8 weight]; every list's weights add up to 100.

What he does when talked to (0x24c460):
- Every row of both lists whose ticket is in the Item Pouch is a candidate and one is drawn, all equally likely
  (0x24d60c): carrying one kind of ticket decides the trade. It costs one ticket (0x24cb80).
- With no ticket to trade he gives one present by the weights (0x24ccf4), always a single item (0x24d024).
- A trade taken, a trade refused and a present each use up a talk. After the n-th he can be talked to again with a chance
  of talkAgain[n - 1] percent (0x3ae798, main.rodata 0x159c5ac: 100, 50, 30, 15, 5, 0): two talks at least, six at most.
  Felyne Charisma (canteen skill 11) makes every roll but the last succeed, so always six. A full pouch uses none up.
Where: the 19 rows at main.rodata 0x1621394, 20 bytes [u8 map, u8 area, u8 night, u8, f32 x, y, z, u32 angle]
(0x24bc6c); only the first four maps have a night. `at` is the pin, as build_maps.Map.at gives it.
When: the quest's mIsAppearJiji, bit 8 of mFlag, the last u16 of the quest file (0x3ad4dc -> 0x69e2cc). No chance is rolled:
he is there on every such quest. The bit is set on 1,105 of the 1,118 listed quests in his 15 locales -- the rest are
13 training quests in the Jurassic Frontier (`notOn`) -- and on none anywhere else.
"""
import struct, sys

sys.path.insert(0, 'C:/MHGU-RE/offline/decode/lib')
import mh                                         # noqa: E402

import build_gathering, build_maps                # noqa: E402

ARC = 'C:/MHGU-ROM/romfs/nativeNX/arc/npc/qnpc_sansai.arc'
QUEST = 'C:/MHGU-ROM/romfs/nativeNX/loc/quest/questData/questData_%07d.ext'
SPOTS, SPOT_COUNT, FILES, FILE_COUNT, TALKS = 0x1621394, 19, 0x1621510, 15, 0x159c5ac
APPEARS = 1 << 8
MAP_NO = 0x14                                     # mMapNo in the quest file; 101..104 are the night versions


def table(files, name, form):
    d = files['quest\\sansaijiji\\' + name]
    n, size = struct.unpack_from('<I', d, 4)[0], struct.calcsize(form)
    assert len(d) == 8 + n * size, name
    return [list(struct.unpack_from(form, d, 8 + size * i)) for i in range(n)]


def build(write, quests):
    d, entries = mh.arc_entries(ARC)
    files = {e[0]: mh.arc_extract(d, e) for e in entries if 'sansaijiji' in e[0]}
    spots = {}
    for i in range(SPOT_COUNT):
        m, area, night, _, x, _, z = struct.unpack('<4B3f', mh.rd(SPOTS + 20 * i, 16))
        place = build_maps.Map(m, lambda cls, n: build_gathering.resource(build_gathering.STAGE % m, cls, n))
        spots.setdefault(m, []).append({'area': area, 'night': bool(night), 'at': place.at(area, x, z)})
    maps = []
    for m in (mh.u32(FILES + 12 * i) for i in range(FILE_COUNT)):
        gifts = table(files, 'presentMap%02d' % m, '<HB')
        assert sum(w for _, w in gifts) == 100, m
        maps.append({'map': m, 'trades': table(files, 'exchangeMap%02d' % m, '<HHB'), 'gifts': gifts, 'spots': spots.pop(m)})
    assert not spots
    absent = []
    for q in quests:
        with open(QUEST % q['id'], 'rb') as f:
            d = f.read()
        here, there = d[MAP_NO] % 100 in {m['map'] for m in maps}, bool(struct.unpack('<H', d[-2:])[0] & APPEARS)
        assert here or not there, q['id']
        if here and not there:
            absent.append(q['id'])
    talks = [mh.u32(TALKS + 4 * i) for i in range(6)]
    assert talks[-1] == 0
    write('veggie-elder.json', {'trades': table(files, 'exchangeCommon', '<HHB'), 'maps': maps, 'notOn': absent, 'talkAgain': talks})
