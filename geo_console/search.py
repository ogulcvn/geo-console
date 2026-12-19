"""Small, dependency-free search engine for the Geo Console palette.

The palette can search translated labels, processing identifiers, and a small
set of practical Turkish/English aliases without depending on QGIS or Qt.
"""

from dataclasses import dataclass
from functools import lru_cache
import re
import unicodedata
from typing import Iterable, List


# Pasted documents are not useful palette queries. Never search just a prefix
# of one: that could make Enter open a result the full query did not match.
MAX_QUERY_CHARACTERS = 512
MAX_QUERY_TOKENS = 32
MAX_FUZZY_TOKEN_LENGTH = 64


@dataclass
class Entry:
    key: str
    title: str
    category: str
    subtitle: str = ""
    keywords: str = ""
    payload: object = None
    aliases: tuple = ()


def normalize(text: str) -> str:
    """Fold accents, Turkish casing, punctuation, and repeated whitespace."""
    folded = unicodedata.normalize("NFKD", str(text).casefold().replace("ı", "i"))
    # Soft hyphens and zero-width marks often arrive when names are copied
    # from documents. They should not split a visibly continuous word.
    folded = "".join(char for char in folded
                     if not unicodedata.combining(char) and unicodedata.category(char) != "Cf")
    return " ".join(re.sub(r"[^\w]+", " ", folded, flags=re.UNICODE).replace("_", " ").split())


# Match complete processing names, never a broad substring such as "merge".
# This keeps unrelated algorithms from gaining misleading search terms.
_ALIASES = {
    "buffer": "buffer tampon mesafe zon bolge",
    "singlesidedbuffer": "single sided buffer tek tarafli tampon",
    "multiringconstantbuffer": "multi ring buffer coklu halka tampon",
    "variabledistancebuffer": "variable distance buffer degisken mesafeli tampon",
    "clip": "clip kirp kırp kes maske",
    "cliprasterbymasklayer": "clip raster by mask layer raster kirp kırp maske",
    "cliprasterbyextent": "clip raster by extent raster kirp sınır kapsam",
    "dissolve": "dissolve erit çöz birlestir birleştir sinirlari kaldır",
    "intersection": "intersection kesisim kesişim ortak alan",
    "multiintersection": "multiple intersection coklu çoklu kesisim kesişim",
    "difference": "difference fark cikar çıkar",
    "symmetricaldifference": "symmetric difference simetrik fark",
    "union": "union birlesim birleşim",
    "reprojectlayer": "reproject projection crs koordinat projeksiyon donustur dönüştür",
    "warpreproject": "warp reproject raster crs koordinat projeksiyon donustur dönüştür",
    "assignprojection": "assign projection crs projeksiyon ata tanimla tanımla",
    "mergevectorlayers": "merge vector layers birlestir birleştir katman birlestirme",
    "merge": "merge raster mozaik birlestir birleştir",
    "centroids": "centroid centroids merkez agirlik ağırlık noktasi noktası",
    "pointonsurface": "point on surface yuzey yüzey icinde içinde nokta",
    "simplifygeometries": "simplify sadeleştir sadelestir basitlestir basitleştir",
    "contour": "contour esyukselti eş yükselti eşyükselti izohips kontur",
    "contourpolygon": "contour polygon esyukselti eşyükselti izohips poligon",
    "polygonize": "polygonize polygonise poligonlastir poligonlaştır raster vektor vektör",
    "rasterize": "rasterize rasterise rasterlastir rasterlaştır vektor vektör raster",
    "fixgeometries": "fix repair geometry geometri geometriyi geometrileri onar duzelt düzelt",
    "checkvalidity": "check validity geometry geometri gecerlilik geçerlilik kontrol",
    "createspatialindex": "spatial index mekansal mekânsal indeks dizin",
    "multiparttosingleparts": "multipart single parts cok çok parca parça tekil ayir ayır",
    "collect": "collect single multipart tekil cokparcali çokparçalı topla",
    "selectbylocation": "select by location konuma gore göre sec seç mekansal mekânsal seçim",
    "extractbylocation": "extract by location konuma gore göre ayikla ayıkla mekansal mekânsal",
    "selectbyexpression": "select by expression ifade ifadeyle ifadeye gore göre sec seç sorgu seçim",
    "extractbyexpression": "extract by expression ifade ifadeyle ifadeye gore göre ayikla ayıkla cikar çıkar cikart çıkart sorgu",
    "joinattributesbylocation": "join attributes by location spatial join mekansal mekânsal oznitelik öznitelik birlestir birleştir",
    "joinattributesbylocationsummary": "join attributes by location summary spatial join mekansal mekânsal oznitelik öznitelik birlestir birleştir ozet özet",
    "joinattributestable": "join attributes by field value table oznitelik öznitelik tablo birlestir birleştir",
    "fieldcalculator": "field calculator alan hesapla hesaplayici hesaplayıcı",
    "refactorfields": "refactor fields alan duzenle düzenle yeniden yapilandir yapılandır",
    "deleteduplicategeometries": "delete duplicate geometry yinelenen tekrarlanan geometri sil",
    "dropgeometries": "drop geometry geometri kaldır kaldir tablo",
    "voronoipolygons": "voronoi thiessen poligon",
    "delaunaytriangulation": "delaunay triangulation ucgen üçgen ucgenleme üçgenleme",
    "distancematrix": "distance matrix mesafe uzaklik uzaklık matrisi",
    "nearestneighbouranalysis": "nearest neighbour neighbor en yakin yakın komsu komşu",
    "slope": "slope egim eğim",
    "aspect": "aspect baki bakı yon yön",
    "hillshade": "hillshade shaded relief golgeli gölgeli rolyef rölyef",
    "rastercalculator": "raster calculator raster hesapla hesaplayici hesaplayıcı",
    "zonalstatisticsfb": "zonal statistics bolgesel bölgesel zonal istatistik",
    "zonalstatistics": "zonal statistics bolgesel bölgesel zonal istatistik",
    "pointsalonglines": "points along lines cizgi çizgi boyunca nokta aralik aralık",
    "extractvertices": "extract vertices dugum düğüm kose köşe noktalarini noktalarını ayikla ayıkla",
    "addautoincrementalfield": "auto incremental field otomatik artan alan numara",
}

_TITLE_IDS = {
    "buffer": "buffer",
    "clip": "clip",
    "dissolve": "dissolve",
    "intersection": "intersection",
    "reproject layer": "reprojectlayer",
    "merge vector layers": "mergevectorlayers",
    "centroids": "centroids",
    "simplify": "simplifygeometries",
    "contour": "contour",
    "fix geometries": "fixgeometries",
}


def aliases_for(identifier: str, title: str = "") -> str:
    """Return curated alias text suitable for an Entry's ``keywords`` field."""
    leaf = str(identifier).rsplit(":", 1)[-1].casefold()
    if leaf in _ALIASES:
        return _ALIASES[leaf]
    return _ALIASES.get(_TITLE_IDS.get(normalize(title), ""), "")


@lru_cache(maxsize=32768)
def _near_distance(left: str, right: str, maximum: int) -> int:
    """Bounded edit distance, including adjacent character transpositions."""
    if abs(len(left) - len(right)) > maximum:
        return maximum + 1
    previous_previous = None
    infinity = maximum + 1
    previous = [min(i, infinity) for i in range(len(right) + 1)]
    for i, char_left in enumerate(left, 1):
        current = [infinity] * (len(right) + 1)
        current[0] = min(i, infinity)
        row_best = current[0]
        # Only this diagonal band can lead to an acceptable edit distance.
        for j in range(max(1, i - maximum), min(len(right), i + maximum) + 1):
            char_right = right[j - 1]
            distance = min(
                current[j - 1] + 1,
                previous[j] + 1,
                previous[j - 1] + (char_left != char_right),
            )
            if (previous_previous is not None and j > 1
                    and char_left == right[j - 2] and left[i - 2] == char_right):
                distance = min(distance, previous_previous[j - 2] + 1)
            current[j] = distance
            row_best = min(row_best, distance)
        if row_best > maximum:
            return infinity
        previous_previous, previous = previous, current
    return previous[-1]


def _token_score(token: str, fields) -> int:
    best = 0
    for text, words, exact_weight in fields:
        if token in words:
            best = max(best, exact_weight)
            continue
        if any(word.startswith(token) for word in words):
            best = max(best, exact_weight - 12)
            continue
        if len(token) >= 3 and token in text:
            best = max(best, exact_weight - 32)
    if best or len(token) < 4 or len(token) > MAX_FUZZY_TOKEN_LENGTH:
        return best
    maximum = 1 if len(token) < 8 else 2
    for _text, words, exact_weight in fields:
        # These low-weight metadata fields cannot produce a positive fuzzy
        # score, so comparing their words only slows down misspelled queries.
        if exact_weight <= 44 + 5:
            continue
        for word in words:
            if len(word) < 4:
                continue
            distance = _near_distance(token, word, maximum)
            if distance <= maximum:
                best = max(best, exact_weight - 44 - distance * 5)
    return max(0, best)


def _positions(keys: Iterable[str]):
    if isinstance(keys, (set, frozenset)):
        keys = sorted(keys)
    positions = {}
    for key in keys:
        positions.setdefault(key, len(positions))
    return positions


@lru_cache(maxsize=4096)
def _indexed_fields(title: str, key: str, keywords: str, category: str, subtitle: str, aliases: tuple = ()):
    """Cache text only, so cached results never retain a deleted QAction."""
    fields = []
    for value, weight in ((title, 90), (key, 80), (keywords, 74), (category, 46), (subtitle, 38)):
        text = normalize(value)
        fields.append((text, frozenset(text.split()), weight))
    alias_keys = frozenset(normalize(alias) for alias in aliases if alias)
    alias_keys = alias_keys - {""}
    if alias_keys:
        text = " ".join(sorted(alias_keys))
        fields.append((text, frozenset(text.split()), 90))
    title_word_sets = (fields[0][1],) + tuple(frozenset(alias.split()) for alias in sorted(alias_keys))
    return tuple(fields), normalize(key.rsplit(":", 1)[-1]), alias_keys, title_word_sets


def rank_entries(entries: Iterable[Entry], query: str, favorites=(), recent=(), limit: int = 80) -> List[Entry]:
    """Rank entries using every query token, with forgiving spelling.

    Identifiers and aliases participate in matching. An empty query displays
    favorites first, then recent entries, followed by an alphabetical catalog.
    Both history inputs contain Entry keys, with the newest recent key first.
    Oversized queries return no results instead of silently dropping tokens.
    """
    if limit <= 0:
        return []
    favorite_positions = _positions(favorites)
    recent_positions = _positions(recent)
    query = normalize(query)
    if len(query) > MAX_QUERY_CHARACTERS:
        return []
    if not query:
        def empty_order(entry):
            return (
                0 if entry.key in favorite_positions else 1,
                favorite_positions.get(entry.key, len(favorite_positions)),
                0 if entry.key in recent_positions else 1,
                recent_positions.get(entry.key, len(recent_positions)),
                normalize(entry.title), normalize(entry.category), entry.key,
            )
        return sorted(entries, key=empty_order)[:limit]

    tokens = list(dict.fromkeys(query.split()))
    if len(tokens) > MAX_QUERY_TOKENS:
        return []
    ranked = []
    for entry in entries:
        fields, leaf_key, alias_keys, title_word_sets = _indexed_fields(
            entry.title, entry.key, entry.keywords, entry.category, entry.subtitle, tuple(entry.aliases))
        title, key = fields[0][0], fields[1][0]
        score = 0
        matched = True
        for token in tokens:
            token_score = _token_score(token, fields)
            if not token_score:
                matched = False
                break
            score += token_score
        if not matched:
            continue
        if query == title or query in alias_keys:
            score += 220
        elif title.startswith(query):
            score += 60
        elif query in title:
            score += 30
        if query == key or query == leaf_key:
            score += 140
        if any(all(token in words for token in tokens) for words in title_word_sets):
            score += 30
        if entry.key in favorite_positions:
            score += 12
        if entry.key in recent_positions:
            score += max(1, 10 - recent_positions[entry.key])
        ranked.append((-score, len(title), title, entry.key, entry))
    ranked.sort(key=lambda item: item[:4])
    return [item[4] for item in ranked[:limit]]
