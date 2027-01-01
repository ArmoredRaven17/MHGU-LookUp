"""The Palico Ranch: the Palico Dojo, the Meownster Hunters and the Trader's carts and goods -> public/data/ranch.json.
Called by build_data.py. Decoded 2027-01-01 from the game's tables and the code that reads them.

Conditions are {quests: [[quest id, all of them], any one set is enough], talk?: {npc, quests?: [all of them]}}; an empty one
is open from the start. The Village and Hub counters behind them (save+0x3e0 / +0x3e2) are turned into quests by
build_canteen.progress_quests(): a counter takes a step once every quest of it is cleared.

THE PALICO DOJO (menu 0x758000-0x76a200, settled after a quest by 0x25bdd0). Open from the first quest finished with a
Palico hired (0x38b238 sets bit 1 of save+0x95c). Costs are Wycademy Points:
- Lessons: one Master, up to three Students, done after one quest. A Support Move costs its gauge x 100, a Palico Skill its
  Memory x 100, 100 at the least (0x762ff4); the number of Students does not change it. Forgetting is free.
- Special Training, three Palicoes at once (the 16-byte records at save+0x48a88: palico, item, kind, .., rounds left, rounds):
  0 Intense Training, 100 a round, one round a quest. Round n pays row n of otomo/ot_train_param (rOtTrainParam in
    loc/arc/resident.arc, u16 [no item, Training Guide, Codex, Compendium, Enthusiasm spent]), times a tenth of the Palico's
    Level where that is over 1 (0xe7ac0). Rounds allowed: 2 + 2 x the Enthusiasm step (0x769630; steps 25/50/75/99, 0xe8224).
  1 Catnap, free, Enthusiasm back to full after one quest (0x25c190).
  2 Meditation, free, moves the target one place along the list a quest (0x25c1a4, 0x766438).
  3 Change Support/Skill, one quest: 500 for a Support Move, 300 for a Palico Skill (0x768fd4). The new one is random;
    a Felyne Codex lets you pick it.

THE MEOWNSTER HUNTERS (table/MonNyan*.*, each f32 1.0, u32 count, packed rows; locales in the order Forest, Desert, Tundra,
Wetlands, Coast, Volcano, 0x1ba1bc). progress 1-11 comes from the counters (0x1c8758 -> STEPS), locales open by 0x1a95b8.
- Every circle is one kind of material and has that kind's colour (0x1ba234, main.rodata 0x161f7f8); a Palico's colour is its
  Support Bias's (0x1ba020, main.rodata BIAS_COLOR). The colours themselves are built at 0x1b9ec0. A circle a Palico covers
  gives one item, two when the colours match (0x1aaba8), and a match also raises its experience (mColorBonus, 0x1c8840).
- kinds: MonNyanReward<kind>.mri, row locale x 6 + rank x 2 + (1 on a RARE expedition): six [u32 item, u8 quantity, u8 percent].
  Item 8 stands for the scrap of MonNyanCommonMaterial [level 0-4][rank]. Certain1 and Certain2 are rolled once each for
  every Palico sent, whatever it covers (0x1aa6a0).
- main: MonNyanAdventItem.mai [locale x 3 + rank], the item each kind is shown by. weights: MonNyanLotAdvent.mla.
- targets: MonNyanLotEnemy.mle [monster, level, colour, ranks it is NOT in (bits), weight]; one is only ever drawn once slain
  or captured in a quest of that rank (0x1abf38; the bit is set at 0x38d1dc). Level 3 comes later than 1 (LEVELS).
  Their circle gives MonNyanRewardEnemy.mre [monster][rank], three [item, quantity, percent].
- secret: MonNyanRewardSecret.mrs [locale][rank], the extra circle of a RARE expedition.
- rare / warning: MonNyanLotCommon.mlc by progress, the chance one of a rank's locales is RARE / WARNING.
- cost: MonNyanVillagePoint.mvp [rank x 5 + level][locale].

THE TRADER (uUITradeCenter 0x79a800-0x7a7000, settled after a quest by 0x1952dc):
- contacts: table/lobby/tradeItemList.tril, rows 5-27 the items to order and their points, one column a contact. An item is
  listed once you have ever had one (0x193fc0). Rows 0-4 are what else comes back: 0 the filler for a failed roll, 1 and 2 the
  two bonuses (2 once the contact's second condition holds, main.rodata 0x161ebdc), 3 and 4 the same two for Kinsect feed.
- rolls: tradeLotList.trll by the Palico's Enthusiasm [rolls, _, percent, bonus 1 percent, bonus 2 percent ..] left as read.
- goods: tradePointItemList.tpil [u16 item, u16 key, u32 points]: three stocks (keys 0, 3, 7), one of them out at a time, drawn
  after each quest. special: tradePointItemSpList.tpil, all of them once unlocked. keys: 0x56069c (KEYS).
- carts 0x3ea27c, contacts' markets 0x3ea420 (main.rodata 0x1624670).
"""
import struct, sys

sys.path.insert(0, 'C:/MHGU-RE/offline/decode/lib')
import mh                                         # noqa: E402

import build_canteen                              # noqa: E402

ROM = build_canteen.ROM
LOCALE_TEXT = [3, 5, 6, 4, 7, 8]                  # Lb_MonnyanMsg, in table order
KINDS = ['Insect', 'Fish', 'Grass', 'Mushroom', 'Nuts', 'Bone', 'Honey', 'Stone', 'Bait']
KIND_COLOR, BIAS_COLOR = [6, 4, 3, 1, 0, 7, 2, 5, 6], [2, 0, 4, 6, 3, 1, 5, 7]
RGB = ['c80000', 'c86e00', 'ffff00', '00d250', '0000ff', 'd2d2d2', 'cd32f0', '232323', '7f7f7f']
SECRET_COLOR = 5
SCRAP = 8
# progress -> the Village / Hub counter that reaches it (0x1c8758)
STEPS = {1: (3, 2), 2: (4, 3), 3: (5, None), 4: (6, 4), 5: (7, 5), 6: (9, 6), 7: (10, 7), 8: (None, 10), 9: (None, 11),
         10: (None, 12), 11: (None, 13)}
# locale opens at progress, by rank; level n of a target is drawn from progress, by rank
OPENS = [[1, 5, 8], [1, 5, 8], [1, 5, 8], [1, 5, 8], [2, 6, 9], [3, 6, 9]]
LEVELS = [[1, 2, 3, 4], [5, 5, 6, 7], [8, 9, 10, 11]]
TRADE_TEXT = 22                                   # Lb_TradeShopMsg: the four contacts
# a contact opens by / its second bonus by: (Village, Hub) counters or quests
SECOND = [(3, 2), (4, 2), (5, 3), (6, 4)]
MARKETS = [[], [100202, 4, 1005], [100306, 4, 1005], [100405, 4, 1005]]   # a quest, a Hub counter or the last Village quest
CARTS = [[], [100505, 4, 1005], [100603, 5, 1005]]
# goods' unlock keys: (Village, Hub) counters, then who must have been talked to and the quest he waits for
KEYS = {0: None, 2: (3, 2), 3: (4, 2), 4: (5, 3), 5: (8, 5), 6: (9, 6), 7: (None, 8),
        8: (None, 8, 'Bherna Chief', ('Village', 6)), 9: (None, 8, 'Bath Cattendant', None),
        10: (None, None, 'Bherna Chief', 621), 11: (None, None, 'Kokoto Chief', 639),
        12: (None, None, 'Pokke Chief', 640), 13: (None, None, 'Yukumo Chief', 641),
        14: (None, 9), 15: (None, 10), 16: (None, 11), 17: (None, None, 'Soaratorium Gal', 1005),
        18: (None, None, 'Pub Manager', 11432)}
GRATUITY, TRAINING, FELYNE_CODEX = [2630, 2631, 2632], [2633, 2634, 2635], 2636


def table(path, form):
    with open(ROM + 'table/' + path, 'rb') as f:
        d = f.read()
    n, size = struct.unpack_from('<I', d, 4)[0], struct.calcsize(form)
    assert len(d) >= 8 + n * size, path
    return [list(struct.unpack_from(form, d, 8 + size * i)) for i in range(n)]


def build(gmd, write, quests):
    step = build_canteen.progress_quests()
    known = {q['id'] for q in quests}

    def need(village=None, hub=None, npc=None, after=None):
        ids = [step[side, n] for side, n in (('Village', village), ('Hub', hub)) if n]
        out = {'quests': ids}
        if npc:
            wait = step[after] if isinstance(after, tuple) else [after] if after else []
            out['talk'] = {'npc': npc, **({'quests': wait} if wait else {})}
        assert {q for s in ids for q in s} <= known
        return out

    def ways(row):
        return {'quests': [step['Hub', q] if q < 20 else [q] for q in row]}

    def lots(row):
        cells = [row[i:i + 3] for i in range(0, len(row), 3)]
        return [c for c in cells if c[0] and c[2]]

    # ── Meownster Hunters
    text, bias = gmd('Lb_MonnyanMsg_eng.gmd'), gmd('CommonMsg_eng.gmd')[105:113]
    reward = {k: table(f'MonNyanReward{k}.mri', '<' + 'IBB' * 6) for k in KINDS + ['Certain1', 'Certain2']}
    main, weight = table('MonNyanAdventItem.mai', '<9I'), table('MonNyanLotAdvent.mla', '<9B')
    enemy, secret = table('MonNyanLotEnemy.mle', '<' + 'IIIBB' * 6), table('MonNyanRewardSecret.mrs', '<3I')
    prize = {r[0]: [lots(r[1 + 9 * k: 10 + 9 * k]) for k in range(3)]
             for r in table('MonNyanRewardEnemy.mre', '<I' + 'IBB' * 9)}
    cost, chance = table('MonNyanVillagePoint.mvp', '<6H'), table('MonNyanLotCommon.mlc', '<9B')
    assert len(main) == 18 and len(weight) == 6 and all(len(r) == 36 for r in reward.values())
    locales = []
    for l in range(6):
        ranks = []
        for r in range(3):
            row = l * 6 + r * 2
            targets = []
            for e in enemy:
                em, level, color, absent, points = e[l * 5: l * 5 + 5]
                if em and not absent >> r & 1:
                    targets.append({'monster': f'em{em:03d}_00', 'level': level, 'color': color, 'weight': points, 'items': prize[em][r]})
            ranks.append({'opens': need(*STEPS[OPENS[l][r]]), 'cost': [cost[r * 5 + k][l] for k in range(5)],
                          'main': main[l * 3 + r],
                          'kinds': {k: [lots(reward[k][row + rare]) for rare in (0, 1)] for k in reward},
                          'targets': targets, 'secret': secret[l][r]})
        locales.append({'name': text[LOCALE_TEXT[l]], 'weights': weight[l], 'ranks': ranks})
    hunters = {'locales': locales, 'kindColors': dict(zip(KINDS, KIND_COLOR)), 'secretColor': SECRET_COLOR, 'rgb': RGB,
               'bias': [{'name': b, 'color': c} for b, c in zip(bias, BIAS_COLOR)], 'scrapItem': SCRAP,
               'scraps': table('MonNyanCommonMaterial.mcm', '<3I'),
               'chances': [{'rare': c[:3], 'warning': c[3:6]} for c in chance]}

    # ── Trader
    shop, item = gmd('Lb_TradeShopMsg_eng.gmd'), table('lobby/tradeItemList.tril', '<8H')
    assert len(item) == 28
    contacts = []
    for c in range(4):
        pick = lambda rows: [r[2 * c: 2 * c + 2] for r in rows if r[2 * c]]
        contacts.append({'name': shop[TRADE_TEXT + c], 'opens': ways(MARKETS[c]), 'orders': pick(item[5:]),
                         'filler': pick(item[:1]), 'bonus': pick(item[1:3]), 'feedBonus': pick(item[3:5]),
                         'second': need(*SECOND[c])})
    goods = lambda name: table('lobby/' + name, '<HHI')
    stock = goods('tradePointItemList.tpil')
    trader = {'contacts': contacts,
              'carts': [ways(cart) for cart in CARTS],
              'gratuity': GRATUITY, 'rolls': table('lobby/tradeLotList.trll', '<8B'),
              'goods': [{'opens': need(*(KEYS[k] or ())), 'items': [[i, p] for i, key, p in stock if key == k and i]}
                        for k in (0, 3, 7)],
              'special': [[i, p, need(*(KEYS[k] or ()))] for i, k, p in goods('tradePointItemSpList.tpil') if i and k != 1]}
    assert sum(len(g['items']) for g in trader['goods']) == sum(1 for i, _, _ in stock if i)

    # ── Palico Dojo
    d, entries = mh.arc_entries(ROM + 'loc/arc/resident.arc')
    x = next(mh.arc_extract(d, e) for e in entries if e[1] == mh.thash('rOtTrainParam'))
    exp = [list(struct.unpack_from('<5H', x, 8 + 10 * i)) for i in range(struct.unpack_from('<I', x, 4)[0])]
    dojo = {'exp': [r[:4] for r in exp], 'training': TRAINING, 'retrain': FELYNE_CODEX,
            'cost': {'round': 100, 'move': 500, 'skill': 300, 'lesson': 100}, 'text': gmd('Lb_OtDoujoMsg_eng.gmd')[:10]}

    write('ranch.json', {'dojo': dojo, 'hunters': hunters, 'trader': trader})
    print('  ranch', sum(len(c['orders']) for c in contacts), 'orders,', len(trader['special']), 'special goods')
