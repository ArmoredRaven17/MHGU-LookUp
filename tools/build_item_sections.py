"""The section, and the part of it, each item is listed under. The sections and what goes in each are Raven's
(2026-12-30); the game itself has no such groups. Ranges run over the game's sort order and leave out their end item.

A part's name is a word of Raven's for that section (herbs, shrooms, berries ...) or a monster's name. An item no part
names is listed at the top of its section, with no part.

Whose material it is comes from its Material Types (items.json): a Deviant or a rare species before the monster it is a
kind of. Several unrelated monsters' materials go under General Monster Materials. A type that covers a large monster
and its small kind (Hermitaur, Ceanataur, Cephadrome) is the large one's, unless only one monster drops the item. The
type Bullfango, and an item with no monster's type, go by the monster the item is named after.
"""
import re

SECTIONS = ['General', 'Ammo and Coatings', 'Kinsect Care', 'Alchemy', 'Fishing Supplies', 'Plants and Shrooms',
            'Ores and Stones', 'Fish', 'Insects', 'Bones', 'General Monster Materials', 'General Hyper Materials',
            'Monster Specific Materials', 'Special Crafting Mats', 'Tickets', 'Account Items', 'Coins', 'Scraps',
            'Pilfer Items']
SUPPLY, EVENT = 'Supply Items', 'Event Items'
PARTS = [SUPPLY, 'Ammo', 'Coatings', 'Herbs', 'Shrooms', 'Berries', 'Seeds', 'Woods', 'Ores', 'Stones', 'Spheres',
         'Charms', 'Shards', 'Bones', 'Claws', 'Fangs', 'Sacs', 'Extracts', 'Gems', 'Blood', EVENT]

# (first item, section) in the game's order: each runs up to the next one's first item.
RANGES = [
    ('Book of Combos 1', 'General'), ('Huskberry', 'Ammo and Coatings'), ('Larval Extract', 'Kinsect Care'),
    ('Alchemy Barrel', 'Alchemy'), ('Worm', 'Fishing Supplies'), ('Field Horn', 'General'), ('Herb', 'Plants and Shrooms'),
    ('Stone', 'Ores and Stones'), ('Rare Fish', 'Fish'), ('Insect Husk', 'Insects'), ('Monster Bone S', 'Bones'),
    ('Bird Wyvern Gem', 'General Monster Materials'), ('Steel Egg', 'General'),            # the eggs and the Slickaxe
    ('Screamer Sac', 'General Monster Materials'), ('Hyper Extract', 'General Hyper Materials'),
    ('Felyne Fur Ruby', 'Monster Specific Materials'), ('Rusted Fragment', 'Special Crafting Mats'),
    ('Fusion Material - Head', 'General'), ('Voucher', 'Tickets'), ('Khezu Coin', 'Coins'), ('Humble Scrap', 'Scraps'), ('Rathian Item', 'Pilfer Items'),
    ('Lagniapple', 'General'), ('Tomato Juice', EVENT), ('Royal Honey', None)]             # None: marked in the description

GENERIC = {'Monster', 'Ore', 'Insect', 'Bone', 'Hyper', 'Deviant', 'Herbivore', 'Neopteron', 'Bird Wyvern'}
RATH = {'Rath', 'Rath (Rare)', 'Rathian (Any)', 'Rathalos (Any)'}
RARE = {'Gold Rathian', 'S.Rathalos'}
SHORT = {'Kushala': 'Kushala Daora', 'S. Magala': 'Shagaru Magala', 'S.Rathalos': 'Silver Rathalos',
         'Hermitaur': 'Daimyo Hermitaur', 'Ceanataur': 'Shogun Ceanataur', 'Fatalis (Crimson)': 'Crimson Fatalis',
         'Fatalis (Old)': 'Old Fatalis'}
WITH_SMALL = {'Cephadrome', 'Hermitaur', 'Ceanataur'}
SHARED = [{'Tetsucabra', 'Zamtrios'}, {'Hermitaur', 'Ceanataur'}, {'Akantor', 'Ukanlos'}, {'Ludroth', 'Uroktor'},
          {'Kushala', 'Chameleos', 'Teostra'}]

HERBS = {'Ivy', 'Sap Plant', 'Felvine', 'Gloamgrass Root', 'Hot Pepper', 'King Cactus', 'Dosbiscus', 'Heftcorn',
         'Stargazer Flower', 'Prismatic Dandelion', 'Dragonvine', 'Tough Dragonvine'}      # Raven: with the herbs


def part(section, name):
    """The part of a section an item's name puts it in."""
    if section == 'Plants and Shrooms':
        if name in HERBS:
            return 'Herbs'
        for p, words in (('Herbs', r'Herb$'), ('Shrooms', r'shroom|stool'), ('Berries', r'berry'), ('Seeds', r'Seed$'),
                         ('Woods', r'wood$')):
            if re.search(words, name, re.I):
                return p
    if section == 'Ores and Stones':
        if re.search(r'Sphere|^Armor Stone', name):
            return 'Spheres'
        return next((p for p, w in (('Charms', r'Charm$'), ('Shards', r'shard$'), ('Ores', r'\bOre$')) if re.search(w, name, re.I)), 'Stones')
    if section == 'Bones':
        return next((p for p in ('Claw', 'Fang') if name.endswith(p)), 'Bone') + 's'
    if section == 'General Monster Materials':
        return next((p for p, w in (('Sacs', 'Sac'), ('Extracts', 'Extract'), ('Gems', 'Gem'), ('Blood', 'Blood')) if name.endswith(w)), None)
    return None


def assign(items, monsters, drops):
    """Adds 'section' and 'part' to each item and returns them in list order. items: in the game's order; monsters:
    [(id, name)]; drops: {item id: {the monsters it comes from}}."""
    full = {m: m for _, m in monsters}
    for _, m in monsters:
        full.setdefault(m.split()[0], m)      # a Deviant's title: Redhelm -> Redhelm Arzuros
    full.update(SHORT)
    deviant = {m.split()[0] for id_, m in monsters if id_.endswith('_04')}
    names = [m for _, m in monsters]

    def named(name):
        hits = [m for m in names if re.search(r'\b' + re.escape(m) + r'\b', name)]
        return max(hits, key=len) if hits else None

    def owner(i):
        kinds = [t[:t.rfind(' (')] for t in i.get('types', [])]
        own = [k for k in kinds if k not in GENERIC and k not in RATH]
        if any(s == set(own) for s in SHARED):
            return None
        special = [k for k in own if k in deviant or k in RARE]
        if len(special) == 1:
            return full[special[0]]
        if special or {'Rathian', 'Rathalos'} <= set(own):
            return 'Rath'                     # the game's own name for what the Raths share
        only = drops.get(i['id'], set())
        alone = next(iter(only)) if len(only) == 1 else None
        if not own or own[0] == 'Bullfango':
            return named(i['name']) or alone
        return alone if own[0] in WITH_SMALL and alone else full[own[0]]

    starts = dict(RANGES)
    assert len({i['name'] for i in items if i['name'] in starts}) == len(RANGES)
    now = None
    for i in items:
        now = starts.get(i['name'], now)
        section, p = now, None
        if '(Supply Item)' in i['desc']:
            section, p = 'General', SUPPLY
        elif '(Account Item)' in i['desc']:
            section = 'Account Items'
        elif section == EVENT:
            section, p = 'Special Crafting Mats', EVENT
        elif i['name'] == 'Bird Wyvern Fang':
            section, p = 'Bones', 'Fangs'
        elif i['name'] == 'Scatternut':
            section, p = 'Ammo and Coatings', 'Ammo'      # Raven
        elif section == 'Ammo and Coatings':
            p = 'Coatings' if i['name'] == 'Empty Phial' or i['name'].split(' Lv')[0].endswith('Coating') else 'Ammo'
        elif section == 'Monster Specific Materials':
            p = owner(i)
            if p is None:
                section = 'General Monster Materials'
        elif section == 'Scraps' or section == 'Tickets' and re.search(r' Hunter [IVX]+$', i['name']):
            p = owner(i)
        else:
            p = part(section, i['name'])
        assert section in SECTIONS, (i['name'], section)
        i['section'] = section
        if p:
            i['part'] = p
    order = {}
    for i in items:
        order.setdefault(i.get('part'), len(PARTS) + len(order))
    order.update({p: k for k, p in enumerate(PARTS)})
    order[None] = -1
    return sorted(items, key=lambda i: (SECTIONS.index(i['section']), order[i.get('part')]))
