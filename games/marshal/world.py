"""Marshal's world: 42 territories on six continents, and who borders whom.

The map is this game's own: real geography, divided into territories to suit the
game. The shapes are drawn in ``atlas.py``; this file is what the rules need.
"""
from __future__ import annotations

# id: (name, armies per turn for holding all of it)
CONTINENTS = {
    "na": ("North America", 5),
    "la": ("Latin America", 3),
    "eu": ("Europe", 6),
    "af": ("Africa", 4),
    "as": ("Asia", 7),
    "oc": ("Oceania", 3),
}

# id: (name, continent)
REGIONS = {
    "ala": ("Alaska", "na"),
    "nun": ("Nunavut", "na"),
    "grl": ("Greenland", "na"),
    "pra": ("Prairies", "na"),
    "lau": ("Laurentia", "na"),
    "cas": ("Cascadia", "na"),
    "rio": ("Rio Grande", "na"),
    "app": ("Appalachia", "na"),
    "mex": ("Mexico", "la"),
    "car": ("Caribbean", "la"),
    "and": ("Andes", "la"),
    "ama": ("Amazonia", "la"),
    "pam": ("Pampas", "la"),
    "nor": ("Scandinavia", "eu"),
    "bri": ("British Isles", "eu"),
    "ibe": ("Iberia", "eu"),
    "rhi": ("Rhineland", "eu"),
    "ita": ("Italy", "eu"),
    "bal": ("Balkans", "eu"),
    "vis": ("Vistula", "eu"),
    "vol": ("Volga", "eu"),
    "mag": ("Maghreb", "af"),
    "gui": ("Guinea", "af"),
    "nil": ("Nile", "af"),
    "hor": ("Horn of Africa", "af"),
    "con": ("Congo", "af"),
    "cap": ("Cape", "af"),
    "sib": ("Siberia", "as"),
    "kam": ("Kamchatka", "as"),
    "ste": ("Steppe", "as"),
    "mon": ("Mongolia", "as"),
    "chn": ("China", "as"),
    "jap": ("Japan", "as"),
    "ara": ("Arabia", "as"),
    "per": ("Persia", "as"),
    "ind": ("India", "as"),
    "idc": ("Indochina", "as"),
    "sun": ("Sunda Isles", "oc"),
    "phi": ("Philippines", "oc"),
    "ngu": ("New Guinea", "oc"),
    "aus": ("Australia", "oc"),
    "nzl": ("New Zealand", "oc"),
}

# Territories that share a border on land. ``atlas.py`` draws exactly these.
_LAND = """
ala: nun pra
nun: pra lau
pra: lau cas
lau: cas app
cas: rio app
rio: app mex
mex: and
and: ama pam
ama: pam
nor: vol
ibe: rhi
rhi: ita bal vis
ita: bal
bal: vis
vis: vol
vol: sib ste per
mag: gui nil
gui: nil con
nil: hor con ara
hor: con cap
con: cap
sib: ste mon kam
kam: mon
ste: mon chn per
mon: chn
chn: per ind idc
per: ara ind
ind: idc
"""

# Crossings by sea, drawn as dotted lines.
_SEA = """
ala: kam
nun: grl
lau: grl
grl: nor
app: car
mex: car
car: and
ama: gui
nor: bri rhi
bri: rhi
ibe: mag
ita: mag
bal: ara
kam: jap
mon: jap
chn: phi
idc: sun
sun: phi ngu aus
phi: ngu
ngu: aus
aus: nzl
"""


def _pairs(text: str) -> list[tuple[str, str]]:
    out = []
    for line in text.split("\n"):
        if line.strip():
            a, rest = line.split(":")
            out += [(a.strip(), b) for b in rest.split()]
    return out


LAND = _pairs(_LAND)
SEA = _pairs(_SEA)

IDS = tuple(REGIONS)
NEIGHBOURS: dict[str, tuple[str, ...]] = {
    r: tuple(b if a == r else a for a, b in LAND + SEA if r in (a, b)) for r in IDS}
MEMBERS: dict[str, tuple[str, ...]] = {c: tuple(r for r in IDS if REGIONS[r][1] == c) for c in CONTINENTS}


def name(r: str) -> str:
    return REGIONS[r][0]


def continent(r: str) -> str:
    return REGIONS[r][1]


def bonus(c: str) -> int:
    return CONTINENTS[c][1]
