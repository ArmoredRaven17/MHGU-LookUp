"""Build the app's data (public/data/*.json) from the MHGU ROM.

    python tools/build_data.py            write public/data/
    python tools/build_data.py <outdir>   write somewhere else (to diff before replacing)

Every name and text comes from the game's own tables; nothing is carried over from the MHFU app.
Sources, per file:

- skills.json   eng/table/skillData_eng.gmd (2 strings per skill: name, description),
                eng/table/skillTypeData_eng.gmd (2 per skill tree), table/skillTypeData.skt (19-byte rows:
                +0 tree id, +5 seven u16 skill ids, one per point threshold -20/-15/-10/+10/+15/+20/+25 --
                the code constants at 0xdfb34), and the plain explanations written for MHGU Armor Skills
                Explained (C:/MHGU-Extract/skills-ledger/plain/*.json). NOT from the ROM: the labels the trees are
                filtered by, which are Athena's Armor Set Search's (tools/skill_labels.json; Raven, 2027-01-01:
                "Using Athena's ASS labels"). Its trees are the ROM's: the same names, each with the same point steps.
- styles.json   eng/table/CommonMsg_eng.gmd: names 134-137 / 185-186, the short text 169-172 / 187-188,
                the full text 129-132 / 183-184, the SP State text 189-194. Listed in the game's style
                order (style byte 0 Guild, 1 Striker, 2 Aerial, 3 Adept, 4 Alchemy, 5 Valor).
- arts.json     eng/table/hunterArtsData_eng.gmd: 4 strings per Art tier (name, name, short text,
                full text); tier id = the row of table/hunterArtsData.hta. Which weapon an Art belongs
                to is NOT read yet.
- weapons.json, weapons/wNN.json   read from the weapon tables: see tools/build_weapons.py.
- weapon-info.json  the sharpness, arrow, shell, ammo, recoil and reload sheets: see tools/build_weapon_info.py.
- armor.json    the armor tables (layouts from the Collection Tracker's build-armor-data.mjs) with the
                names from eng/table/armorSeriesData_eng.gmd: see armor() below.
- decorations.json  table/decoData.deco (5-byte rows: slots, skill tree, points, second tree, signed
                points; row i is item 2638 + i) and table/decoCreate.dcd (16-byte rows: u16 jewel item,
                u16 recipe number, four [u16 item, qty]); names and texts from itemData_eng.gmd. All 242
                jewels and their 275 recipes match mhgu.db; the 9 rows the ROM names DUMMY are left out.
- monsters.json the MHGU Monster Viewer's ROM-read files (C:/MHGU-Extract/MHGU-Monster-Viewer/docs, each
                carrying its own source notes): hit zones as its Hit Zones panel shows them (see
                tools/build_hitzones.py: the .dtt tables and part records, the state rules the viewer read from
                the ROM, Raven's slot and part names from its zone-review.json / part-review.json), quest levels
                from the quest files, enrage, ailments and traps from its tune files (tools/build_monster_stats.py),
                class names from monsterName_eng. NOT from the ROM: the slot, part and
                state names (the ROM has no part-name table), the monster -> class
                assignment (authored there, checked against the Quest Randomizer) and the id -> name join
                (mhgu.db; every name is the game's own text somewhere -- the Hub list, items, titles).
- quests.json   the quest files and their text: see tools/build_quests.py.
- gathering.json  every map's gathering points per rank: see tools/build_gathering.py.
- map-areas.json  where each area and each exit's number is on the map drawings: see tools/build_map_areas.py.
- ../maps/*.png   the game's drawing of each locale and area: see tools/build_maps.py.
- sources.json  where every item comes from: see tools/build_sources.py.
- canteen.json  the Canteen's ingredients, dishes, effects and sauces: see tools/build_canteen.py.
- awards.json   the Guild Card's Awards and how each is earned, ../icons/award/*.png: see tools/build_awards.py.
- pet-costumes.json  Moofy's and Poogie's costumes and how each is obtained: see tools/build_pets.py.
- veggie-elder.json  the Veggie Elder's trades, presents and places: see tools/build_veggie_elder.py.
- ranch.json   the Palico Dojo, the Meownster Hunters and the Trader: see tools/build_ranch.py.
- item-uses.json   the quests, villagers and material-point costs that take an item: see tools/build_item_uses.py.
- equipment.json  the armor and weapons made from each monster: see tools/build_equipment.py.
- items.json    eng/table/itemData_eng.gmd (2 strings per item: name, description); the jewels are in
                decorations.json instead.
"""
import glob, json, os, struct, sys

ROM = 'C:/MHGU-ROM/romfs/nativeNX/'
LEDGER = 'C:/MHGU-Extract/skills-ledger/plain'
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'public', 'data')


def gmd(name):
    return gmd_path('table/' + name)


def gmd_path(path):
    """A GMD text table under eng/: its strings in order."""
    b = open(ROM + 'eng/' + path, 'rb').read()
    *_, count, _labels, size, _names = struct.unpack_from('<4sIIQIIIII', b, 0)
    return [x.decode('utf8', 'replace').replace('\r\n', '\n') for x in b[len(b) - size:].split(b'\0')][:count]


def rows(name, stride):
    d = open(ROM + 'table/' + name, 'rb').read()
    n = struct.unpack_from('<I', d, 4)[0]
    assert 8 + n * stride == len(d), (name, len(d), n, stride)
    return [d[8 + i * stride: 8 + (i + 1) * stride] for i in range(n)]


def write(name, data):
    os.makedirs(os.path.dirname(os.path.join(OUT, name)), exist_ok=True)
    with open(os.path.join(OUT, name), 'w', encoding='utf8') as f:
        json.dump(data, f, ensure_ascii=False, separators=(',', ':'))
    print(name, os.path.getsize(os.path.join(OUT, name)), 'bytes')


# ── Armor skills ────────────────────────────────────────────────────────────────────────────
POINTS = [-20, -15, -10, 10, 15, 20, 25]


def skills():
    sk, st = gmd('skillData_eng.gmd'), gmd('skillTypeData_eng.gmd')
    plain = {}
    for f in sorted(glob.glob(LEDGER + '/*.json')):
        for r in json.load(open(f, encoding='utf8')):
            plain[int(r['id'])] = r
    labels = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'skill_labels.json'), encoding='utf8'))['labels']
    trees, in_tree = [], {}
    for r in rows('skillTypeData.skt', 19):
        tid = struct.unpack_from('<I', r, 0)[0]
        ladder = list(struct.unpack_from('<7H', r, 5))
        if tid == 0 or not any(ladder):
            continue
        # A slot past a tree's last skill repeats it (Attack's +25 is Attack Up (L) again), so each skill
        # is listed once, at the smallest total that activates it.
        rungs = {}
        for p, s in sorted(zip(POINTS, ladder), key=lambda x: abs(x[0])):
            if s and s not in rungs:
                rungs[s] = p
        trees.append({'id': tid, 'name': st[2 * tid], 'desc': st[2 * tid + 1],
                      'ladder': sorted(({'points': p, 'skill': s} for s, p in rungs.items()), key=lambda r: r['points']),
                      'labels': [l for l, names in labels.items() if st[2 * tid] in names]})
        for s, p in rungs.items():
            in_tree.setdefault(s, []).append({'tree': tid, 'points': p})
    out = []
    for sid in range(1, len(sk) // 2):
        if sid not in in_tree:
            continue                       # a skill no tree reaches is not one a player can activate
        p = plain.get(sid, {})
        out.append({'id': sid, 'name': sk[2 * sid], 'desc': sk[2 * sid + 1], 'trees': in_tree[sid],
                    'brief': briefs('armor').get(sid, ''), 'grantedBy': p.get('grantedBy', [])})
    assert {n for names in labels.values() for n in names} <= {t['name'] for t in trees}
    write('skills.json', {'labels': list(labels), 'trees': trees, 'skills': out})
    print('  trees', len(trees), 'skills', len(out), 'brief', sum(1 for s in out if s['brief']))


def briefs(kind):
    """{skill id: brief text} for 'armor' or 'food': tools/brief/*.json, short explanations written from the
    ROM-read write-ups in MHGU Armor Skills Explained (the app links each skill to its full write-up)."""
    out = {}
    for f in sorted(glob.glob(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'brief', '*.json'))):
        for r in json.load(open(f, encoding='utf8')):
            if r['kind'] == kind and r['brief']:
                out[r['id']] = r['brief']
    return out


# ── Hunting Styles ──────────────────────────────────────────────────────────────────────────
def styles():
    c = gmd('CommonMsg_eng.gmd')
    # (name, short, full, SP State) string ids per style, in the game's style order.
    ids = [('Guild', 137, 172, 132, 192), ('Striker', 134, 169, 129, 189), ('Aerial', 136, 171, 131, 191),
           ('Adept', 135, 170, 130, 190), ('Alchemy', 186, 188, 184, 194), ('Valor', 185, 187, 183, 193)]
    out = []
    for key, n, s, f, sp in ids:
        assert c[n].startswith(key), (key, c[n])
        out.append({'key': key.lower(), 'name': c[n], 'short': c[s], 'full': c[f], 'sp': c[sp]})
    write('styles.json', out)


# ── Hunter Arts ─────────────────────────────────────────────────────────────────────────────
def monster_ref(key):
    """A monster key (em + variant << 8, + 0x1000 for a small monster) -> {id, name} as the Monsters page lists it
    (monsters.json, written by monsters()): em043 variant 5 is em043_05, Savage Deviljho."""
    mid = '%s%03d_%02d' % ('ems' if key & 0x1000 else 'em', key & 0xFF, (key >> 8) & 0xF)
    with open(os.path.join(OUT, 'monsters.json'), encoding='utf8') as f:
        names = {m['id']: m['name'] for m in json.load(f)['monsters']}
    return {'id': mid, 'name': names[mid]}


def arts():
    s = gmd('hunterArtsData_eng.gmd')
    n = len(rows('hunterArtsData.hta', 25))
    assert 4 * n == len(s), (n, len(s))
    # cHunterArtsBase +8 mArtsCategory groups an Art's tiers: 1..10 are the generic Arts; 11.. come four to a
    # weapon class in the game's class order (11..14 w00, 15..18 w01, ..., 31..34 the removed w05 unused), so the
    # class is (category - 11) // 4. Checked against the Quest Randomizer's Hunter Arts.json: 178/178 Arts.
    hta = rows('hunterArtsData.hta', 25)
    def weapon(cat):
        return None if cat <= 10 else 'w%02d' % ((cat - 11) // 4)
    out = [{'id': i, 'name': s[4 * i], 'short': s[4 * i + 2], 'full': s[4 * i + 3],
            'category': struct.unpack_from('<I', hta[i], 8)[0], 'weapon': weapon(struct.unpack_from('<I', hta[i], 8)[0])}
           for i in range(1, n) if s[4 * i] not in ('@', '(None)')]     # '@' rows are empty slots
    # How each Art is learned: tools/build_arts_unlocks.py (needs quests.json, written by quests())
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import build_arts_unlocks
    with open(os.path.join(OUT, 'quests.json'), encoding='utf8') as f:
        quest_info = {q['id']: q for q in json.load(f)}
    villages = gmd('HN_HunternoteMsg_eng.gmd')[1:5]            # Bherna, Kokoto, Pokke, Yukumo
    import build_canteen
    ways = build_arts_unlocks.build({a['id']: a['name'] for a in out}, quest_info, villages, monster_ref,
                                    build_canteen.progress_quests())
    for a in out:
        a['unlock'] = ways[a['id']]
    write('arts.json', out)
    print('  arts', len(out))


# ── Weapons ─────────────────────────────────────────────────────────────────────────────────
def weapons():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import build_weapons
    build_weapons.build(gmd, rows, write, item_names(), point_categories())
    import build_horn_songs
    build_horn_songs.build(gmd, rows, write, os.path.join(OUT, '..'))
    import build_weapon_info
    build_weapon_info.build(gmd, rows, write)


# ── Armor ───────────────────────────────────────────────────────────────────────────────────
# The record layouts are the Collection Tracker's (scripts/build-armor-data.mjs, every field checked
# there against mhgu.db); the names here are the ROM's English text instead of mhgu.db's.
SLOTS = ['Head', 'Chest', 'Arms', 'Waist', 'Legs']
RANKS = ['Low Rank', 'High Rank', 'G Rank']


def s8(v):
    return v - 256 if v > 127 else v


def u16(r, o):
    return struct.unpack_from('<H', r, o)[0]


def item_names():
    s = gmd('itemData_eng.gmd')
    return {i: s[2 * i] for i in range(len(s) // 2)}


def point_categories():
    """Material-point categories (a recipe can cost N points of any material of a kind): the name from
    itemCategoryTypeData_eng.gmd, the rank from table/itemCategoryTypeData.ict (7-byte rows, +6 = 0 Low,
    1 High, 2 G; checked against mhgu.db's 'LR/HR/G <name> Materials', 277 of 277)."""
    s = gmd('itemCategoryTypeData_eng.gmd')
    return {i: f'{s[i]} ({RANKS[r[6]]})' for i, r in enumerate(rows('itemCategoryTypeData.ict', 7)) if i}


def series_label(names):
    """A set's label: the words its pieces' names share at the start and the end
    (Leather Headgear / Leather Vest -> Leather; Rathalos Helm S / Rathalos Mail S -> Rathalos S)."""
    words = [n.split() for n in names]
    if len(words) == 1:
        return names[0]
    def shared(lists):
        out = []
        for ws in zip(*lists):
            if len(set(ws)) > 1:
                break
            out.append(ws[0])
        return out
    head = shared(words)
    tail = shared([w[len(head):][::-1] for w in words])[::-1]
    label = ' '.join(head + tail)
    return label if head and len(head) + len(tail) < min(len(w) for w in words) else names[0]


def armor():
    names = gmd('armorSeriesData_eng.gmd')              # 10 per series: 5 piece names, 5 texts
    trees = gmd('skillTypeData_eng.gmd')
    item, cat = item_names(), point_categories()
    curves = [[v for v in r if v] for r in rows('armorBuildData.abd', 20)]

    create = []                                         # per slot: series -> [[item, qty]]
    for si in range(5):
        m = {}
        for r in rows(f'armorCreateA0{si}.acrd', 42):
            # four [mItem, mNum, mKey], then a point cost (mCategory, mRank). The mPiece entries at +30 are the
            # scraps forging gives back, not materials (see build_equipment.py). mKey is not read; left out.
            mats = [[item[u16(r, o)], r[o + 2]] for o in (10, 14, 18, 22) if u16(r, o)]
            if u16(r, 26):
                mats.append([cat[u16(r, 26)], u16(r, 28), 'pts'])
            for o in (0, 2, 4, 6):
                if u16(r, o):
                    m[u16(r, o)] = mats
        create.append(m)

    upgrades = {}                                       # series -> {level: [[name, qty(, 'pts')]]}
    for r in rows('armorProcessA00.apd', 38):
        mats = [[item[u16(r, o)], r[o + 2]] for o in (10, 13, 16, 19) if u16(r, o)]      # +26: the scraps given back
        if u16(r, 22):
            mats.append([cat[u16(r, 22)], u16(r, 24), 'pts'])
        for o in (0, 2):
            if u16(r, o):
                upgrades.setdefault(u16(r, o), {})[u16(r, 8)] = mats

    out = []
    for sid, r in enumerate(rows('armorSeriesData.asd', 127)):
        assert u16(r, 0) == sid
        pieces = []
        for si, slot in enumerate(SLOTS):
            name = names[10 * sid + si]
            if name in ('(None)', 'DUMMY'):
                continue
            skills = [[trees[2 * u16(r, o)], s8(r[o + 2])]
                      for o in (28 + si * 15 + k * 3 for k in range(5)) if u16(r, o)]
            p = {'slot': slot, 'name': name, 'desc': names[10 * sid + 5 + si], 'slots': r[108 + si], 'skills': skills}
            if sid in create[si]:
                p['create'] = create[si][sid]
            pieces.append(p)
        if not pieces:
            continue
        defense = [r[106]]
        for gain in curves[r[107]]:
            defense.append(defense[-1] + gain)
        up = upgrades.get(sid, {})
        assert not up or max(up) == len(defense), (sid, max(up), len(defense))   # levels agree
        bm, gn = r[15], r[16]
        out.append({
            'id': sid, 'name': series_label([p['name'] for p in pieces]), 'rarity': r[103] + 1,
            'sort': u16(r, 4),                      # cArmorSeriesBase mSortID: the game's own listing order
            'class': 'Both' if bm and gn else 'Gunner' if gn else 'Blademaster',
            'gender': 'Both' if r[13] and r[14] else 'Male' if r[13] else 'Female',
            'zenny': u16(r, 17),
            'res': [s8(r[o]) for o in range(23, 28)],
            'defense': defense,                     # defense at level 1, 2, ...
            'pieces': pieces,
            'upgrades': [up[lv] for lv in sorted(up) if lv > 1],   # the cost of reaching level 2, 3, ...
        })
    # The game lists RARE 1..10, then RARE 11, then the event sets (mixed rarities) after the last RARE 11 set.
    last11 = max(a['sort'] for a in out if a['rarity'] == 11)
    for a in out:
        a['event'] = a['sort'] > last11
    out.sort(key=lambda a: a['sort'])
    write('armor.json', out)
    print('  armor sets', len(out), 'pieces', sum(len(s['pieces']) for s in out))


# ── Decorations ─────────────────────────────────────────────────────────────────────────────
DECO_FIRST_ITEM = 2638


def decorations():
    s_ = gmd('itemData_eng.gmd')
    trees = gmd('skillTypeData_eng.gmd')
    item = item_names()
    recipes = {}
    for r in rows('decoCreate.dcd', 16):
        recipes.setdefault(u16(r, 0), []).append([[item[u16(r, o)], r[o + 2]] for o in (4, 7, 10, 13) if u16(r, o)])
    out = []
    for i, r in enumerate(rows('decoData.deco', 5)):
        iid = DECO_FIRST_ITEM + i
        if s_[2 * iid] == 'DUMMY':
            continue
        skills = [[trees[2 * r[1]], s8(r[2])]] + ([[trees[2 * r[3]], s8(r[4])]] if r[3] else [])
        out.append({'id': iid, 'name': s_[2 * iid], 'desc': s_[2 * iid + 1], 'slots': r[0],
                    'skills': skills, 'recipes': recipes.get(iid, [])})
    write('decorations.json', out)
    print('  decorations', len(out))
    return {DECO_FIRST_ITEM + i for i in range(len(rows('decoData.deco', 5)))}


# ── Monsters ────────────────────────────────────────────────────────────────────────────────
MV = 'C:/MHGU-Extract/MHGU-Monster-Viewer/docs/'
ZONE_TYPES = ['cut', 'impact', 'shot', 'fire', 'water', 'ice', 'thunder', 'dragon', 'stun', 'exhaust']


def monsters():
    import build_hitzones
    load = lambda f: json.load(open(MV + f, encoding='utf8'))
    mons = load('monsters.json')['monsters']
    hzsrc = build_hitzones.Source()
    import build_rewards
    rewards = build_rewards.build({m['id'] for m in mons if m['name']}, item_names(),
                                  lambda no: (gmd_path(f'quest/questData/questData_{no:07d}_eng.gmd') or [''])[0])
    import build_monster_stats, build_quests
    stats = build_monster_stats.build(build_quests.STATUS)
    classes, levels = load('monster-classes.json')['classes'], load('quest-levels.json')
    level_names = levels['levelNames']
    out = []
    for m in mons:
        if not m['name']:
            continue
        e = {'id': m['id'], 'name': m['name'], 'small': m['small'], 'class': classes.get(m['id'], '')}
        lv = levels['monsters'].get(m['id'], {})
        e['quests'] = [[level_names[k], n] for k, n in sorted(lv.items(), key=lambda x: int(x[0]))]
        z = build_hitzones.build(hzsrc, m['id'])
        if z:
            e['hz'] = z
        if m['id'] in rewards:
            e['rewards'] = rewards[m['id']]
        e.update(stats.get(m['id'], {}))
        out.append(e)
    # The Monster Viewer's own order (Raven, 2026-11-14: "Organize monsters in the same order they appear in the
    # viewer"): `out` keeps its monsters.json order (the page sorts by position within each class), and a part-review `listAfter` moves a monster directly below
    # another, under that one's heading (index.html monsterBuckets: Ahtal-Neset under Ahtal-Ka). Its class is unchanged.
    review = load('part-review.json')
    for e in list(out):
        after = (review.get(e['id']) or {}).get('listAfter') if isinstance(review.get(e['id']), dict) else None
        to = next((x for x in out if x['id'] == after), None)
        if to:
            out.remove(e)
            out.insert(out.index(to) + 1, e)
            if to['class'] != e['class']:
                e['listClass'] = to['class']
    order = [c for c in load('monster-classes.json')['_about']['order'] if any(e['class'] == c for e in out)]
    write('monsters.json', {'zoneTypes': ZONE_TYPES, 'classes': order, 'monsters': out})
    print('  monsters', len(out), 'with zones', sum(1 for e in out if 'hz' in e))
    for w in hzsrc.warnings:
        print('  hit zones:', w)
    if hzsrc.unexplained:
        print('  hit zones: a second block with no state for it, table 0 only:', ', '.join(hzsrc.unexplained))
    return {e['id']: e['name'] for e in out}


# ── Quests ──────────────────────────────────────────────────────────────────────────────────
def quests(monster_names):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import build_quests
    return build_quests.build(gmd_path, write, monster_names, item_names())


# ── Gathering ───────────────────────────────────────────────────────────────────────────────
def gathering(reachable):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import build_gathering, build_quests
    msg = gmd_path('GUI/06_msg/questMessage_eng.gmd')
    names = {m: msg[i].replace(' (D)', '') for m, i in build_quests.MAP.items() if m < 100}
    return build_gathering.build(gmd_path, write, item_names(), names, reachable)


def maps():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import build_gathering, build_map_areas, build_maps, tempfile
    with open(os.path.join(OUT, 'gathering.json'), encoding='utf8') as f:      # written by gathering() above
        listed = json.load(f)
    with tempfile.TemporaryDirectory() as tmp:
        build_maps.images(os.path.join(OUT, '..'), tmp, listed)
    build_map_areas.build(os.path.join(OUT, '..', 'maps'), write, listed, build_gathering.camp_name(gmd_path),
                          build_gathering.resource, build_gathering.STAGE)


# ── Item sources ────────────────────────────────────────────────────────────────────────────
def sources(monster_names, gathered, rewarded):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import build_sources
    with open(os.path.join(OUT, 'monsters.json'), encoding='utf8') as f:      # written by monsters() above
        rewards = {m['id']: m['rewards'] for m in json.load(f)['monsters'] if m.get('rewards')}
    build_sources.build(write, monster_names, gathered, rewarded, item_names(), rewards)


# ── Equipment by monster ─────────────────────────────────────────────────────────────────────
def equipment():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import build_equipment

    def read(name):
        with open(os.path.join(OUT, name), encoding='utf8') as f:
            return json.load(f)
    classes = [read(f"weapons/{c['id']}.json") for c in read('weapons.json')['classes']]
    build_equipment.build(gmd, rows, write, read('monsters.json')['monsters'], read('armor.json'), classes)


# ── Awards ──────────────────────────────────────────────────────────────────────────────────
def awards():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import build_awards
    import questdata                                         # the quest files (build_quests put its folder on the path)

    def read(name):
        with open(os.path.join(OUT, name), encoding='utf8') as f:
            return json.load(f)
    build_awards.build(gmd, write, read('quests.json'), {q['mQuestNo']: q for q in questdata.real_quests()},
                       {m['id']: m['name'] for m in read('monsters.json')['monsters']}, read('arts.json'),
                       os.path.join(OUT, '..'))


# ── Pet costumes ────────────────────────────────────────────────────────────────────────────
def pets():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import build_pets
    with open(os.path.join(OUT, 'quests.json'), encoding='utf8') as f:     # written by quests() above
        build_pets.build(gmd, write, {q['id']: q for q in json.load(f)})


# ── The Veggie Elder ────────────────────────────────────────────────────────────────────────
def veggie_elder():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import build_veggie_elder
    with open(os.path.join(OUT, 'quests.json'), encoding='utf8') as f:     # written by quests() above
        build_veggie_elder.build(write, json.load(f))


# ── The Palico Ranch ────────────────────────────────────────────────────────────────────────
def ranch():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import build_ranch
    with open(os.path.join(OUT, 'quests.json'), encoding='utf8') as f:     # written by quests() above
        build_ranch.build(gmd, write, json.load(f))


# ── What items are used for ─────────────────────────────────────────────────────────────────
def item_uses():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import build_item_uses
    import questdata

    def read(name):
        with open(os.path.join(OUT, name), encoding='utf8') as f:
            return json.load(f)
    costs = [mats for a in read('armor.json') for mats in [p.get('create', []) for p in a['pieces']] + a['upgrades']]
    for c in read('weapons.json')['classes']:
        for w in read(f"weapons/{c['id']}.json")['weapons']:
            costs += [r['mats'] for r in w.get('create') or []] + [lv.get('cost') or [] for lv in w['levels']]
    build_item_uses.build(gmd, write, read('quests.json'), {q['mQuestNo']: q for q in questdata.real_quests()},
                          read('items.json'), read('canteen.json'), costs)


# ── Canteen ─────────────────────────────────────────────────────────────────────────────────
def canteen():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import build_canteen
    with open(os.path.join(OUT, 'quests.json'), encoding='utf8') as f:     # written by quests() above
        info = {q['id']: q for q in json.load(f)}
    build_canteen.build(gmd, write, info, briefs('food'))


# ── Palico ──────────────────────────────────────────────────────────────────────────────────
def palico():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import build_palico
    build_palico.build(gmd, gmd_path, write)


# ── Icons ───────────────────────────────────────────────────────────────────────────────────
def icons():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import build_icons, tempfile
    s = gmd('itemData_eng.gmd')
    with tempfile.TemporaryDirectory() as tmp:
        build_icons.build(os.path.join(OUT, '..'), tmp, [s[2 * i] for i in range(len(s) // 2)])
        with open(os.path.join(OUT, 'monsters.json'), encoding='utf8') as f:
            ids = [m['id'] for m in json.load(f)['monsters']]
        build_icons.monster_icons(os.path.join(OUT, '..'), tmp, ids)
        build_icons.equipment_icons(os.path.join(OUT, '..'), tmp)


# ── Items ───────────────────────────────────────────────────────────────────────────────────
def items(skip=()):
    import build_item_sections

    def read(name):
        with open(os.path.join(OUT, name), encoding='utf8') as f:
            return json.load(f)

    s = gmd('itemData_eng.gmd')
    # 44-byte rows: +5 rarity - 1, +6 carry, +7 u32 the game's sort number (no two items share one), +19 sell, +23 buy, +27 u8 the Value
    # as a material, +28 eight u16 Material Types (both are the game's words: LbHelp_eng 34, EqMakeMsg_eng 154 / 155).
    itm = open(ROM + 'table/itemData.itm', 'rb').read()
    types = point_categories()
    order = {}
    shop = open(ROM + 'table/shopList00.slt', 'rb').read()   # the items the shop sells (see build_sources.py)
    sold = {struct.unpack_from('<I', shop, 12 + 16 * k)[0] for k in range(struct.unpack_from('<I', shop, 4)[0])}
    out, seen = [], set()
    for i in range(1, len(s) // 2):
        name, desc = s[2 * i], s[2 * i + 1]
        if not name.strip() or name.lower() == 'dummy' or name in ('--------', '(No Item)', '(None)') or set(name) <= set('-? '):
            continue
        if i in skip:
            continue                       # a decoration: listed on its own tab
        if desc == 'Program Data':
            continue                       # the game's internal copies (their text says so)
        if (name, desc) in seen:
            continue                       # the same item twice (the ammo appears once per gun kind)
        seen.add((name, desc))
        r = itm[8 + 44 * i: 8 + 44 * (i + 1)]
        e = {'id': i, 'name': name, 'desc': desc, 'rarity': r[5] + 1, 'carry': r[6],
             'sell': struct.unpack_from('<I', r, 19)[0]}
        if i in sold:                      # every item has a buy value in the table; only a shop item is bought
            e['buy'] = struct.unpack_from('<I', r, 23)[0]
        kinds = list(dict.fromkeys(types[c] for c in struct.unpack_from('<8H', r, 28) if c))
        if kinds:
            assert r[27], i
            e['value'], e['types'] = r[27], kinds
        order[i] = struct.unpack_from('<I', r, 7)[0]
        out.append(e)
    assert len(set(order.values())) == len(order)
    out.sort(key=lambda e: order[e['id']])  # the game's own sort order, which the sections' ranges run over
    drops = {int(k): {s[1] for s in v if s[0] == 'Monster'} for k, v in read('sources.json').items()}
    out = build_item_sections.assign(out, [(m['id'], m['name']) for m in read('monsters.json')['monsters']], drops)
    write('items.json', out)
    print('  items', len(out))


if __name__ == '__main__':
    skills(); styles(); weapons(); armor()
    names = monsters()
    equipment()
    reachable, rewarded = quests(names)
    arts()
    awards()
    pets()
    veggie_elder()
    ranch()
    gathered = gathering(reachable)
    maps()
    sources(names, gathered, rewarded)
    canteen()
    palico()
    icons()
    items(decorations())
    item_uses()
