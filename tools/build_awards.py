"""public/data/awards.json and public/icons/award/N.png: the Guild Card's 132 Awards (Raven, 2026-12-30: "Did we decode
the guild card awards? ... we'll need an Awards tab"). Called by build_data.py.

Names and descriptions: eng/table/GC_Medal_eng.gmd (132 names, then 132 descriptions). Award 100's description is the
player's own play time and rank, so its placeholders are left out.
Icons: eng/GUI/99_texture/HD_lby_deco_BM_MQ_NOMIP (awards 0-99) and HD_lby_deco2_BM_MQ_NOMIP (100-131), 48-pixel cells,
ten to a row, in award order.
Categories: 0x162c58, which announces an award, picks "Earned all %s Awards!" by id range from CommonMsg_eng:
0-29 Wycademy, 30-54 + 100, 101 Bherna, 55-69 Kokoto, 70-84 Pokke, 85-99 Yukumo, 102-131 the Soaratorium.

How each is earned is read from the code that grants it. An award is owned when bit N of save+0xc28 is set; the checks run
after quests (0x3eb3b8), on the way into the village (0x3ee108) and at the counters concerned (0x3f1144, 0x3f0864 ...).
  quests cleared        0x523084(save+0x42c, quest)
  quest groups          save+0xc70 bit G: every quest of group G is cleared. 0x3f0cf0 sets the bits for the groups
                        0x3b7bc0 puts the quest in, and that function is run here under the emulator for every quest of
                        rQuestGroup. 46 / 78 also ask for Rank A or better, 47 / 79 for Rank S (the switch in 0x3f0cf0).
                        Four Village 3★ quests exist twice with the same text (rQuestGroup's first attribute, 47-54):
                        0x3b18b8 pairs them and 0x3b18dc leaves the second out of the count, so either copy will do.
  crowns                0x3f29c4 (small) / 0x3f2bc4 (large): how many of the monster log's entries hold one. Run here to
                        read which monsters they look at. Small asks for size class 3, large for class 1 or 2
                        (0x67254), so a silver large crown counts.
  captures              0x3f0ebc: more than 58 of the entries it looks at
  hunts by class        0x3f28b8(class, n): the class byte of the table at 0x1627190 (16-byte rows: +4 monster, +6 class)
  hyper monsters        0x5237a8: bits of save+0xd6c, one per row of 0x16258d4; it skips six (HYPER_SKIP)
  hunts of one monster  0x5260b4; 0x55ef8c sums the three Fatalis
  a locale's quests     0x525628: the locale's two counters, +1 per quest cleared there (0x38de4c)
  requests              0x3f2298: 100 of the 183 rActivityData records done; 0x3f2340: every one but record 0x75, which
                        has no text and is not in the log
  Hunter Arts           0x523664 any / 0x5236fc all of the three Arts a village has in the tables at 0x15922d8..f8
  ingredients           0x1a6110(kind, n), 0x1a60b0(n)
  weapon / armor level  the smithy (0x700334) sets a bit per weapon type and per armor slot when the piece reaches
                        mMaxLv, and another per weapon type at mMaxLv + mMaxLvForLimit, the Ultimate Form
  Palicoes              0x262964: levels 50 and 99 (the stored level is the shown one - 1); 0x25e3d4 the Support Bias hired;
                        0x25dec0 the capacity; 0x25bdd0 +1 per Palico trained when a quest ends
  Prowler               three u16 of the Guild Card's weapon-use rows (+0x8f6, +0x914, +0x932), summed
  the footbath          0x70bd8c: eleven talk flags
  the sword (award 73)  progress flag 209, set by page 48 of npc_201_td (the Pokke Chief) once quest 508 is cleared
  the pets' tricks      0x6d0a7c: the action a pet does at certain spots of a village sets the village's bit
  save data             0x3e9910: award 100 for a save carried over (the log's "Transferred Monster Hunter Generations
                        save data!"), 101 for a new one ("Welcome to the world of Monster Hunter!")
"""
import os
import re
import shutil
import struct
import sys
import tempfile

import build_canteen

EXEFS = 'C:/MHGU-ROM/exefs'
ROM = 'C:/MHGU-ROM/romfs/nativeNX/'
os.environ.setdefault('MHGU_EXEFS', EXEFS)
sys.path.insert(0, 'C:/MHGU-Extract/build/arm')
sys.path.insert(0, 'C:/MHGU-Extract')

RODATA = 0x13EF000
VILLAGES = ['Bherna', 'Kokoto', 'Pokke', 'Yukumo']      # the Hunter's Notes' names and order
NPC_POKKE_CHIEF = 58                                    # NpcName_eng
HYPER_SKIP = {0, 6, 8, 12, 16, 18}                      # 0x5237a8: even rows whose half is a set bit of 0x359


class Reader:
    """The game's own code and tables, for the lists an award counts over."""

    def __init__(self):
        import emu
        self.emu = emu
        self.ro = open(EXEFS + '/main.rodata', 'rb').read()

    def at(self, fmt, va):
        return struct.unpack_from(fmt, self.ro, va - RODATA)

    def machine(self, stubs):
        """A fresh machine with `stubs` {address: fn(uc) -> r0} standing in for the calls that would need a save."""
        from unicorn import UC_HOOK_CODE
        from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0
        e = self.emu.Emu()
        for f in self.emu.init_array():
            e.call(f)

        def hook(fn):
            def h(uc, *_):
                uc.reg_write(UC_ARM_REG_R0, fn(uc))
                uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))
            return h
        for a, fn in stubs.items():
            e.uc.hook_add(UC_HOOK_CODE, hook(fn), begin=a, end=a)
        return e

    @staticmethod
    def objects(e, gots):
        """Zeroed objects behind these globals; returns {got: address}."""
        base, out = e.heap + 0x100000, {}
        for k, g in enumerate(gots):
            out[g] = base + 0x1000 + 0x40000 * k
            e.poke32(base + 4 * k, out[g])
            e.poke32(g, base + 4 * k)
        return out

    def quest_groups(self, quests):
        """({group: {quest, ...}} from 0x3b7bc0, {second copy: first copy} from 0x3b18b8 / 0x3b18dc).
        `quests`: the quest files' own records, by number."""
        from unicorn.arm_const import UC_ARM_REG_R1
        rec = {}

        def quest_file(uc):
            q = quests.get(uc.reg_read(UC_ARM_REG_R1))
            if not q:
                return 0
            uc.mem_write(rec['row'], struct.pack('<IIIBBBB', 0, q['mIndex'], q['mQuestNo'], q['mQuestType'],
                                                 q['mRequestVillage'], q['mQuestLv'], q['mMonsterLv']))
            return rec['res']
        e = self.machine({0x523084: lambda uc: 0, 0x3b9ac4: quest_file, 0x507c5c: lambda uc: 1})
        gots = (0x1831c54, 0x1831ae0, 0x1831cb4, 0x183380c, 0x1831eec)
        o = self.objects(e, gots)
        free = max(o.values()) + 0x40000
        table, row, me, rec['res'], rec['row'] = (free + 0x1000 * k for k in range(5))
        e.poke32(o[0x1831c54] + 0xb4, table)
        e.poke32(table + 0x64, 1)
        e.poke32(table + 0x6c, row)
        e.poke32(rec['res'] + 0x64, 1)
        e.poke32(rec['res'] + 0x6c, rec['row'])
        e.uc.mem_write(o[0x1831ae0] + 0x4c, b'\1\0')         # standing in a village
        g = build_canteen.arc_file(build_canteen.COMMON_ARC, 'rQuestGroup')[0][1]
        out, pairs = {}, {}
        for i in range(struct.unpack_from('<I', g, 4)[0]):
            no, a, b, c = struct.unpack_from('<IBBB', g, 8 + 7 * i)
            if not no:
                continue
            if e.call(0x3b18b8, (0, a)):
                pairs.setdefault(e.call(0x3b18b8, (0, a)), {})[e.call(0x3b18dc, (0, a))] = no
            e.uc.mem_write(row, struct.pack('<IIBBBB', 0, no, a, b, c, 0))
            e.uc.mem_write(me, b'\0' * 0x1000)
            e.poke32(me + 0xd68, no)
            e.uc.mem_write(me + 0x1f3, b'\xff' * 8)
            e.call(0x3b7bc0, (me,))
            assert not e.fault, (no, e.fault)
            for k in bytes(e.uc.mem_read(me + 0x1f3, 8)):
                if k != 0xff:
                    out.setdefault(k, set()).add(no)
        return out, {p[1]: p[0] for p in pairs.values()}

    def log_monsters(self, fn, args, asks):
        """The monsters one of the monster-log counts looks at: those it passes to `asks`."""
        from unicorn.arm_const import UC_ARM_REG_R1
        seen = []
        e = self.machine({asks: lambda uc: seen.append(uc.reg_read(UC_ARM_REG_R1)) or 0})
        self.objects(e, (0x183380c, 0x1831b04, 0x1831aec, 0x1831cb4))
        e.call(fn, args)
        assert not e.fault, (hex(fn), e.fault)
        return seen

    def class_monsters(self, cls, log):
        rows = [self.at('<IHB', 0x1627190 + 16 * i) for i in range(0x7b)]
        return [m for m in log if any(r[1] == m and r[2] == cls for r in rows)]

    def hyper(self, *ranges):
        rows = self.at('<31H', 0x16258d4)
        return [rows[i] for lo, hi in ranges for i in range(lo, hi + 1) if i not in HYPER_SKIP]


def build(gmd, write, quests, files, monsters, arts, out_root):
    """quests: quests.json's list; files: the quest files' records by number; monsters: {em id: name}; arts: arts.json's."""
    rd = Reader()
    text = gmd('GC_Medal_eng.gmd')
    common = gmd('CommonMsg_eng.gmd')
    names, descs = text[:132], text[132:264]
    by_no = {q['id']: q for q in quests}
    groups, copies = rd.quest_groups(files)
    assert len(copies) == 4 and all(by_no[a]['title'] == by_no[b]['title'] for a, b in copies.items())

    # ── the pieces a condition is written in: plain text, or text with a link ──
    def quest(no):
        q = by_no[no]
        return {'quest': no, 'title': q['title'], 'category': q['category'], 'stars': q['stars']}

    def em(m):
        return f'em{m & 0xff:03d}_{m >> 8:02d}'

    def monster(m):
        return {'text': monsters[em(m)], 'to': f'monsters/{em(m)}'}

    def award(n):
        return {'text': names[n], 'to': f'awards/{n}'}

    def art(i):
        name = next(a['name'] for a in arts if a['id'] == i)
        base = re.sub(r' I+$', '', name)
        first = next(a['id'] for a in arts if re.sub(r' I+$', '', a['name']) == base)
        return {'text': name, 'to': f'arts/{first}'}

    def series(parts, last):
        out = []
        for i, p in enumerate(parts):
            if i:
                out.append(f' {last} ' if i == len(parts) - 1 else ', ')
            out.append(p)
        return out

    how = {}

    def say(n, *parts, quests=(), monsters=()):
        assert n not in how, n
        how[n] = {'how': [p if isinstance(p, dict) else {'text': p} for p in parts]}
        if quests:
            how[n]['quests'] = [quest(q) for q in quests]
        if monsters:
            how[n]['monsters'] = [monster(m) for m in monsters]

    # ── quests ──
    def rank(n, words, gs, *stars):
        """Every quest of these ranks; the quests the game does not count are named."""
        counted = set().union(*(groups[g] for g in gs))
        listed = {q['id'] for q in quests if (q['category'], q['stars']) in stars}
        assert counted <= listed, (n, counted - listed)
        left = sorted(listed - counted)
        twice = [q for q in copies.values() if q in counted]
        say(n, f'Clear all {words} Quests, Prowler Quests included' + (', except these:' if left else '.')
            + (f' {len(twice)} of them are listed twice under the same title; either copy counts:' if twice else ''),
            quests=left or twice)
        assert not (left and twice)

    def stars(side, *s):
        return [(side, f'{x}★') for x in s]
    rank(0, 'Village 1★ and 2★', (13, 14), *stars('Village', 1, 2))
    rank(1, 'Village 3★ and 4★', (15, 16), *stars('Village', 3, 4))
    rank(2, 'Village 5★ and 6★', (17, 18), *stars('Village', 5, 6))
    rank(3, 'Hub 1★, 2★ and 3★', (19, 20, 21), *stars('Hub', 1, 2, 3))
    rank(4, 'Hub 4★ and 5★', (22, 23), *stars('Hub', 4, 5))
    rank(5, 'Hub 6★ and 7★', (24, 25), *stars('Hub', 6, 7))
    say(6, 'Earn ', *series([award(k) for k in range(6)], 'and'), '.')
    rank(109, 'Village 7★', (58,), *stars('Village', 7))
    rank(110, 'Village 8★', (59,), *stars('Village', 8))
    rank(111, 'Village 9★ and 10★', (60, 61), *stars('Village', 9, 10))
    rank(112, 'Hub G1★ and G2★', (66, 67), *stars('Hub', 'G1', 'G2'))
    rank(113, 'Hub G3★', (68,), *stars('Hub', 'G3'))
    rank(114, 'Hub G4★', (69,), *stars('Hub', 'G4'))
    for n, g, ask in ((10, 45, ''), (11, 46, ' with Rank A or higher'), (12, 47, ' with Rank S'),
                      (117, 78, ' with Rank A or higher'), (118, 79, ' with Rank S')):
        say(n, f'Clear these {len(groups[g])} Arena Quests{ask}:', quests=sorted(groups[g]))
    for k, n in enumerate((33, 57, 72, 87)):
        q = sorted((groups[41 + k] | groups[49 + k]) - set(copies))
        twice = [by_no[c]['title'] for c in copies.values() if c in q]
        say(n, f'Clear these {len(q)} Quests' + ''.join(f' ("{t}" is listed twice; either copy counts)' for t in twice) + ':',
            quests=q)
    for n, no in {15: 40110, 16: 40210, 17: 40710, 18: 40310, 19: 40510, 20: 40910, 21: 40410, 22: 40810, 23: 40610,
                  24: 41010, 25: 41110, 26: 41210, 119: 41315, 120: 41415, 121: 41515, 122: 41615, 123: 41715,
                  124: 41815, 31: 601, 34: 621, 55: 504, 59: 639, 70: 508, 74: 640, 85: 510, 89: 641, 102: 1005,
                  103: 1039, 105: 11319, 107: 41811}.items():
        say(n, 'Clear ', quest(no), '.')
    say(125, 'Earn ', *series([award(k) for k in range(119, 125)], 'and'), ', and clear these Quests:',
        quests=[40115, 40215, 40715, 40315, 40515, 40915, 40415, 40815, 40615, 41015, 41115, 41215])
    say(30, 'Unlock Village 2★ Quests.')
    for n, m in ((32, 1), (56, 2), (71, 3), (86, 4), (126, 24)):
        name = re.search(r'mastered the (.+)\.', descs[n].replace('\n', ' '))[1]
        say(n, 'Clear 20 quests in the ', {'text': name, 'to': f'gathering/{m}'}, '.')
    say(54, 'Clear 100 quests as a Prowler.')
    say(73, 'Clear ', quest(508), f', then talk to the {gmd("NpcName_eng.gmd")[NPC_POKKE_CHIEF]}.')

    # ── monsters ──
    crowns = rd.log_monsters(0x3f29c4, (99,), 0x55ebcc)
    assert crowns == rd.log_monsters(0x3f2bc4, (99,), 0x55ebcc) and len(crowns) == 79
    for n, need, size in ((7, 66, 'small crown'), (8, 66, 'large crown, silver or gold,'),
                          (115, 79, 'small crown'), (116, 79, 'large crown, silver or gold,')):
        say(n, f'Get a {size} for ' + (f'{need} of these {len(crowns)} monsters:' if need < len(crowns)
                                       else f'all {need} of these monsters:'), monsters=crowns)
    captured = rd.log_monsters(0x3f0ebc, (), 0x55edac)
    say(9, f'Capture 59 of these {len(captured)} monsters:', monsters=captured)
    keys = {v: k for k, v in (rd.at('<II', 0x1594ca4 + 8 * i) for i in range(0x89))}
    log = [keys[i] for i in rd.at('<87I', 0x161e05c)]
    for n, cls, need, plural in ((13, 13, 8, 'Elder Dragons'), (35, 10, 7, 'Brute Wyverns'), (60, 11, 15, 'Flying Wyverns'),
                                 (75, 5, 10, 'Fanged Beasts'), (90, 8, 5, 'Leviathans')):
        ms = rd.class_monsters(cls, log)
        say(n, f'Hunt {need} of these {len(ms)} {plural}:', monsters=ms)
    for n, need, ranges in ((36, 4, ((0, 4), (25, 25))), (61, 7, ((5, 14), (26, 29))), (76, 3, ((15, 19), (30, 30))),
                            (91, 5, ((20, 24),))):
        ms = rd.hyper(*ranges)
        say(n, f'Hunt {need} of these {len(ms)} monsters as Hyper monsters:' if need < len(ms)
            else f'Hunt all {need} of these monsters as Hyper monsters:', monsters=ms)
    say(14, 'Hunt ', monster(0x54), '.')
    say(106, 'Hunt ', monster(0x58), '.')
    say(108, 'Hunt ', *series([monster(m) for m in (0x0d, 0x10d, 0x20d)], 'or'), '.')

    # ── the villages ──
    for v, (few, many, some, every) in enumerate(((37, 38, 40, 41), (62, 63, 64, 65), (77, 78, 79, 80), (92, 93, 94, 95))):
        say(few, f'Earn 1,000 Contribution Points in {VILLAGES[v]}.')
        say(many, f'Earn 3,000 Contribution Points in {VILLAGES[v]}.')
        three = [art(rd.at('<4I', t)[v]) for t in (0x15922d8, 0x15922e8, 0x15922f8)]
        say(some, 'Learn ', *series(three, 'or'), '.')
        say(every, 'Learn ', *series(three, 'and'), '.')
    say(39, 'Complete 100 Villager Requests.')
    say(129, 'Complete every Villager Request in the Request log.')
    for n, need, kind in ((42, 3, 'vegetable'), (43, 7, 'vegetable'), (66, 3, 'meat'), (67, 7, 'meat'), (81, 3, 'fish'),
                          (82, 7, 'fish'), (96, 1, 'alcohol'), (97, 3, 'alcohol')):
        say(n, f'Collect {need} {kind} ingredient{"s" if need > 1 else ""} for the ', {'text': 'Canteen', 'to': 'canteen'}, '.')
    say(44, 'Collect 31 of the 45 ingredients for the ', {'text': 'Canteen', 'to': 'canteen'}, '.')
    say(130, 'Collect all 45 ingredients for the ', {'text': 'Canteen', 'to': 'canteen'}, '.')
    say(45, 'Get the maximum number of trade carts.')
    say(46, 'Open trade with every market.')
    # The costumes sold only as downloaded extras (3, 28, 35, 36, 39) are skipped by the checks (0x5234ec, 0x523470,
    # 0x523568), so 5 of Moofy's costumes and 30 of Poogie's can count.
    extra = '. Downloaded costumes don\'t count.'
    costumes = {'text': 'costumes', 'to': 'petcostumes'}
    say(47, 'Collect 4 of Moofy\'s ', costumes, extra)
    say(48, 'See Moofy do something a little unusual. It happens at certain spots in Bherna.')
    for n, v in ((69, 'Kokoto'), (84, 'Pokke'), (99, 'Yukumo')):
        say(n, f'See Poogie do something a little unusual in {v}. It happens at certain spots in the village.')
    say(68, 'Collect 10 Poogie ', costumes, extra)
    say(83, 'Collect 20 Poogie ', costumes, extra)
    say(98, 'Collect 28 Poogie ', costumes, extra)
    say(131, 'Collect all of Poogie\'s and Moofy\'s ', costumes, extra)
    say(49, 'Get 10 items from the Moofahs in Bherna.')
    say(58, 'Pull out the Hero\'s Blade in Kokoto.')
    say(88, 'Talk to everyone at the footbath in Yukumo.')
    say(104, 'Trade 2,000 Horns Coins.')

    # ── gear, combining, Palicoes ──
    say(27, 'Make 130 of the 183 combinations on the ', {'text': 'Combo List', 'to': 'combos'}, '.')
    say(28, 'Upgrade a weapon of each of the 14 types to its max level, the last one before its Ultimate Form.')
    say(127, 'Upgrade a weapon of each of the 14 types to its Ultimate Form.')
    say(29, 'Upgrade a head, chest, arms, waist and legs piece to its max level.')
    say(50, 'Raise 5 Palicoes to Lv 50.')
    say(51, 'Hire a Palico of each Support Bias except Beast.')
    say(52, 'Raise the number of Palicoes you can hire to 60.')
    say(53, 'Have Palicoes train at the Dojo 50 times. Each Palico counts.')
    say(128, 'Raise a Palico of each Support Bias to Lv 99.')
    say(100, 'Carry over your save data from Monster Hunter Generations.')
    say(101, 'Start with new save data, not data carried over from Monster Hunter Generations.')

    assert sorted(how) == list(range(132)), sorted(set(range(132)) - set(how))

    def category(i):
        return common[0xa8 if i < 30 else 0x4d if i < 55 or i in (100, 101) else 0x4e if i < 70 else 0x4f if i < 85
                      else 0x50 if i < 100 else 0xc3]
    out = [{'id': i, 'name': names[i], 'desc': re.sub(r'\n[^\n]*%.*', '', descs[i], flags=re.S) if '%' in descs[i] else descs[i],
            'category': category(i), **how[i]} for i in range(132)]
    write('awards.json', out)
    icons(out_root)
    print('  awards', len(out))


def icons(out_root):
    """The two sheets' cells, in award order."""
    import buildlib as B
    from PIL import Image
    folder = os.path.join(out_root, 'icons', 'award')
    os.makedirs(folder, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        for short, first, count in (('HD_lby_deco_BM_MQ_NOMIP', 0, 100), ('HD_lby_deco2_BM_MQ_NOMIP', 100, 32)):
            path = os.path.join(tmp, short + '.tex')
            shutil.copy(ROM + 'eng/GUI/99_texture/' + short + '.tex', path)
            im = Image.open(B.tex_to_dds(path)).convert('RGBA')
            for k in range(count):
                x, y = 48 * (k % 10), 48 * (k // 10)
                im.crop((x, y, x + 48, y + 48)).save(os.path.join(folder, f'{first + k}.png'), optimize=True)
