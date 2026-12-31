"""The locale maps and where a gathering point lies on them -> public/maps/mNN.png (a whole locale), public/maps/
mNNaNN.png (one area), and the `at` lists build_gathering.py puts on every point. Called by build_data.py.

The drawings: eng/GUI/99_texture/map/HD_map_NNdn_BM_NOMIP.tex (whole) and HD_mNNaNNdn_BM_NOMIP.tex (area), 256 x 256,
the game's own, with its area numbers, exits and boxes. Map 10's base camp has none.

A point's own position (x, z; y is height) is in its area's space. The game's map screens turn it into pixels from the
drawing's centre (read, not fitted: 1,491 of 1,512 positions fall on their area's drawing and a shift of 1 px either
way only loses some; the rest are nooks the drawing leaves out):
- area map, cUIOEnlargeMap 0x61abcc: px = x * 128 * scale / 10000 + 2 * offset X, the same with z for py. scale f32
  +0x24, offsets s16 +0x28 / +0x2a of the record at the pointer table .data 0x176dd3c[map * 14 + area] (0x61a6c0).
- whole map, cUIOWholeMap 0x619ef0: the area's world position is added (0x4ffbd4: rAreaInfo stage/mNNd/mNNd, 20-byte
  rows from +8, s32 mWorldPosX, s32 mWorldPosZ), then px = X * 128 * scale / (size / 2) + 2 * offset X. scale f32
  +0x2c / +0x30, offsets f32 +0x34 / +0x38 of the record at .data 0x176dc40[map] (0x619a10); size is the locale's s32
  world size, stored by sStage's initialiser 0x504b90 (SIZE below, in its order).
  Four areas are not on the game's whole map at all (UNDRAWN, seen on the drawings): their points get no place on it.

Fishing places: rStageInfoSet stage/mNNd/mNNaNNd/mNNaNNd-info ('SIS', version 6; loader 0x4fae18): the first list is
u32 count from +24, then 28-byte rows [f32 id, f32 x, y, z, u8 type, u8, u16 angle, f32 radius, f32 height]. The game
makes a point the hunter can use out of a row by the type -> point kind table at rodata 0x162351c (0x31a728); type 10
is the only one that gives kind 4, the kind beside 0 Gathering, 2 Ore Mining and 3 Insect Catching. Type 11, always
next to it, is the water: the fishing line takes its height from it (0x45c194, which checks the four baits' ids).
In all 22 areas with the row, type 10 falls on the shore and type 11 just past it; types 0, 1 and 2 of the same list
fall on the tent, the supply box and the delivery box of the game's own drawing, which checks at() as well.
Volcanic Hollow has fish in fishData but no such row in any area, so nothing there can be pinned.
"""
import os, shutil, struct, sys

ROM = 'C:/MHGU-ROM/romfs/nativeNX/'
sys.path.insert(0, 'C:/MHGU-RE/offline/decode/lib')
sys.path.insert(0, 'C:/MHGU-Extract')
import mh                                         # noqa: E402

TEX = ROM + 'eng/GUI/99_texture/map/HD_%s_BM_NOMIP.tex'
AREA_RECORDS, WHOLE_RECORDS = 0x176dd3c, 0x176dc40
AREAS_PER_MAP = 14
FISHING = 10                                      # rStageInfoSet type: where a hunter can fish from
UNDRAWN = {(3, 9), (7, 10), (8, 11), (22, 11)}   # A. Ridge, Marshlands, Volcano, Desert
SIZE = [60000, 60000, 42000, 50000, 50000, 60000, 70000, 50000, 52000, 30000, 30000, 64000, 60000, 60000, 60000, 30000,
        30000, 53000, 40000, 30000, 20000, 30000, 60000, 50000, 60000, 30000, 60000, 60000]


class Map:
    """One locale's places. resource(class, name) reads a file of the locale's archive."""

    def __init__(self, m, resource):
        self.m, self.resource = m, resource
        info = resource('rAreaInfo', 'm%02dd' % m)
        n = struct.unpack_from('<I', info, 4)[0]
        self.world = [struct.unpack_from('<2i', info, 8 + 20 * a) for a in range(n)]
        p = mh.u32(WHOLE_RECORDS + 4 * m)
        self.sx, self.sy, self.ox, self.oy = struct.unpack('<4f', mh.rd(p + 0x2c, 16))

    def at(self, a, x, z):
        """[x, y on the area's drawing, x, y on the whole locale's], in the drawings' own pixels (0..256); only the
        first two for an area the whole map leaves out."""
        p = mh.u32(AREA_RECORDS + 4 * (AREAS_PER_MAP * self.m + a))
        scale, = struct.unpack('<f', mh.rd(p + 0x24, 4))
        ox, oy = struct.unpack('<2h', mh.rd(p + 0x28, 4))
        k, w, half = 128 * scale / 10000, self.world[a], SIZE[self.m] / 2
        spot = [x * k + 2 * ox, z * k + 2 * oy]
        if (self.m, a) not in UNDRAWN:
            spot += [(w[0] + x) * 128 * self.sx / half + 2 * self.ox, (w[1] + z) * 128 * self.sy / half + 2 * self.oy]
        return [round(v + 128, 1) for v in spot]

    def fishing(self, a):
        s = self.resource('rStageInfoSet', 'm%02da%02dd-info' % (self.m, a))
        assert s[:4] == b'SIS\0' and struct.unpack_from('<I', s, 4)[0] == 6
        rows = [struct.unpack_from('<4fB', s, 28 + 28 * i) for i in range(struct.unpack_from('<I', s, 24)[0])]
        return [self.at(a, x, z) for _, x, _, z, t in rows if t == FISHING]


SHARED = {'m10a00dn': 'm09a00dn'}               # V. Slayground's camp has the Arena's: both area records name it


def images(out_root, tmp, gathering):
    """The drawing of every listed locale, and of every area that is listed for it."""
    from PIL import Image
    import buildlib
    folder = os.path.join(out_root, 'maps')
    os.makedirs(folder, exist_ok=True)
    want = {}
    for g in gathering:
        m = g['map']
        want['map_%02ddn' % m] = 'm%02d.png' % m
        for a in {0} | {a['area'] for r in g['ranks'] for a in r['areas']}:      # the base camp even with no points
            want['m%02da%02ddn' % (m, a)] = 'm%02da%02d.png' % (m, a)
    for tex, png in want.items():
        tex = SHARED.get(tex, tex)
        path = os.path.join(tmp, tex + '.tex')
        shutil.copy(TEX % tex, path)
        im = Image.open(buildlib.tex_to_dds(path)).convert('RGBA')
        assert im.size == (256, 256), (tex, im.size)
        im.save(os.path.join(folder, png), optimize=True)
    print('  maps', len(want))
