"""Where a locale's areas can be clicked on the game's map drawings -> public/data/map-areas.json. Called by
build_data.py after the drawings are exported (build_maps.images).

[{map, areas: [{area, name, shape, label, exits, secret}]}], in the drawings' own pixels (0..256):
- shape: the area's outline on the whole locale's drawing, an SVG path (holes filled, one drawn pixel wider so the black
  outline counts); label: [x, y, w, h] of its number there, the tent for a base camp. Neither for an area the whole
  drawing leaves out (build_maps.UNDRAWN).
- exits: [area, x, y, w, h] for each number (or tent) at an exit on the area's own drawing.
- secret: true on a secret area that is an area of its own: no exit leads into it, a hunter only ever starts in it.
  Where the secret area is a ledge in an ordinary area, its points are marked instead (build_gathering.py). The start-area chooser 0x3ad050 sets sQuest mFlgStartSecret when the area it
  draws is the first of the map's second start list (the table at main.data 0x174cb00: 12 bytes a map, three pointers
  to lists of [u8 weight, u8 area] ending 0xff), on the maps whose bit is set in the constant at 0x3ad234. Verdant
  Hills and the Jungle have none. Traced for mh-rom-tools (gu/build/build_quests.py, Start).

The game keeps none of this as data, the numbers are painted. They are read from the drawings, not placed by hand:
- Every number is the same exact shape in one exact grey, so a digit is recognised by comparing its pixels with one
  example of each (GLYPHS). Checked against the game: the numbers on a locale's drawing are its areas, each once, and
  those on an area's drawing are the destinations in its rStageInfoSet (the second list: u32 count, then 28-byte rows,
  +4 f32 x, y, z, +17 u8 the area it leads to). The one exit without a number is Sanctuary Area 1's, back to its camp.
- The drawings are pixel art at half size, where the paths are single dots, so each larger patch of colour is an area.
  Which one is told by the places in it: gathering points, exits, and the camp's own boxes, put there by build_maps.at.
"""
import collections, json, os, struct

import numpy as np
from PIL import Image
from scipy import ndimage as nd

import build_maps

CAMP = 0
GLYPHS = [                                        # (drawing, x, y) of one example, what it says
    *(('m01', x, y, n) for x, y, n in [(142, 228, 0), (6, 68, 1), (72, 126, 2), (100, 180, 3), (162, 74, 4), (176, 8, 5),
                                       (14, 10, 6), (206, 132, 7), (232, 46, 8), (236, 152, 9), (20, 172, 'camp')]),
    ('m01a09', 22, 78, 0), ('m01a09', 12, 78, 1), ('m02', 88, 232, 'camp'), ('m26a01', 218, 144, 'camp')]
START_TABLE, DATA = 0x174cb00, 0x1728000          # main.data, and the address the file starts at
SECRET_MAPS = 0x3ad234                            # main.text: movw r0, #..; movt r0, #..
EXEFS = 'C:/MHGU-ROM/exefs/'
UNNUMBERED = {(16, 1): {CAMP}}                    # exits the drawing does not mark


class Reader:
    def __init__(self, folder):
        self.folder, self.cache, self.known, self.tents = folder, {}, {}, []
        for name, x, y, says in GLYPHS:
            shape = next((c for b, c in self.patches(name) if abs(b[0] - x) <= 2 and abs(b[1] - y) <= 2), None)
            assert shape is not None, (name, x, y)
            self.known[self.key(shape)] = says
            if says == 'camp':
                self.tents.append(shape)

    def pixels(self, name):
        if name not in self.cache:
            with Image.open(os.path.join(self.folder, name + '.png')) as im:
                self.cache[name] = np.array(im.convert('RGBA')).astype(int)
        return self.cache[name]

    @staticmethod
    def key(shape):
        return shape.tobytes() + bytes(shape.shape)

    def patches(self, name):
        """[(x, y, w, h), shape] of every number-sized patch of one light grey."""
        p = self.pixels(name)
        rgb, opaque = p[..., :3], p[..., 3] > 200
        grey = opaque & (rgb.max(-1) - rgb.min(-1) < 10) & (rgb[..., 0] > 190)
        for colour in sorted({tuple(c) for c in rgb[grey]}):
            labels, _ = nd.label((rgb == colour).all(-1) & opaque, np.ones((3, 3)))
            for i, s in enumerate(nd.find_objects(labels), 1):
                shape = labels[s] == i
                h, w = shape.shape
                if shape.sum() >= 60 and h <= 30 and w <= 30:
                    yield (int(s[1].start), int(s[0].start), w, h), shape

    def tent_boxes(self, name):
        """Tents that touch other light pixels, so they are no patch of their own."""
        p = self.pixels(name)
        light = np.where((p[..., 3] > 200) & (p[..., :3].min(-1) > 195), 1, -1)
        for t in self.tents:
            h, w = t.shape
            score = nd.correlate(light, np.where(t, 1, -1), mode='constant', cval=-1)
            for y, x in zip(*np.where(score >= .93 * t.size)):
                yield int(x) - w // 2, int(y) - h // 2, w, h

    def numbers(self, name):
        """[(area, (x, y, w, h))] as painted; 1 followed closely by a digit is 10, 11 or 12."""
        read = [(b, self.known[k]) for b, s in self.patches(name) if (k := self.key(s)) in self.known]
        tents = []
        for b in [b for b, v in read if v == 'camp'] + list(self.tent_boxes(name)):
            if not any(abs(b[0] - t[0]) < 8 and abs(b[1] - t[1]) < 8 for t in tents):
                tents.append(b)
        out = [(CAMP, b) for b in tents]
        digits = sorted((b, v) for b, v in read if v != 'camp')
        while digits:
            b, v = digits.pop(0)
            nxt = next((d for d in digits if v == 1 and d[0][1] == b[1] and 0 < d[0][0] - b[0] - b[2] <= 6), None)
            if nxt:
                digits.remove(nxt)
                b, v = (b[0], b[1], nxt[0][0] + nxt[0][2] - b[0], b[3]), 10 + nxt[1]
            out.append((v, b))
        return out


def outline(mask):
    """An SVG path around a half-size mask's cells, in full-size pixels."""
    edges = {}
    m = np.pad(mask, 1)
    for y, x in zip(*np.where(m)):                # clockwise, the area on the right hand side
        for gone, a, b in ((m[y - 1, x], (x, y), (x + 1, y)), (m[y, x + 1], (x + 1, y), (x + 1, y + 1)),
                           (m[y + 1, x], (x + 1, y + 1), (x, y + 1)), (m[y, x - 1], (x, y + 1), (x, y))):
            if not gone:
                edges.setdefault(a, []).append(b)
    path = ''
    while edges:
        start = p = next(iter(edges))
        loop = [start]
        while True:
            q = edges[p].pop()
            if not edges[p]:
                del edges[p]
            if len(loop) > 1 and (loop[-1][0] == loop[-2][0]) == (q[0] == p[0]):
                loop[-1] = q                      # straight on
            else:
                loop.append(q)
            p = q
            if p == start:
                break
        x, y = loop[0]
        path += f'M{2 * (x - 1)} {2 * (y - 1)}'
        for a, b in zip(loop, loop[1:-1]):
            path += f'V{2 * (b[1] - 1)}' if a[0] == b[0] else f'H{2 * (b[0] - 1)}'
        path += 'Z'
    return path


def rows(sis):
    """An rStageInfoSet's first two lists: [(type, x, z)], [(destination, x, z)]."""
    n, = struct.unpack_from('<I', sis, 24)
    o = 28 + 28 * n
    k, = struct.unpack_from('<I', sis, o)
    row = lambda at, byte: (sis[at + byte], *struct.unpack_from('<f4xf', sis, at + 4))
    return [row(28 + 28 * i, 16) for i in range(n)], [row(o + 4 + 28 * i, 17) for i in range(k)]


def area_shapes(reader, name, numbers, spot, info, places):
    """{area: mask} at half size."""
    p = reader.pixels(name)[::2, ::2]
    drawn = (p[..., 3] > 200) & (p[..., :3].max(-1) > 8)
    for _, (x, y, w, h) in numbers:
        drawn[y // 2:(y + h + 1) // 2, x // 2:(x + w + 1) // 2] = False
    labels, n = nd.label(drawn)
    size = nd.sum(drawn, labels, range(n + 1))
    labels[size[labels] < 9] = 0
    gap, (ny, nx) = nd.distance_transform_edt(labels == 0, return_indices=True)
    votes = collections.defaultdict(collections.Counter)

    def vote(a, at, weight):
        if len(at) == 4 and 0 <= at[2] < 256 and 0 <= at[3] < 256:
            x, y = int(at[2] / 2), int(at[3] / 2)
            if gap[y, x] <= 3:
                votes[labels[ny[y, x], nx[y, x]]][a] += weight
    for a, at in places:
        vote(a, at, 2)
    for a, (things, exits) in info.items():
        for kind, x, z in things:
            if kind in (0, 1, 2, build_maps.FISHING):       # tent, supply box, delivery box
                vote(a, spot.at(a, x, z), 1)
        for _, x, z in exits:
            vote(a, spot.at(a, x, z), 1)
    out = {}
    for patch, v in votes.items():
        best = v.most_common(2)
        assert len(best) == 1 or best[1][1] * 3 <= best[0][1], (name, best)
        a = best[0][0]
        out[a] = out.get(a, False) | (labels == patch)
    return {a: nd.binary_dilation(nd.binary_fill_holes(m)) for a, m in out.items()}


def secret_areas():
    """{map: its secret area}."""
    with open(EXEFS + 'main.data', 'rb') as f:
        data = f.read()
    with open(EXEFS + 'main.text', 'rb') as f:
        movw, movt = struct.unpack_from('<II', f.read(), SECRET_MAPS)
    assert movw >> 20 == 0xe30 and movt >> 20 == 0xe34, (hex(movw), hex(movt))
    mask = (movt >> 4 & 0xf000 | movt & 0xfff) << 16 | movw >> 4 & 0xf000 | movw & 0xfff
    lists = {m: struct.unpack_from('<I', data, START_TABLE - DATA + 12 * m + 4)[0] for m in range(28)}
    assert {m for m, at in lists.items() if at} == {m for m in range(28) if mask >> m & 1}
    out = {}
    for m, at in lists.items():
        if at:
            _, area, end = data[at - DATA:at - DATA + 3]
            assert end == 0xff, m                 # a single area
            out[m] = area
    return out


def secret_places(m, resource):
    """(area, None) when the locale's secret area is an area of its own; (area, (x, y, z)) when it is a ledge in an ordinary
    area, with the place a hunter starts at (rStageInfoSet +8, three f32); (None, None) when it has none."""
    area = secret_areas().get(m)
    if area is None:
        return None, None
    sis = lambda a: resource('rStageInfoSet', 'm%02da%02dd-info' % (m, a))
    a, entered = 0, False
    while (s := sis(a)):
        entered |= a != area and any(d == area for d, _, _ in rows(s)[1])
        a += 1
    return area, struct.unpack_from('<3f', sis(area), 8) if entered else None


def build(folder, write, gathering, camp, resource, stage):
    reader = Reader(folder)
    result = []
    for g in gathering:
        m = g['map']
        name = 'm%02d' % m
        spot = build_maps.Map(m, lambda cls, n: resource(stage % m, cls, n))
        count = len(spot.world)
        info = {a: rows(spot.resource('rStageInfoSet', '%sa%02dd-info' % (name, a))) for a in range(count)}
        numbers = reader.numbers(name)
        drawn = [a for a in range(count) if (m, a) not in build_maps.UNDRAWN]
        assert sorted(a for a, _ in numbers) == drawn, (g['name'], sorted(a for a, _ in numbers))
        places = [(a['area'], at) for r in g['ranks'] for a in r['areas'] for p in a['points'] for at in p.get('at', [])]
        shapes = area_shapes(reader, name, numbers, spot, info, places)
        assert sorted(shapes) == drawn, (g['name'], sorted(shapes))
        secret, ledge = secret_places(m, lambda cls, n: resource(stage % m, cls, n))
        areas = []
        for a in range(count):
            exits = [(d, b) for d, b in reader.numbers('%sa%02d' % (name, a)) if d != a]
            leads = {d for d, _, _ in info[a][1]} - UNNUMBERED.get((m, a), set())
            assert {d for d, _ in exits} == leads, (g['name'], a, exits, leads)
            e = {'area': a, 'name': camp if a == CAMP else f'Area {a}', 'exits': [[d, *b] for d, b in exits]}
            if a in shapes:
                e['shape'] = outline(shapes[a])
                e['label'] = list(dict(numbers)[a])
            if a == secret and ledge is None:
                e['secret'] = True
            areas.append(e)
        result.append({'map': m, 'areas': areas})
    write('map-areas.json', result)
    print('  map areas', sum(len(r['areas']) for r in result), 'exits', sum(len(a['exits']) for r in result for a in r['areas']))
