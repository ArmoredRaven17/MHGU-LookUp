"""Which armor and weapons are a monster's -> public/data/equipment.json. Called by build_data.py after armor(),
weapons() and monsters().

The ROM keeps no monster -> equipment table. It does say which monster a piece is made from: making it gives back
scraps (mPiece in the recipe records), and a scrap's own item record names its monster's material category.

table/armorCreateA0N.acrd (cArmorCreateData, fields registered at 0x4a7284; 42 bytes)
  +0 four u16 mNo (the series), +8 mDispFlag, +10 four [u16 mItem, u8 mNum, u8 mKey], +26 u16 mCategory,
  +28 u16 mRank (the points), +30 three [u16 mPiece, u16 mPieceNum]
table/weaponCreateWNN.wcd (cWeaponCreateData, 0x4bcbdc; 38 bytes)
  +0 u16 mLv, +2 u16 mNo, +4 mDispFlag, +6 four [mItem, mNum, mKey], +22 mCategory, +24 mRank, +26 three mPiece
table/weaponProcessWNN.wpd (cWeaponProcessData, 0x4be038; 32 bytes)
  +0 u16 mNo, +2 u16 mLv, +4 four [u16 mItem, u8 mNum], +16 mCategory, +18 mRank, +20 three mPiece
  Level 1 is the upgrade INTO the weapon; the later levels are not making it and are not read here.
table/itemData.itm (44 bytes): +28 eight u16 material categories (itemCategoryTypeData_eng.gmd), 0 = none.

The rules:
- A scrap's monster is its category's. A Deviant's scrap is in its base monster's category, its own and 'Deviant':
  it is the Deviant's. The scrap in both Gore Magala's and Shagaru Magala's ('Heavy Chaotic Scrap') is the Chaotic's.
- Gold Rathian and Silver Rathalos have a category but no scrap: making theirs gives Rathian's and Rathalos's. Of
  those pieces, theirs are the ones made with an item in their category and not in the other's.
- Categories are per kind, so the forms that share one share the equipment: Furious Rajang, Savage Deviljho, Raging
  Brachydios, and a small monster with its leader (Velociprey, Velocidrome).
- Kinds that are no one monster (Ore, Bone, Insect, Herbivore, Neopteron, Hyper, Deviant alone) name nobody.
- A small monster also has every weapon made with one of its own materials, whatever scrap that gives back (Raven,
  2026-12-27: most give an ore, bone or other monster's scrap). Its own materials are the ones it drops that are in
  its category, or that no other monster drops and are a monster material (not only Ore, Insect or Bone). What it
  shares with others (Monster Bone S, Monster Fluid, Warm Pelt) is not its own.
"""
import struct

# category name -> the monsters it is, where the name is not the monster's own. The scrap items' names and the
# monsters that drop the category's items both agree with every line.
OTHER = {
    'Jaggi': ['Jaggi', 'Jaggia'], 'Bullfango': ['Bulldrome', 'Bullfango'], 'Cephadrome': ['Cephadrome', 'Cephalos'],
    'Hermitaur': ['Daimyo Hermitaur', 'Hermitaur'], 'Ceanataur': ['Shogun Ceanataur', 'Ceanataur'],
    'Brachydios': ['Brachydios', 'Raging Brachydios'], 'Rajang': ['Rajang', 'Furious Rajang'],
    'Deviljho': ['Deviljho', 'Savage Deviljho'], 'S. Magala': ['Shagaru Magala'], 'Kushala': ['Kushala Daora'],
    'Fatalis (Crimson)': ['Crimson Fatalis'], 'Fatalis (Old)': ['Old Fatalis'], 'S.Rathalos': ['Silver Rathalos'],
}
KINDS = {'Ore', 'Insect', 'Bone', 'Herbivore', 'Neopteron', 'Hyper', 'Deviant', 'Bird Wyvern', 'Monster'}
RARE = {'Rathian': ('Gold Rathian', 'S.Rathalos'), 'Rathalos': ('S.Rathalos', 'Gold Rathian')}


def u16(r, o):
    return struct.unpack_from('<H', r, o)[0]


def build(gmd, rows, write, monsters, armor, weapons):
    cat_name = gmd('itemCategoryTypeData_eng.gmd')
    cats = [[cat_name[c] for c in struct.unpack_from('<8H', r, 28) if c] for r in rows('itemData.itm', 44)]
    ids = {m['name']: m['id'] for m in monsters}

    def named(category):
        if category in OTHER:
            return OTHER[category]
        if category in ids:
            return [category]
        deviant = [n for n in ids if n.split()[0] == category]          # 'Dreadqueen' -> Dreadqueen Rathian
        assert len(deviant) == 1, category
        return deviant

    def owners(items, scraps):
        """The monsters of a piece made with these items that gives these scraps."""
        out = []
        for s in scraps:
            cs = cats[s]
            if 'Deviant' in cs and len(cs) == 3:
                out += named(cs[1])
            elif set(cs) == {'Gore Magala', 'S. Magala'}:
                out.append('Chaotic Gore Magala')
            else:
                for c in cs:
                    if c in KINDS:
                        continue
                    rare = RARE.get(c)
                    if rare and any(rare[0] in cats[i] and rare[1] not in cats[i] for i in items):
                        c = rare[0]
                    out += named(c)
        return set(out)

    def drops(x):
        """The item ids in a monster's rewards: rows of [id, name, count, chance] at any depth."""
        if isinstance(x, dict):
            return set().union(*map(drops, x.values()))
        if isinstance(x, list):
            return {x[0]} if len(x) == 4 and isinstance(x[1], str) else set().union(*map(drops, x))
        return set()

    dropped = {m['name']: drops(m.get('rewards')) for m in monsters}
    owner = {}                                                          # item -> the small monsters whose own it is
    for m in monsters:
        if m.get('small'):
            for i in dropped[m['name']]:
                mine = any(m['name'] in named(c) for c in cats[i] if c not in KINDS)
                only = sum(i in d for d in dropped.values()) == 1 and set(cats[i]) - {'Ore', 'Insect', 'Bone'}
                if mine or only:
                    owner.setdefault(i, set()).add(m['name'])

    of_armor, of_weapon = {}, {}
    for slot in range(5):
        for r in rows(f'armorCreateA0{slot}.acrd', 42):
            who = owners([u16(r, o) for o in (10, 14, 18, 22) if u16(r, o)], [u16(r, o) for o in (30, 34, 38) if u16(r, o)])
            for o in (0, 2, 4, 6):
                if u16(r, o):
                    of_armor.setdefault(u16(r, o), set()).update(who)
    for cls in weapons:
        n = cls['id'][1:]
        made = [(u16(r, 2), [u16(r, o) for o in (6, 10, 14, 18)], [u16(r, o) for o in (26, 30, 34)])
                for r in rows(f'weaponCreateW{n}.wcd', 38)]
        made += [(u16(r, 0), [u16(r, o) for o in (4, 7, 10, 13)], [u16(r, o) for o in (20, 24, 28)])
                 for r in rows(f'weaponProcessW{n}.wpd', 32) if u16(r, 2) == 1]
        for row, items, scraps in made:
            who = of_weapon.setdefault((cls['id'], row), set())
            who.update(owners([i for i in items if i], [s for s in scraps if s]), *(owner.get(i, ()) for i in items if i))

    out = {}
    for m in monsters:
        a = [{k: s[k] for k in ('id', 'name', 'rarity', 'class', 'gender')} for s in armor if m['name'] in of_armor.get(s['id'], ())]
        w = [{'cls': c['id'], 'row': x['row'], 'name': x['name'], 'rarity': x['rarity']}
             for c in weapons for x in c['weapons'] if m['name'] in of_weapon.get((c['id'], x['row']), ())]
        if a or w:
            out[m['id']] = {'armor': a, 'weapons': w}
    write('equipment.json', out)
    print('  monsters with equipment', len(out), 'of', len(monsters), '| none:',
          ', '.join(m['name'] for m in monsters if m['id'] not in out))
