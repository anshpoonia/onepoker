"""Draws Marshal's map.

Coasts and borders are a few hand-placed points each (longitude, latitude), and a
territory is a loop of those lines. Neighbours share the very same line, so there
are never gaps between them. ``build()`` bends the world so that crowded Europe gets
more room and empty ocean less, rounds the lines off and roughens the coasts a little.

Changed something here? Run ``python3 -m games.marshal.atlas`` to redraw
``public/js/marshal/map.js`` (a test checks that you did).
"""
from __future__ import annotations

import json
import random
from bisect import bisect_right
from pathlib import Path

from .world import CONTINENTS, NEIGHBOURS, REGIONS

OUT = Path(__file__).resolve().parents[2] / "public/js/marshal/map.js"
W, H = 1760, 1010

# ------------------------------------------------------------------ the bend
_NORTH = [(-172, 0), (-125, 235), (-55, 565), (-12, 726), (30, 1030), (60, 1196), (120, 1462), (192, 1752)]
_SOUTH = [(-172, 0), (-120, 215), (-82, 392), (-35, 690), (-17, 766), (12, 948), (52, 1160), (95, 1318), (142, 1552), (180, 1712), (192, 1752)]
_LAT = [(-57, 1002), (-35, 893), (-10, 722), (10, 590), (35, 398), (48, 268), (60, 146), (72, 58), (84, 8)]


def _lerp(table, v):
    k = min(max(bisect_right([t[0] for t in table], v) - 1, 0), len(table) - 2)
    (a, x), (b, y) = table[k], table[k + 1]
    return x + (y - x) * (v - a) / (b - a)


def project(lon, lat):
    t = min(1.0, max(0.0, (lat - 8) / 34))
    t = t * t * (3 - 2 * t)
    x = _lerp(_SOUTH, lon) * (1 - t) + _lerp(_NORTH, lon) * t
    if lat > 58:  # the far north closes in a little
        x = W / 2 + (x - W / 2) * (1 - 0.05 * ((lat - 58) / 26) ** 2)
    return x, _lerp(_LAT, lat)


# ------------------------------------------------------------------ the lines
# Lines whose name starts with "_" are borders on land; the rest are coasts.
LINES = {
    # North America
    "ala": "-131,55 -134,57.5 -137,58.7 -141,60 -146,60.8 -149,60 -151.5,59.3 -152,61 -154,59.2 -158,57.2 -162,55.2 -165,54.4 -161,56.4 -158,58.4 -162,58.8 -162.5,60 -166,61.7 -164.5,63 -161,64.3 -166,64.6 -168,65.6 -164,66.4 -166.5,68.3 -163,69.2 -157,71.2 -150,70.5 -143,70 -135,69",
    "_ala_nun": "-127,60 -130,63 -132,66 -135,69",
    "_ala_pra": "-131,55 -130,57 -131.5,59 -127,60",
    "nun": "-135,69 -130,70 -125,69.6 -120,69.4 -115,68.2 -109,68 -104,68 -98,67.8 -95,68.8 -94,71.5 -91,69.5 -87,68 -85,69.4 -82,68.5 -84,66.5 -87,64.8 -90,63.7 -94,61.5 -94.5,60",
    "_nun_pra": "-127,60 -120,60.4 -110,59.8 -102,60",
    "_nun_lau": "-102,60 -94.5,60",
    "lau": "-94.5,60 -94.5,58.8 -92.5,57 -88,56.5 -82.5,55.2 -82,53 -80,51.3 -79,52.5 -79,54.6 -77,56.5 -78.3,58.8 -77.5,61 -74,62.3 -70,61 -69.5,59 -66,58.8 -64.5,60.2 -62,57.5 -60,55 -56.5,53.3 -56,51.6 -60,50.2 -66,50.2 -69.5,48 -65,49.2 -64.5,47.5 -62,45.9 -60,46.5 -62,44.6 -65.5,43.5 -66,45 -67,45",
    "_pra_lau": "-102,60 -101.5,55 -102,49",
    "pra": "-123,49 -125,50.5 -128,52.3 -130.3,54.3 -131,55",
    "_pra_cas": "-123,49 -114,49.2 -102,49",
    "_cas_lau": "-102,49 -95,49",
    "_lau_app": "-95,49 -90,48 -84.5,46.5 -82.5,45 -82.5,42.5 -79,43 -76,44.2 -71.5,45.2 -69,47 -67,45",
    "cas": "-122,37 -123.8,39.5 -124.3,42.5 -124,46 -124.7,48.3 -122.6,47.6 -123,49",
    "_cas_rio": "-122,37 -118,37.4 -114,36.8 -109,38.5 -102,40 -95.5,40.5",
    "_cas_app": "-95,49 -96,45 -95.5,40.5",
    "_rio_app": "-95.5,40.5 -94,37 -91,34 -91.4,31 -90,29.3",
    "riow": "-117,32.5 -118.5,34 -120.6,34.6 -122,37",
    "_rio_mex": "-117,32.5 -111,31.3 -106.5,31.7 -104,29.4 -101,29.7 -99,27 -97.2,26",
    "rioe": "-97.2,26 -97.3,28 -94.7,29.4 -91.5,29.3 -90,29.3",
    "app": "-90,29.3 -89,30.3 -85.5,29.8 -83.5,29.3 -82.7,27.5 -81.2,25.2 -80.2,26.5 -81.4,30.5 -79,33.3 -75.7,35.3 -76,38 -74,40.3 -70.5,41.5 -70.7,43 -67,45",
    # Latin America
    "mexw": "-77.7,7.3 -79.5,8.6 -81,7.4 -83.5,8.6 -85.7,10.2 -87.5,12.8 -91.5,14 -94.5,16.2 -97,15.8 -101.5,17.6 -105.4,20 -105.5,22.5 -109.2,26 -111.6,29 -113.2,31.2 -114.7,31.9 -114.7,30.2 -112.8,27.6 -111,24.8 -109.5,22.9 -111.8,24.7 -114.5,27.5 -115.9,29.8 -117,32.5",
    "mexe": "-97.2,26 -97.7,22.5 -96.2,19.2 -94,18.2 -91.5,18.6 -90.3,21 -87,21.5 -87.8,18.5 -88.5,15.9 -85,16 -83.3,15 -83.7,11 -81.5,9.1 -79.7,9.8 -77.2,8.7",
    "_mex_and": "-77.7,7.3 -77.2,8.7",
    "andn": "-77.2,8.7 -75.5,10.7 -72.5,12 -71.6,10.8 -70,12 -66,10.6 -62.5,10.6 -60,8.3",
    "andw": "-70.4,-18.4 -73,-16.5 -76.3,-13.8 -78.5,-9.5 -81,-6 -80,-3 -80.8,-1 -79.5,1.5 -77.3,4 -77.7,7.3",
    "_and_ama": "-60,8.3 -61,5 -64,3.5 -67,1.5 -69.8,.5 -70,-4.2 -73.5,-7.5 -70.5,-11 -65.3,-10.5 -60.5,-14 -58.2,-20",
    "ama": "-60,8.3 -57,6 -52,4.7 -50,1 -48.5,-1 -44,-2.5 -39.5,-3 -35.3,-5.5 -35,-9 -38.5,-13 -39.2,-17.8 -41,-22 -45,-23.5 -48.5,-26 -49.5,-29.5 -53.4,-33.7",
    "_ama_pam": "-58.2,-20 -55.5,-23.5 -54.3,-26 -57.5,-30 -53.4,-33.7",
    "_and_pam": "-70.4,-18.4 -68,-22 -63,-22 -58.2,-20",
    "pam": "-53.4,-33.7 -56,-35 -58.3,-34.2 -57,-36.5 -58.3,-38.5 -62.2,-39 -65,-41 -63.7,-42.7 -67.5,-46 -66,-48 -69,-51 -68.3,-52.5 -71.5,-53.5 -74.5,-51 -75,-47 -73,-42 -73.5,-38 -71.6,-32 -70.4,-26 -70.4,-18.4",
    # Europe
    "nor": "28,60.5 23,59.9 21.3,61 21.5,63 25,65 22.5,65.8 18.5,63 17.2,61 18.8,60 16.7,57.5 14.3,55.5 12.8,56 11.2,59 8,58 5.3,59 5,61.8 10,64 14,67.5 19,70 25.5,71 31,69.8",
    "_nor_vol": "31,69.8 29,68 29.5,66 31,63 28,60.5",
    "ibe": "-1.7,43.4 -8.5,43.7 -9,42 -9.4,38.7 -8.8,37 -6.3,36.8 -5.4,36.2 -2.2,36.8 -.3,38.6 -.2,39.7 3.2,42.4",
    "_ibe_rhi": "-1.7,43.4 .7,42.7 3.2,42.4",
    "rhis": "3.2,42.4 3.4,43.2 5,43.3 7.5,43.8",
    "_rhi_ita": "7.5,43.8 7,45.8 9.5,46.4 13.7,46.5",
    "_rhi_bal": "13.7,46.5 16.3,46.9 17,48.5",
    "_rhi_vis": "17,48.5 15.5,50.2 14.8,51.5 14.3,54",
    "rhin": "14.3,54 11,54.1 10,54.8 10.5,57.5 8.2,56.8 8.7,54 5,53.2 3.5,51.5 1.6,50.6 -1.2,49.5 -4.7,48.4 -2,47 -1.2,45.5 -1.7,43.4",
    "ita": "7.5,43.8 9,44.4 10.4,43 12.3,41.6 14.5,40.6 15.8,39.7 15.8,38 17.1,39 16.8,40.4 18.4,39.9 16.2,41.7 14,42.6 12.4,44.2 12.4,45.4 13.7,45.6",
    "_ita_bal": "13.7,45.6 13.7,46.5",
    "bal": "13.7,45.6 14.1,44.9 15.7,43.8 18.5,42.4 19.5,41 20.3,39.5 21.5,38 22.3,36.5 23.5,37.8 23,39.5 24,40.6 26.2,40.5 28.4,41.2 27.8,42.5 28.7,44 29.7,45.2",
    "_bal_vis": "17,48.5 22.5,48.4 25,47.8 28,46.6 29.7,45.2",
    "visn": "14.3,54 18.5,54.7 21,55.3 21.2,57 23.5,57 24.4,58.3 23.5,59.2 28,59.5",
    "volg": "28,59.5 30.2,60 28,60.5",
    "_vis_vol": "28,59.5 28,56.5 31.5,54 33,52 36,50.3 40,49.5 39,47.2",
    "viss": "39,47.2 36.5,46.6 35,46 36,45.4 33.7,44.4 33,46 31,46.6 29.7,45.2",
    "voln": "31,69.8 36,69 41,66.9 34,66.8 35,64.4 40,64.7 42,66.4 44.4,66 43.8,68.4 49,67.8 54,68.5 60,68.9 66,69",
    "_vol_sib": "66,69 62,66 59.5,62 59,57 60,53.5 60,51",
    "_vol_ste": "60,51 55,51 49,50.4 48,48.6 51,47",
    "volc": "51,47 48.5,46 47,44.6 48.3,42",
    "_vol_per": "48.3,42 44.5,42.8 40,43.5",
    "volb": "39,47.2 38,46.2 37.4,45 38.5,44.3 40,43.5",
    # Asia
    "sib": "66,69 68.5,68.5 67,71.5 70,73 73,71 73.5,68 77,72 81,73.5 88,75 97,76 104,77.6 112,76 112,74",
    "_sib_ste": "60,51 62,54 70,55 77,53.8 82,51 87,49",
    "_sib_mon": "87,49 92,50.5 98,51.8 102,50.7 107,49.7 112,50",
    "_sib_kam": "112,50 111,55 107,60 108,66 112,70 112,74",
    "kam": "112,74 118,73.2 127,73 131,71 140,72.7 150,71.6 160,69.7 170,70 180,69 190,66 185,64.5 178,64.5 179.5,62.5 172,61 165,60 163,58 162.5,56 159.5,53.2 156.7,51 155.8,55 157,58 163,61.3 160,61.8 155,59.4 149,59.5 143,59.3 136,55 141,53.2 140.5,48.5 136,44.5 131,42.8",
    "_kam_mon": "112,50 116,49.8 120,53 126,52 131,47.8 134.5,48.2 133,45 131,42.8",
    "mon": "131,42.8 129.5,41 127.7,39.7 129.4,37 129,35.2 126.5,34.5 126.7,37.3 125,38.2 124.5,40 121.5,39 122,40.6 120,40",
    "_ste_mon": "87,49 90.5,47 89,44",
    "_mon_chn": "89,44 96,42.5 104,41.5 111,42.5 116,41 120,40",
    "_ste_chn": "89,44 82.5,45 80,42 74,40.4 74,38.5",
    "stec": "51,47 53,46.5 51,44.5 53,42 53,40 54,37.5",
    "_ste_per": "54,37.5 59,37.5 62,35.5 66.5,37.4 71,37.5 74,38.5",
    "perc": "48.3,42 50.2,40.3 49,38.5 51,36.8 54,37.5",
    "perb": "40,43.5 41.5,42.6 41.5,41.5",
    "_per_ara": "41.5,41.5 44.5,39.7 45,36.5 46,33.5 48.5,30",
    "aran": "41.5,41.5 38,41 35,42 31.5,41.3 29.6,41 27.3,40.1 26.2,39.2 27.2,37 30.5,36.4 33,36.1 35.8,36.5 35.3,33.5 34.2,31.3",
    "_nil_ara": "34.2,31.3 34.9,29.5",
    "aras": "34.9,29.5 36.5,26.5 39,22 42.6,16.8 43.5,12.7 48,14 52.2,15.7 55.5,17.8 58.8,20.5 59.8,22.5 56.6,24.5 56.1,25.9 54,24.2 51.5,24.8 50,26.8 48.5,30",
    "per": "48.5,30 50.5,29.5 52.5,27.5 56.5,27.2 57.5,25.6 61.6,25.1 67,24.8",
    "_per_ind": "67,24.8 69,28 70,31 71.5,34.5 75.5,36",
    "_per_chn": "74,38.5 75.5,36",
    "_chn_ind": "75.5,36 79,33 81,30.2 86,28 92,27.8 97.3,28",
    "_ind_idc": "97.3,28 95,26 93.3,24 92.3,21",
    "ind": "67,24.8 69,22.3 72.5,21.5 73,18 74.5,14 76.5,9.5 77.6,8.1 79.8,10.3 80.2,13.5 82,16.5 86.5,20 88.5,21.7 91,22.6 92.3,21",
    "_chn_idc": "97.3,28 98.5,24.5 101.5,21.7 105,23 108,21.5",
    "chn": "120,40 117.8,39 119,37.4 122.4,37.2 119.5,35 121.5,32 121.7,29.8 119.7,26 116.5,23 113,22.2 110.5,21 108,21.5",
    "idc": "92.3,21 94.3,18 94.5,16 97,17 98.6,12 98.3,8.5 100.3,6 101.3,2.9 103.6,1.4 103.4,4.5 100.5,7.5 99.6,10.5 100.3,13.4 102.3,12 105,8.8 107,10.5 109.3,12.5 108.5,15.8 106,18.5 106.5,20.3 108,21.5",
    # Africa
    "mag": "-17,21 -14.5,26 -9.8,30 -6.4,34.6 -5.6,35.6 -2,35 5,36.7 10,37.1 10.5,34 15.3,32.2 20,30.6 20.5,32.6 25,31.7",
    "_mag_gui": "-17,21 -8,22.5 4,19.5 11,21.5 16,20",
    "_mag_nil": "16,20 23.5,21 25,26 25,31.7",
    "_gui_nil": "16,20 21,16.5 22.5,13 23,10",
    "_gui_con": "23,10 17,7.5 14.5,4.5 9.8,2.5",
    "gui": "9.8,2.5 9,4.4 6,4.3 3.5,6.4 -2,4.8 -7.6,4.4 -13,8.4 -16.8,12.4 -17.3,14.7 -16.3,18 -17,21",
    "niln": "25,31.7 29,30.9 31.5,31.5 34.2,31.3",
    "nile": "34.9,29.5 34.3,27.9 32.6,29.8 34,26.5 35.5,24 37.2,21 38.6,18",
    "_nil_hor": "38.6,18 36.3,14.5 34.2,10.5 34,7.5 31,3.8",
    "_nil_con": "23,10 26,6.5 31,3.8",
    "hor": "38.6,18 41,14.6 43.2,11.6 46,10.8 51.2,11.9 49.5,7 45.5,2 41.5,-2 39,-6 40.5,-10.5",
    "_hor_con": "31,3.8 30,-1 29.6,-4.5 31,-8.5",
    "_hor_cap": "31,-8.5 35,-11.5 40.5,-10.5",
    "_con_cap": "13.7,-11 18,-10 22,-11 27,-12 31,-8.5",
    "con": "13.7,-11 12.3,-6 9,-1 9.8,2.5",
    "cap": "40.5,-10.5 40.6,-15 35.5,-20 35.3,-24 32.7,-27 30.5,-31 26,-34 20,-34.7 18,-32 15,-26.5 12,-18 13.7,-11",
}

# A territory's mainland: lines joined end to end ("-" runs one backwards).
LOOPS = {
    "ala": "ala -_ala_nun -_ala_pra",
    "nun": "nun -_nun_lau -_nun_pra _ala_nun",
    "pra": "pra _ala_pra _nun_pra _pra_lau -_pra_cas",
    "lau": "lau -_lau_app -_cas_lau -_pra_lau _nun_lau",
    "cas": "cas _pra_cas _cas_lau _cas_app -_cas_rio",
    "rio": "riow _cas_rio _rio_app -rioe -_rio_mex",
    "app": "app -_lau_app _cas_app _rio_app",
    "mex": "mexw _rio_mex mexe -_mex_and",
    "and": "andw _mex_and andn _and_ama -_and_pam",
    "ama": "ama -_ama_pam -_and_ama",
    "pam": "pam _and_pam _ama_pam",
    "nor": "nor _nor_vol",
    "ibe": "ibe -_ibe_rhi",
    "rhi": "rhis _rhi_ita _rhi_bal _rhi_vis rhin _ibe_rhi",
    "ita": "ita _ita_bal -_rhi_ita",
    "bal": "bal -_bal_vis -_rhi_bal -_ita_bal",
    "vis": "visn _vis_vol viss -_bal_vis _rhi_vis",
    "vol": "voln _vol_sib _vol_ste volc _vol_per -volb -_vis_vol volg -_nor_vol",
    "sib": "sib -_sib_kam -_sib_mon -_sib_ste -_vol_sib",
    "kam": "kam -_kam_mon _sib_kam",
    "mon": "mon -_mon_chn -_ste_mon _sib_mon _kam_mon",
    "ste": "stec _ste_per -_ste_chn -_ste_mon -_sib_ste _vol_ste",
    "chn": "chn -_chn_idc -_chn_ind -_per_chn -_ste_chn _mon_chn",
    "per": "per _per_ind -_per_chn -_ste_per -perc _vol_per perb _per_ara",
    "ara": "aran _nil_ara aras -_per_ara",
    "ind": "ind -_ind_idc -_chn_ind -_per_ind",
    "idc": "idc -_chn_idc _ind_idc",
    "mag": "mag -_mag_nil -_mag_gui",
    "gui": "gui _mag_gui _gui_nil _gui_con",
    "nil": "niln _nil_ara nile _nil_hor -_nil_con -_gui_nil _mag_nil",
    "hor": "hor -_hor_cap -_hor_con -_nil_hor",
    "con": "con -_gui_con _nil_con _hor_con -_con_cap",
    "cap": "cap _con_cap _hor_cap",
}

# Islands: (territory, how much to enlarge them so they can be seen and tapped, outlines)
ISLES = [
    ("nun", 1, "-65,61.8 -70,62.8 -74,64.4 -78,64.5 -73,66.5 -73,68.2 -79,70 -86,70.5 -89,71.5 -88,73.5 -81,73.6 -76,72.6 -70,70.7 -66,68.6 -62,66.7 -64.5,65 -67.5,63.6"),
    ("nun", 1, "-115,69.2 -107,68.9 -102,69.7 -105,72.5 -111,72.8 -118,71.5"),
    ("nun", 1, "-125,72 -121,71.4 -118.5,73 -121,74.3 -124.5,74"),
    ("nun", 1, "-78,76.4 -86,76.6 -90,78.5 -92,81 -82,83 -68,82.6 -66,80.8 -75,79"),
    ("nun", 1, "-80,74.7 -90,74.8 -95,75.6 -88,75.9 -80,75.7"),
    ("grl", 1, "-73,78.2 -67,76 -60,75.8 -55,72 -53.5,69 -53,66 -50.5,62.5 -45,60 -42,62.5 -39,65.5 -31,68.3 -24,70.5 -22,74 -19,77 -19,80.5 -30,83.3 -45,82.5 -60,82 -66,80.3"),
    ("lau", 1.1, "-59,47.7 -56,46.9 -53,46.8 -53.5,48.6 -55.5,50 -56.5,51.2 -58,49.5"),
    ("pra", 1.1, "-123.7,48.4 -125.7,48.9 -128.2,50.7 -126,50.3"),
    ("car", 1.75, "-85,21.9 -82,23.1 -79,22.4 -75,20.6 -74.2,20.1 -77.5,19.9 -78,20.7 -82,22.2 | -74.2,18.4 -73,19.9 -70,19.7 -68.4,18.6 -71,17.8 | -78.6,18.4 -76.3,18.3 -76.5,17.6 -78.2,17.8 | -67.4,18.6 -65.4,18.5 -65.6,17.8 -67.3,17.8"),
    ("pam", 1, "-70.5,-53.3 -68.2,-53.4 -65.2,-54.8 -69,-55.6 -72.5,-54.3"),
    ("nor", 1.35, "-24,65.5 -22.5,66.4 -20,65.7 -16,66.4 -13.7,65 -18.5,63.5 -22.5,64"),
    ("nor", 1, "11,79 17,77 24,78.5 26,80 16,80.2"),
    ("bri", 1.12, "-5.5,50.1 -3,50.7 1.3,51 1.6,52.6 -.1,53.5 -1.5,55 -3.2,56 -2,57.6 -3.2,58.6 -5,58.5 -5.8,56.5 -4.9,54.8 -3,54.2 -4.5,53.2 -4.8,52 -3.2,51.4 | -10,52 -6.6,52.2 -6.3,54 -7.5,55.3 -10,54.2 -9,53"),
    ("ita", 1.15, "12.5,38 15.4,38.1 15.1,36.7 12.6,37.6 | 8.3,40.7 9.6,40.8 9.6,39.2 8.5,39 | 8.7,42.5 9.4,43 9.4,41.7"),
    ("bal", 1.2, "23.6,35.5 26.2,35.3 24.8,34.8"),
    ("ara", 1.2, "32.4,35 34.3,35.5 33.5,34.6"),
    ("vol", 1, "52,71 57,70.8 60,73.5 68,76.8 60,76 54,73.5"),
    ("kam", 1.1, "142,54.2 143.3,52 143.7,49 142.7,46.2 142,49"),
    ("ind", 1.25, "79.9,9.3 81.2,8.5 81.8,7 80.4,6 79.8,7.5"),
    ("chn", 1.25, "108.7,19.3 110.8,20 110,18.3"),
    ("chn", 1.25, "121,25.1 121.8,24.6 120.9,22.2 120.2,23.4"),
    ("jap", 1.3, "140,42 141.6,45.4 145.4,43.3 143,42 | 131,34.2 133.5,35.5 136.8,37.2 139.8,39.5 140.2,41.2 141.8,40.4 140.9,37.5 140.5,35.5 138.5,34.7 135.7,33.6 133.5,34.3 | 129.8,33.2 131.3,33.6 131.8,32 130.5,31.2 | 132.4,33.3 134.5,33.9 133.5,32.8"),
    ("cap", 1.05, "49.3,-12 50.3,-16 47.3,-24.8 44,-24.5 43.5,-21 44.5,-16.3"),
    ("sun", 1.08, "95.3,5.6 98.5,3.8 103.5,-1 106,-3.5 105.7,-5.8 102,-4 98.5,.5 | 105.3,-6.7 108.5,-6.6 114.4,-7.7 114.3,-8.7 108,-7.9 | 109,1.5 111.5,2.5 115.5,5.5 117,7 119,5 117.8,1 116.3,-3.5 112,-3.3 110,-1.5 | 119.5,-5.5 119,-2.5 120,.8 125,1.6 125,.7 121.3,-.2 121.5,-1.2 123.3,-1 122,-2.4 122.8,-4.6 121.3,-3.4 120.5,-5.5 | 118,-8.4 122.8,-8.3 122.5,-8.9 118.2,-9 | 123.6,-10.2 127,-8.5 125.5,-9.7"),
    ("phi", 1.3, "120.2,16 120.7,18.5 122.3,18.3 121.7,15.4 123.8,13 121,13.7 | 122,7 123.5,8.7 125.6,9.5 126.4,7.5 125.4,5.7 124,6.8 | 122,11.7 124.8,12.1 125,10.5 123,9.6"),
    ("ngu", 1.05, "131,-.9 134.2,-.9 135,-3.1 138,-1.6 142,-2.7 145.8,-5 147.8,-7 150.8,-10.4 147,-9.4 143.3,-8.9 139,-8 137.8,-5.2 133.5,-4 131.5,-2.2 | 148.5,-5.7 152,-4.2 151.4,-6.1"),
    ("aus", 1, "113.7,-22.5 117,-20.6 122.2,-18 125,-14.5 129,-14.9 131,-12 136.8,-12.2 135.5,-15 139.5,-17.5 141.5,-14 142.5,-11.2 145.3,-15 149,-20.3 153,-25 153.3,-29 150.5,-35 147,-38.3 143.5,-38.8 139.5,-36.5 137.8,-33.3 135.5,-34.5 131,-31.5 124,-33 118,-35 115,-34.3 115.5,-31 113.5,-26 | 144.7,-40.9 148.3,-41 147,-43.6"),
    ("nzl", 1.3, "172.7,-40.8 174.2,-41.9 171,-45.5 168.5,-46.6 166.6,-45.8 170.5,-43 | 172.7,-34.5 175.5,-36.7 178.3,-37.7 177,-39.5 175.3,-41.3 175,-40 174,-39.3 174.7,-37.3"),
]

LAKES = [
    "-92,46.8 -88.5,48.6 -84.8,46.6 -88,46.7",
    "-87.6,42 -87.8,44.5 -85.5,45.9 -86.3,43.6 -86.6,42",
    "-84,46 -81.4,45.8 -81.7,43.4 -83.4,44.3",
    "-83,41.6 -80.6,42.8 -79,42.8 -81.5,41.7",
    "104.2,51.6 107,52.8 109.8,55.5 108.4,53.2 106,51.7",
    "31.8,-.4 34,.3 34,-1.8 32.2,-2.6",
    "58.5,44.4 60,46.4 61.4,45.6 60.2,44",
]

# Where a territory's counter stands, when the middle isn't the best place.
SPOTS = {
    "nor": (15.2, 61.4), "bri": (-2.2, 53.2), "ita": (12.4, 42.8), "car": (-77.6, 21.4), "jap": (138.2, 36.6), "phi": (121.0, 15.0), "nzl": (175.7, -39),
    "sun": (113.6, 1.0), "mex": (-101, 22), "idc": (102.8, 16.4), "ngu": (141.5, -5.6), "ala": (-151, 65.2), "grl": (-41, 74), "nun": (-111, 64.6),
    "kam": (136, 62.5), "vol": (45, 57), "nil": (30, 21.5), "cap": (24.5, -22), "ara": (44.5, 25), "per": (57, 32.5), "bal": (22.4, 44.3), "lau": (-73, 52.5),
    "chn": (105, 32), "mon": (107, 45.8), "app": (-83, 39), "pam": (-65.5, -34), "and": (-74.5, -3), "rhi": (8.4, 49.8), "vis": (27, 51.3), "hor": (39.5, 5),
}

# Names of the continents, written on the sea: (lon, lat)
SIGNS = {"na": (-142, 43), "la": (-98, -20), "eu": (-15.5, 48.2), "af": (-6, -18), "as": (77, -4), "oc": (166, -22)}

# How the sea crossings curve: from, to, and the bend
LANES = {
    "ala-kam": None, "nun-grl": ((-73, 72), (-58, 73)), "lau-grl": ((-62, 57.5), (-49, 61.5)), "grl-nor": ((-31, 68), (-23.5, 66)),
    "app-car": ((-80.4, 26.5), (-79.5, 23.8)), "mex-car": ((-87, 21), (-86.3, 22)), "car-and": ((-70.2, 17.2), (-68.5, 11.5)), "ama-gui": ((-35.2, -5.5), (-13.2, 8)),
    "nor-bri": ((5, 60), (-1.6, 57.8)), "nor-rhi": ((12.6, 56.2), (10.6, 56.6)), "bri-rhi": ((1.6, 51.2), (2.6, 51)), "ibe-mag": ((-3.6, 36.6), (-3.2, 35.2)),
    "ita-mag": ((12.3, 37.3), (10.6, 36.6)), "bal-ara": ((23.8, 38.6), (26.4, 38.6)), "kam-jap": ((143.6, 48), (143.6, 46.4)), "mon-jap": ((129.2, 35.6), (131, 34.6)),
    "chn-phi": ((116.5, 22.8), (120, 18.2)), "idc-sun": ((102, 2.8), (102, 0)), "sun-phi": ((118.6, 5.4), (121.8, 7.2)), "sun-ngu": ((124.6, .8), (130.8, -1.4)),
    "sun-aus": ((114.4, -8.8), (121, -17.8)), "phi-ngu": ((126.6, 7), (134.6, -.8)), "ngu-aus": ((142.6, -9), (142.4, -11)), "aus-nzl": ((151.4, -34), (170, -41.5)),
}


# ------------------------------------------------------------------ drawing
def _points(text):
    return [tuple(float(v) for v in p.split(",")) for p in text.split()]


def _curve(pts, closed=False, steps=4):
    """A smooth line through every point (centripetal Catmull-Rom)."""
    n = len(pts)
    if n < 3:
        return list(pts)
    if closed:
        at = lambda i: pts[i % n]
        spans = n
    else:
        first = (2 * pts[0][0] - pts[1][0], 2 * pts[0][1] - pts[1][1])
        last = (2 * pts[-1][0] - pts[-2][0], 2 * pts[-1][1] - pts[-2][1])
        at = lambda i: first if i < 0 else last if i >= n else pts[i]
        spans = n - 1
    out = []
    for i in range(spans):
        p0, p1, p2, p3 = at(i - 1), at(i), at(i + 1), at(i + 2)
        knots = [0.0]
        for a, b in ((p0, p1), (p1, p2), (p2, p3)):
            knots.append(knots[-1] + max(1e-4, ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.25))
        t0, t1, t2, t3 = knots
        for s in range(steps):
            t = t1 + (t2 - t1) * s / steps
            mix = lambda a, b, ta, tb: tuple(((tb - t) * u + (t - ta) * v) / (tb - ta) for u, v in zip(a, b))
            a1, a2, a3 = mix(p0, p1, t0, t1), mix(p1, p2, t1, t2), mix(p2, p3, t2, t3)
            b1, b2 = mix(a1, a2, t0, t2), mix(a2, a3, t1, t3)
            out.append(mix(b1, b2, t1, t2))
    if not closed:
        out.append(pts[-1])
    return out


def _rough(pts, rng, much, closed=False):
    """Nudge the points between the ends, so coasts look like coasts."""
    out = list(pts)
    for i in range(0 if closed else 1, len(pts) - (0 if closed else 1)):
        (x0, y0), (x1, y1) = pts[i - 1], pts[(i + 1) % len(pts)]
        dx, dy = x1 - x0, y1 - y0
        d = (dx * dx + dy * dy) ** 0.5 or 1
        k = rng.uniform(-much, much) * min(1, d / 14)
        out[i] = (pts[i][0] - dy / d * k, pts[i][1] + dx / d * k)
    return out


def _thin(pts, least=2.6):
    out = [pts[0]]
    for p in pts[1:-1]:
        if (p[0] - out[-1][0]) ** 2 + (p[1] - out[-1][1]) ** 2 >= least * least:
            out.append(p)
    return out + [pts[-1]]


def _tidy(pts):
    return [[round(x, 1), round(y, 1)] for x, y in pts]


def _area(ring):
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:] + ring[:1])) / 2


def build() -> dict:
    lines = {}
    for key, text in LINES.items():
        pts = _curve([project(*p) for p in _points(text)])
        lines[key] = _tidy(_thin(_rough(pts, random.Random(key), 0.9 if key[0] == "_" else 1.5)))
    regions = {r: {"loops": [], "isles": []} for r in REGIONS}
    for r, text in LOOPS.items():
        regions[r]["loops"] = text.split()
    for r, k, text in ISLES:
        rings = [[project(*p) for p in _points(t)] for t in text.split("|")]
        flat = [p for ring in rings for p in ring]
        cx, cy = sum(p[0] for p in flat) / len(flat), sum(p[1] for p in flat) / len(flat)
        for i, ring in enumerate(rings):
            ring = [(cx + (x - cx) * k, cy + (y - cy) * k) for x, y in ring]
            pts = _rough(_curve(ring, closed=True), random.Random(f"{r}{i}{text[:9]}"), 1.1, closed=True)
            regions[r]["isles"].append(_tidy(_thin(pts, 2)))
    lanes = {}
    for key, ends in LANES.items():
        if ends is None:
            continue
        lanes[key] = _tidy([project(*p) for p in ends])
    return {
        "size": [W, H],
        "lines": lines,
        "regions": {r: {**v, "at": _tidy([project(*SPOTS[r])])[0] if r in SPOTS else _middle(rings_of(v, lines))} for r, v in regions.items()},
        "lakes": [_tidy(_curve([project(*p) for p in _points(t)], closed=True)) for t in LAKES],
        "lanes": lanes,
        "signs": {c: _tidy([project(*p)])[0] for c, p in SIGNS.items()},
    }


def rings_of(region: dict, lines: dict) -> list:
    """A territory's outlines as closed rings of points."""
    out = []
    if region["loops"]:
        ring = []
        for part in region["loops"]:
            pts = lines[part[1:]][::-1] if part[0] == "-" else lines[part]
            if ring and ring[-1] != pts[0]:
                raise ValueError(f"{part} doesn't start where the line before it ends")
            ring += pts if not ring else pts[1:]
        if ring[0] != ring[-1]:
            raise ValueError(f"the loop {region['loops']} isn't closed")
        out.append(ring[:-1])
    return out + region["isles"]


def inside(p, ring) -> bool:
    x, y = p
    hit = False
    for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]):
        if (y0 > y) != (y1 > y) and x < (x1 - x0) * (y - y0) / (y1 - y0) + x0:
            hit = not hit
    return hit


def _edge(p, ring) -> float:
    best = 1e9
    for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]):
        dx, dy = x1 - x0, y1 - y0
        t = max(0, min(1, ((p[0] - x0) * dx + (p[1] - y0) * dy) / ((dx * dx + dy * dy) or 1)))
        best = min(best, (x0 + t * dx - p[0]) ** 2 + (y0 + t * dy - p[1]) ** 2)
    return best ** 0.5


def _middle(rings):
    """The point furthest from any edge of the biggest piece."""
    ring = max(rings, key=lambda r: abs(_area(r)))
    xs, ys = [p[0] for p in ring], [p[1] for p in ring]
    best = (-1, None)
    for i in range(1, 24):
        for j in range(1, 24):
            p = (min(xs) + (max(xs) - min(xs)) * i / 24, min(ys) + (max(ys) - min(ys)) * j / 24)
            if inside(p, ring):
                best = max(best, (_edge(p, ring), p))
    return [round(v, 1) for v in best[1]]


def source() -> str:
    """The JavaScript the browser loads."""
    m = build()
    j = lambda v: json.dumps(v, separators=(",", ":")).replace(".0,", ",").replace(".0]", "]")
    flat = lambda pts: j([v for p in pts for v in p])
    out = ["// Marshal's map. Drawn by games/marshal/atlas.py: change it there, then run",
           "//   python3 -m games.marshal.atlas", "// Points are x,y,x,y,…", f"export const SIZE = {j(m['size'])};",
           "", "/** id: name, and what holding all of it pays */",
           f"export const CONTINENTS = {{ {', '.join(f'{c}: {j(v)}' for c, v in CONTINENTS.items())} }};",
           "", "/** id: name, continent, neighbours */", "export const LANDS = {",
           *[f"  {r}: {j([n, c, NEIGHBOURS[r]])}," for r, (n, c) in REGIONS.items()], "};",
           "", "/** Coasts, and (names starting with _) borders on land. Neighbours share the same line. */", "export const LINES = {"]
    out += [f"  {k}: {flat(v)}," for k, v in m["lines"].items()]
    out += ["};", "", "/** at: where the counter stands; loop: the lines around the mainland (- runs one backwards); isles: closed outlines. */", "export const REGIONS = {"]
    out += [f"  {r}: {{ at: {j(v['at'])}, loop: {j(v['loops'])}, isles: [{', '.join(flat(i) for i in v['isles'])}] }}," for r, v in m["regions"].items()]
    out += ["};", "", f"export const LAKES = [{', '.join(flat(k) for k in m['lakes'])}];", "",
            "/** Crossings by sea: the two shores. (Alaska to Kamchatka runs off both edges.) */", "export const LANES = {"]
    out += [f"  '{k}': {flat(v)}," for k, v in m["lanes"].items()]
    out += ["};", "", f"export const SIGNS = {{ {', '.join(f'{c}: {j(p)}' for c, p in m['signs'].items())} }};", ""]
    return "\n".join(out)


if __name__ == "__main__":
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(source())
    print(f"drew {OUT} ({OUT.stat().st_size:,} bytes)")
