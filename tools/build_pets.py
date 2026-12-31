"""public/data/pet-costumes.json: Moofy's and Poogie's 40 costumes and how each is obtained (Raven, 2026-12-30: "build the
Pet Costumes tab"). Called by build_data.py.

Names: eng/table/Lb_PetMsg_eng.gmd 20-59, costume 0-39: 0-5 Moofy's, 6-39 Poogie's. A costume is owned when its bit of
save+0x994 is set. What sets the bits:
  with the pet        0x6bc868, by the village (byte +0x4c)
  the Trader          table/lobby/tradeLimitedClothList.tlil, 8-byte rows [u16 costume, u16 downloaded, u32 points]. A
                      downloaded one is only listed once its bit of save+0xf54 is set (0x7a50d8)
  talking             rNpcTalkData's mAction2 = 22 with the costume in mAction2Param2 (0x24738c -> 0x3eed1c); the records
                      and their conditions are described in build_canteen.py. Tag 11 is a quest cleared (its first value
                      adds to the number: FIXED), 41 a Villager Request fulfilled. Who speaks is the client of the quests
                      the NPC's own script asks about.
  the pet itself      npc_011 (Moofy) and npc_012 (Poogie) speak once the village chief's thanks set a talk flag: 33 the
                      Bherna Chief at Village progress 6, 159 / 209 / 259 the other chiefs after 504 / 508 / 510
  something opening   the Rife Roast (Village progress 4), the Meownster Hunters (Village 3 or Hub 2), their hot air balloon
                      (Village 7 or Hub 5: 0x1c8758), the trade carts (0x3ea27c) and the Tanzia Fish Market (0x3ea420,
                      table 0x1624670). A record's bytes +7 / +8 are the Village / Hub progress; either is enough
                      (0x243b1c). The quests behind each step are build_canteen.progress_quests().
  the Palico Dojo     0x75b3cc: its menu opens and a Training Codex was ever obtained. The menu is told by its three
                      training books and its help text.
"""
import struct

import build_canteen

ROM = build_canteen.ROM
FIXED = {10002: 10000, 10003: 100000, 10004: 40000}
MOOFY = range(6)
WITH_PET = {0: 'Bherna', 6: 'Kokoto', 19: 'Pokke', 23: 'Yukumo'}
AFTER_QUEST = {7: 407, 22: 10421, 9: 10124, 14: 10220, 15: 10317, 33: 10653, 4: 11329, 5: 10768, 37: 41811}
SPEAKER = {37: 'Pub Manager'}                                   # not the quest's client
AFTER_CHIEF = {13: (504, 'Kokoto'), 11: (508, 'Pokke'), 17: (510, 'Yukumo')}
JUMBO_REQUEST = 9
TRAINING_CODEX = 2634


def build(gmd, write, quest_info):
    names = gmd('Lb_PetMsg_eng.gmd')[20:60]
    npc = gmd('NpcName_eng.gmd')
    item = gmd('itemData_eng.gmd')
    how = {}

    def quest(no):
        return {'quest': no, **{k: quest_info[no][k] for k in ('title', 'category', 'stars')}}

    def say(costume, *parts):
        assert costume not in how, costume
        how[costume] = [{'text': p} if isinstance(p, str) else p for p in parts]

    for c, village in WITH_PET.items():
        say(c, f'Comes with {"Moofy" if c in MOOFY else "Poogie"} in {village}.')

    t = open(ROM + 'table/lobby/tradeLimitedClothList.tlil', 'rb').read()
    for i in range(struct.unpack_from('<I', t, 4)[0]):
        c, downloaded, points = struct.unpack_from('<HHI', t, 8 + 8 * i)
        say(c, f'Trade {points:,} Wycademy Points for it at the Trader, under Limited Goods, Pet Costumes.'
            + (' It is only listed once downloaded.' if downloaded else ''))

    # What each talking record asks for, checked against the conditions above.
    asks = {}
    for name, d in build_canteen.arc_file(build_canteen.TALK_ARC, 'rNpcTalkData'):
        recs = [d[8 + 37 * i: 45 + 37 * i] for i in range(struct.unpack_from('<I', d, 4)[0])]
        for i, r in enumerate(recs):
            action, _, c = struct.unpack_from('<3H', r, 31)
            if action == 22:
                head = next(recs[k] for k in range(i, -1, -1) if recs[k][5])
                tags = [struct.unpack_from('<BxHH', head, 9 + 6 * k) for k in range(3)]
                asks.setdefault(c, set()).update((g, b + FIXED.get(a, 0)) for g, a, b in tags if g in (0x0b, 0x29))

    for c, q in AFTER_QUEST.items():
        assert asks[c] == {(0x0b, q)}, c
        say(c, 'Clear ', quest(q), f', then talk to the {SPEAKER.get(c) or quest_info[q]["client"]}.')
    say(38, 'Clear ', quest(1005), f', then talk to the {quest_info[1005]["client"]}.')
    say(25, 'Clear ', quest(10712), ', talk to the Palico Armory in Bherna, then to the one in Yukumo.')

    assert asks[8] == {(0x29, JUMBO_REQUEST)}
    d = build_canteen.arc_file(build_canteen.COMMON_ARC, 'rTradeDeliveryList')[0][1]
    r = d[8 + 36 * (JUMBO_REQUEST - 1):][:36]
    parts = ["Fulfill the Jumbo Chief's Villager Request at the Trader ("]
    for k in range(3):
        x, n = struct.unpack_from('<HH', r, 20 + 4 * k)
        if x:
            parts += [', '] * (k > 0) + [{'text': item[2 * x], 'to': f'items/{x}'}, f' ×{n}']
    assert npc[struct.unpack_from('<I', r, 0)[0]] == 'Jumbo Chief'
    say(8, *parts, '), then talk to the Jumbo Chief.')

    step = build_canteen.progress_quests()
    first, second = step['Village', 6]
    say(1, 'Clear ', quest(first), ' and ', quest(second), ', talk to the Bherna Chief, then to Moofy.')
    for c, (q, village) in AFTER_CHIEF.items():
        say(c, 'Clear ', quest(q), f', talk to the {village} Chief, then to Poogie in {village}.')

    def opened(c, what, quests, then):
        listed = []
        for i, q in enumerate(quests):
            listed += [', ' if i < len(quests) - 1 else ' or '] * (i > 0) + [quest(q)]
        say(c, 'Clear ', *listed, f' to {what}, then ', *then)

    V, H = (lambda n: step['Village', n][0]), (lambda n: step['Hub', n][0])
    canteen = ['talk to the chef at the ', {'text': 'Canteen', 'to': 'canteen'}, '.']
    liaison, neko = ['talk to the Meownster Hunters Liaison.'], ['talk to Neko at the Trader.']
    opened(24, 'unlock the Rife Roast', [V(4)], canteen)
    opened(29, 'open the Meownster Hunters', [V(3), H(2)], liaison)
    opened(32, "get the Meownster Hunters' hot air balloon", [V(7), H(5)], liaison)
    opened(20, 'get a second trade cart', [100505, H(4), 1005], neko)
    opened(21, 'get a third trade cart', [100603, H(5), 1005], neko)
    opened(10, 'open the Tanzia Fish Market', [100405, H(4), 1005], neko)
    say(18, 'Get a ', {'text': item[2 * TRAINING_CODEX], 'to': f'items/{TRAINING_CODEX}'}, ', then open the Palico Dojo menu.')

    assert sorted(how) == list(range(40)), sorted(set(range(40)) - set(how))
    assert set(asks) == set(AFTER_QUEST) | set(AFTER_CHIEF) | {38, 25, 8, 1, 24, 29, 32, 20, 21, 10}
    write('pet-costumes.json', [{'id': i, 'name': names[i], 'pet': 'Moofy' if i in MOOFY else 'Poogie', 'how': how[i]}
                                for i in range(40)])
    print('  pet costumes', len(how))
