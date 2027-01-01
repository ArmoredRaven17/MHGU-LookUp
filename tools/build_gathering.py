"""Gathering: every map's gathering points and what each one drops, per rank -> public/data/gathering.json.
Called by build_data.py; `python tools/check_gathering.py` compares it with mhgu.db's gathering table (community
data: the check, never the source).

Read from each map's archive (loc/arc/stage/map_com/mNN.arc):
rItemPopList stage/mNNd/mNNd_<rank> ('IPL'; ranks low, high, g -- also easy, tuto, clct1..3, not used here):
  +0x10 u32 n1, +0x14 u32 offset of table 2 (from +0x24), +0x1c u32 n2; table 1 at +0x24: n1 x [u32 offset, u32
  count] (offsets from +0x24); table 2 likewise at +0x24 + that offset. A list is count x [u8 percent, u8 quantity,
  u16 item] then 0xff. Table 1 = the fixed points' lists, table 2 = the random points' lists.
rItemPopSet stage/mNNd/mNNd ('IPS'), +8 u32 area count, then three sections, each an area table of [u32 offset,
  u32 count] (offsets from the section start):
  section 1 at +0x34: the fixed points, 36-byte records: +0 u32 list (table 1), +4 three f32 position, ...,
  +28 two counts (not read), +30 the kind (0 Gathering, 2 Ore Mining, 3 Insect Catching, 20 the wood points and 22
  one honey ledge, both gathered like plants; 0xfe objects always point at list 0 and are not gathering points),
  +31 a model id, +32 u32 flag (not read).
  Models 0x25 and 0x26 come in pairs, one of each in the same areas, and are placed only on quest 730 Husk Hunter or
  while a flag of the save is set (0x319eb0, 0x3ac918): 0x26 is the comet, some 20,000 units up in the sky, and 0x25
  its fragments on the ground (list: Burned Husk; quest 730's text says as much). Every 0x26 is a 0xfe object but
  Jungle Area 2's, marked 0: it is no gathering point either, so model 0x26 is skipped.
  Area 0 is the base camp ('Base Camp', eng/table/HN_HunterTipsMsg_eng.gmd). mhgu.db's 'Secret' points are
  ordinary records of a numbered area here (Jurassic Frontier 8, Arctic Ridge 9, Misty Peaks 3, ...): these
  files have no secret-area marker, so the area number is shown here. The executable
  marks a locale's secret area (build_map_areas.secret_areas). In four locales it is an area of its own; in nine it is a
  ledge in an ordinary area, and the three points around the place a hunter starts at there get `secret: true`: they lie
  within 910 units of it, every other point of those areas over 1300 away. They are mhgu.db's 'Secret' rows exactly.
  section 2 at +0x34 + hdr[0x18]: per area, per random point, its candidate places: 28-byte records, +0 three f32
  position. When the quest is set up the point gets one of them at random, all equally likely, and then one of its
  outcomes by their percentages (0x31a514).
  section 3 at +0x34 + hdr[0x28]: per area, per random point, its outcomes: 6-byte records [u8 percent, u8 list
  (table 2), two counts, u8 kind, u8 model] -- e.g. 80% a normal list, 20% a rare one.
Ranks: a map's rank file is listed only if some quest is played on that map at that rank (mMonsterLv 0/1 -> low,
3 -> high, 5 -> g); Ancestral Steppe and others carry low files no quest loads.
Places: `at`, a list of [x, y on the area's map, x, y on the locale's map if it shows the area] per point: one for a fixed point, every
candidate for a random one, where the hunter stands for a fishing spot. See build_maps.py.
Kind names: eng/GUI/06_msg/NetworkVillage_eng.gmd 75 'Ore Mining', 76 'Insect Catching', 79 'Gathering'.
Every list matches a mhgu.db gathering group exactly (item, quantity, percent); see check_gathering.py.

Fishing (Raven, 2026-11-16: "Gathering spots that have fish to say Fishing"; "decode the Fishing Spots"): not in the
gathering points but in loc/arc/quest.arc quest\\fishData (rFishData): f32 1.0, u32 count, then count x 24-byte cFishData
[u8 mMapNo, u8 mAreaNo, u8 mFishKind, u8 mFishLv, 20 x u8 mRate] (field names from the class's property list, 0x360370);
an all-zero row is no spot. mRate[k] is the k-th fish of the u16 item table at main.rodata 0x234fc0 (Whetfish, Sushifish,
... Guardfish). mFishLv is the quest's mFishingLv: 1 on Low Rank quests, 2 High Rank, 4 G Rank (3: the Arena and
Training quests, not listed; 0: no quest). mFishKind is the bait: 0 none, 1 Goldenfish Bait, 2 Burst Bait, 3 Sushifish
Bait, 4 Mega Fishing Fly -- NOT traced in the code: matched against Kiranico's locale pages (mhgu-fishing/data-src),
where all 227 of its fishing pools equal a row here, each under that bait (C:/MHGU-Extract/fishing-research/).
"""
import struct, sys

sys.path.insert(0, 'C:/MHGU-RE/offline/decode/lib')
import mh                                         # noqa: E402

LEDGE = 1100                                        # how far a secret ledge's points can be from its start
STAGE = 'C:/MHGU-ROM/romfs/nativeNX/loc/arc/stage/map_com/m%02d.arc'
RANKS = [('low', 'Low Rank'), ('high', 'High Rank'), ('g', 'G Rank')]
KIND = {0: 79, 2: 75, 3: 76, 20: 79, 22: 79}       # kind -> NetworkVillage_eng.gmd string (20 wood, 22 a honey ledge)
COMET = 0x26                                        # a model in the sky, not a gathering point
QUEST = 'C:/MHGU-ROM/romfs/nativeNX/loc/arc/quest.arc'
FISH_TABLE = 0x234fc0                               # main.rodata: the 20 fish, u16 item ids
FISH_LV = {1: 'Low Rank', 2: 'High Rank', 4: 'G Rank'}
# mFishKind -> the bait's item id (Worm 259 is a lure but no list of its own); 0 = no bait, named 'No Bait' as in
# Raven's MHGU Fishing app
BAIT = {1: 264, 2: 263, 3: 262, 4: 260}


def fishing(item):
    """{(map, rank label, area): [(bait name, [(item id, percent), ...])]}, for the levels some quest fishes at."""
    import questdata
    played = {(q['mMapNo'], q['mFishingLv']) for q in questdata.real_quests()}
    rodata = open('C:/MHGU-ROM/exefs/main.rodata', 'rb').read()
    fish = struct.unpack_from('<20H', rodata, FISH_TABLE)
    d, ents = mh.arc_entries(QUEST)
    x = mh.arc_extract(d, next(e for e in ents if e[0].endswith('fishData') and e[1] == mh.thash('rFishData')))
    out = {}
    for i in range(struct.unpack_from('<I', x, 4)[0]):
        m, area, kind, lv, *rate = x[8 + 24 * i: 32 + 24 * i]
        if not any(rate) or lv not in FISH_LV or (m, lv) not in played:
            continue
        bait = item[BAIT[kind]] if kind in BAIT else 'No Bait'
        out.setdefault((m, FISH_LV[lv], area), []).append((kind, bait, [(fish[k], p) for k, p in enumerate(rate) if p]))
    return {k: [(b, l) for _, b, l in sorted(v)] for k, v in out.items()}


def resource(path, cls, name):
    d, ents = mh.arc_entries(path)
    h = mh.thash(cls)
    for e in ents:
        if e[1] == h and e[0].split('\\')[-1] == name:
            return mh.arc_extract(d, e)
    return None


def pop_lists(d):
    def table(base, n):
        out = []
        for i in range(n):
            off, cnt = struct.unpack_from('<II', d, base + 8 * i)
            o, ents = base + off, []
            while d[o] != 0xff:
                pct, qty, item = struct.unpack_from('<BBH', d, o)
                ents.append((item, qty, pct))
                o += 4
            assert len(ents) == cnt
            out.append(ents)
        return out
    n1 = struct.unpack_from('<I', d, 0x10)[0]
    off2, _, n2 = struct.unpack_from('<III', d, 0x14)
    return table(0x24, n1), table(0x24 + off2, n2)


def pop_set(s):
    n = struct.unpack_from('<I', s, 8)[0]
    hdr = struct.unpack_from('<12I', s, 0x10)
    fixed, random, places = [], [], []               # places[area][random point] = its candidate (x, z)s
    for a in range(n):
        off, cnt = struct.unpack_from('<II', s, 0x34 + 8 * a)
        fixed.append([s[0x34 + off + 36 * k: 0x34 + off + 36 * (k + 1)] for k in range(cnt)])
    b2, b3 = 0x34 + hdr[2], 0x34 + hdr[6]
    for a in range(n):
        off, cnt = struct.unpack_from('<II', s, b2 + 8 * a)
        pts = []
        for g in range(cnt):
            go, gc = struct.unpack_from('<II', s, b2 + off + 8 * g)
            pts.append([struct.unpack_from('<f4xf', s, b2 + go + 28 * k) for k in range(gc)])
        places.append(pts)
    for a in range(n):
        off, cnt = struct.unpack_from('<II', s, b3 + 8 * a)
        pts = []
        for g in range(cnt):
            go, gc = struct.unpack_from('<II', s, b3 + off + 8 * g)
            pts.append([s[b3 + go + 6 * k: b3 + go + 6 * (k + 1)] for k in range(gc)])
        random.append(pts)
        assert len(places[a]) == len(pts)
    return fixed, random, places


def camp_name(gmd_path):
    return next(x for x in gmd_path('table/HN_HunterTipsMsg_eng.gmd') if x == 'Base Camp')


def build(gmd_path, write, item, map_names, reachable):
    """reachable: the (map, rank file) pairs some quest uses -- a map's other rank files are never loaded."""
    import build_map_areas, build_maps, math
    net = gmd_path('GUI/06_msg/NetworkVillage_eng.gmd')
    kind = {k: net[v] for k, v in KIND.items()}
    camp = camp_name(gmd_path)
    out, flat = [], []                               # flat: (item id, locale, rank, area, kind, quantity, percent)
    fish = fishing(item)
    for m in range(1, 27):
        path = STAGE % m
        try:
            s = resource(path, 'rItemPopSet', 'm%02dd' % m)
        except FileNotFoundError:
            continue
        if not s:
            continue
        fixed, random, places = pop_set(s)
        spot = build_maps.Map(m, lambda cls, name, path=path: resource(path, cls, name))
        secret, ledge = build_map_areas.secret_places(m, lambda cls, name, path=path: resource(path, cls, name))
        ranks = []
        for stem, label in RANKS:
            if (m, stem) not in reachable:
                continue
            d = resource(path, 'rItemPopList', 'm%02dd_%s' % (m, stem))
            if not d:
                continue
            t1, t2 = pop_lists(d)
            named = lambda ents: [[item[i], q, p] for i, q, p in ents]
            areas = []
            for a in range(len(fixed)):
                points = []
                aname = camp if a == 0 else f'Area {a}'
                for r in fixed[a]:
                    li, k = struct.unpack_from('<I', r, 0)[0], r[30]
                    if k in kind and li < len(t1) and r[31] != COMET:
                        x, y, z = struct.unpack_from('<3f', r, 4)
                        points.append({'kind': kind[k], 'items': named(t1[li]), 'at': [spot.at(a, x, z)]})
                        if a == secret and ledge and math.dist((x, y, z), ledge) < LEDGE:
                            points[-1]['secret'] = True
                        flat += [(i, map_names.get(m, f'Map {m}'), label, aname, kind[k], q, p) for i, q, p in t1[li]]
                for outcomes, where in zip(random[a], places[a]):
                    # The outcomes in the ROM's order (mhgu.db calls the first one normal, the rest rare).
                    ch = [{'chance': o[0], 'items': named(t2[o[1]])} for o in outcomes if o[4] in kind and o[1] < len(t2)]
                    if ch:
                        points.append({'kind': kind[outcomes[0][4]], 'random': True, 'outcomes': ch,
                                       'at': [spot.at(a, x, z) for x, z in where]})
                        for o in outcomes:
                            if o[4] in kind and o[1] < len(t2):
                                flat += [(i, map_names.get(m, f'Map {m}'), label, aname,
                                          f'{kind[o[4]]} (random point, {o[0]}%)', q, p) for i, q, p in t2[o[1]]]
                if points:
                    areas.append({'area': a, 'name': aname, 'points': points})
            if areas:
                ranks.append({'rank': label, 'areas': areas})
        # the area's fishing spot: one point, a list per bait (fishing() above); kind 'Fishing · <bait>' in `flat`
        for (fm, label, a), pools in sorted(fish.items(), key=lambda kv: (kv[0][0], [l for _, l in RANKS].index(kv[0][1]), kv[0][2])):
            if fm != m:
                continue
            r = next((x for x in ranks if x['rank'] == label), None)
            if r is None:
                r = {'rank': label, 'areas': []}
                ranks.append(r)
                ranks.sort(key=lambda x: [l for _, l in RANKS].index(x['rank']))
            ar = next((x for x in r['areas'] if x['area'] == a), None)
            if ar is None:
                ar = {'area': a, 'name': camp if a == 0 else f'Area {a}', 'points': []}
                r['areas'].append(ar)
                r['areas'].sort(key=lambda x: x['area'])
            p = {'kind': 'Fishing', 'baits': [{'bait': b, 'items': [[item[i], 1, p] for i, p in l]} for b, l in pools]}
            if where := spot.fishing(a):
                p['at'] = where
            ar['points'].append(p)
            flat += [(i, map_names.get(m, f'Map {m}'), label, ar['name'], f'Fishing · {b}', 1, p)
                     for b, l in pools for i, p in l]
        if ranks:
            out.append({'map': m, 'name': map_names.get(m, f'Map {m}'), 'ranks': ranks})
    write('gathering.json', out)
    print('  gathering maps', len(out), 'points', sum(len(a['points']) for x in out for r in x['ranks'] for a in r['areas']))
    return flat
