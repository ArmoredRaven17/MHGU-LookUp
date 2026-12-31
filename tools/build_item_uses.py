"""public/data/item-uses.json: what an item is used for beyond making equipment (Raven, 2026-12-30: "Can we list how each
item is used like Zelda Tickets used in Zelda gear"). Called by build_data.py. What forges, upgrades, combines or makes a
decoration is found from those files' own recipes; this holds the uses no other file lists by item.

quests    the quests that ask for the item: cQuestData mIsClearParam_1 5 = deliver mClearNum_1 of item mClearID_1,
          7 = or deliver a Paw Pass Ticket (see build_quests.py), in mIsClearParam_1 or _2; mSubClearType 5 = the
          subquest's, mClearID_Sub / mClearNum_Sub. Each number is checked against the objective's own text. They agree
          but for the four quests in PAW_PASS_TOO: "Deliver 10 ... or a Paw Pass Ticket" with 60, 90 or 99 in the data.
          Why is not read; the number the text gives the player is the one kept.
requests  the items a villager asks for: rTradeDeliveryList (see build_canteen.py), 13 records, each one named by a
          condition (tag 0x29) of that villager's talk script. `ingredient` is the Canteen ingredient it unlocks.
points    [points each, [category, ...]]: the material points the item is worth and the materials it counts as.
          table/itemData.itm, 44-byte rows: +27 u8 the points, +28 eight u16 itemCategoryTypeData ids. Only the
          categories some armor or weapon cost asks for are kept.
"""
import re
import struct

import build_canteen

PAW_PASS_CLEAR = 7
DELIVER = 5
PAW_PASS_TOO = {406, 505, 10631, 1011012}
WORDS = {'a': 1, 'an': 1}


def asked(text):
    """How many a delivery text asks for: 'Deliver 8 Abyssal Mushrooms', 'deliver a Paw Pass Ticket'."""
    m = re.search(r'[Dd]eliver\s+(\w+)', text)
    return WORDS.get(m[1]) or int(m[1])


def build(gmd, write, quests, files, items, canteen, categories, costs, rom):
    """quests: quests.json's list; files: the quest files' records; items: items.json's; categories: {id: name};
    costs: every material list of the armor and weapons."""
    listed = {i['id'] for i in items}
    paw_pass = next(i['id'] for i in items if i['name'] == 'Paw Pass Ticket')
    out = {}

    def use(item):
        return out.setdefault(item, {})

    for q in quests:
        f = files[q['id']]
        ref = {'quest': q['id'], 'title': q['title'], 'category': q['category'], 'stars': q['stars']}
        if f['mIsClearParam_1'] == DELIVER:
            n = asked(q['objective'])
            assert (f['mClearNum_1'] == n) == (q['id'] not in PAW_PASS_TOO), (q['id'], f['mClearNum_1'], q['objective'])
            use(f['mClearID_1']).setdefault('quests', []).append({**ref, 'qty': n})
        if PAW_PASS_CLEAR in (f['mIsClearParam_1'], f['mIsClearParam_2']):
            assert 'Paw Pass Ticket' in q['objective'], (q['id'], q['objective'])
            use(paw_pass).setdefault('quests', []).append({**ref, 'qty': 1})
        if f['mSubClearType'] == DELIVER and q['subquest']:
            assert f['mClearNum_Sub'] == asked(q['subquest']), (q['id'], q['subquest'])
            use(f['mClearID_Sub']).setdefault('quests', []).append({**ref, 'qty': f['mClearNum_Sub'], 'sub': True})

    npc = gmd('NpcName_eng.gmd')
    t = build_canteen.arc_file(build_canteen.COMMON_ARC, 'rTradeDeliveryList')[0][1]
    spoken = set()
    for name, d in build_canteen.arc_file(build_canteen.TALK_ARC, 'rNpcTalkData'):
        for i in range(struct.unpack_from('<I', d, 4)[0]):
            rec = d[8 + 37 * i: 8 + 37 * (i + 1)]
            spoken |= {b for tag, a, b in (struct.unpack_from('<BxHH', rec, 9 + 6 * k) for k in range(3)) if tag == 0x29}
    unlocked = {(w['npc'], w['items'][0]['id']): i for i, ways in enumerate(canteen['unlocks']) for w in ways if w['kind'] == 'request'}
    for i in range(struct.unpack_from('<I', t, 4)[0]):
        r = t[8 + 36 * i: 8 + 36 * (i + 1)]
        assert i + 1 in spoken, i + 1
        who = npc[struct.unpack_from('<I', r, 0)[0]]
        wants = [(x, n) for x, n in (struct.unpack_from('<HH', r, 20 + 4 * k) for k in range(3)) if x]
        ing = unlocked.get((who, wants[0][0]))
        for x, n in wants:
            e = {'npc': who, 'qty': n}
            if ing is not None:
                e['ingredient'], e['ingredientName'] = ing, canteen['ingredients'][ing]
            use(x).setdefault('requests', []).append(e)

    spent = {m[0] for mats in costs for m in mats if len(m) > 2}
    itm = open(rom + 'table/itemData.itm', 'rb').read()
    for i in range(struct.unpack_from('<I', itm, 4)[0]):
        r = itm[8 + 44 * i: 8 + 44 * (i + 1)]
        kinds = [categories[c] for c in struct.unpack_from('<8H', r, 28) if c and categories[c] in spent]
        if i in listed and kinds:
            assert r[27], i
            use(i)['points'] = {'each': r[27], 'kinds': list(dict.fromkeys(kinds))}
    assert not {i for i in out if i not in listed}, [i for i in out if i not in listed]
    counted = {k for i in out.values() for k in i.get('points', {}).get('kinds', [])}
    assert counted == spent, spent - counted
    write('item-uses.json', {str(i): out[i] for i in sorted(out)})
    print('  items asked for by quests', sum('quests' in u for u in out.values()), 'by villagers',
          sum('requests' in u for u in out.values()), 'worth points', sum('points' in u for u in out.values()))
