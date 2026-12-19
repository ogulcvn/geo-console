"""Offline English/Turkish search terms from QGIS's installed translation.

No translator is installed and the application's locale is never changed.
The QGIS translation data remains in its installation: this module does not
redistribute that catalog or invent translations for missing entries.

QM tag values and encodings were verified against Qt's original sources:
https://github.com/qt/qtbase/blob/dev/src/corelib/kernel/qtranslator.cpp
https://github.com/qt/qttools/blob/dev/src/linguist/shared/qm.cpp
This is an independent, bounded reader for complete modern QM records. A
stripped record without its English source is skipped, never guessed.
"""

from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path
import os
import re
import struct

from .search import normalize


_MAGIC = bytes.fromhex("3cb86418caef9c95cd211cbf60a1bddd")
_MAX_CATALOG_BYTES = 32 * 1024 * 1024
_MAX_FIELD_BYTES = 1024 * 1024
_MAX_RECORDS = 200000
_MAX_LABEL_CHARACTERS = 240
_CONNECTORS = frozenset(("by", "to", "on", "in", "of", "as", "at", "or"))
_catalog_override = None


@lru_cache(maxsize=32768)
def _plain_label(text):
    label = str(text).split("\t", 1)[0]
    label = label.replace("&&", "\0").replace("&", "").replace("\0", "&").strip()
    return re.sub(r"(?:\.{3}|…)+\s*$", "", label).strip()


@lru_cache(maxsize=32768)
def _label_key(text):
    return normalize(_plain_label(text))


def _usable_label(text):
    return (bool(text) and len(text) <= _MAX_LABEL_CHARACTERS
            and not any(char in text for char in ("\n", "\r", "\0"))
            and not re.search(r"<[^>]+>|%[n\d]", text))


def _qm_pairs(data):
    """Yield complete (English source, Turkish translation) QM label pairs.

    All section and field bounds are checked before reading. An unsupported
    tag or malformed record rejects the catalog, so callers fall back cleanly.
    """
    if len(data) > _MAX_CATALOG_BYTES or not data.startswith(_MAGIC):
        raise ValueError("Invalid or oversized Qt translation catalog")
    messages = None
    position = len(_MAGIC)
    while position < len(data):
        if len(data) - position < 5:
            raise ValueError("Truncated Qt catalog section")
        tag = data[position]
        length = struct.unpack_from(">I", data, position + 1)[0]
        position += 5
        if length > len(data) - position:
            raise ValueError("Qt catalog section exceeds file bounds")
        block = data[position:position + length]
        position += length
        if tag == 0:
            if length or any(data[position:]):
                raise ValueError("Invalid Qt catalog terminator")
            break
        if tag == 0x69:
            if messages is not None:
                raise ValueError("Repeated Qt message section")
            messages = block
        elif tag == 0xA7 and block:
            language = block.decode("utf-8").casefold().replace("-", "_")
            if language != "tr" and not language.startswith("tr_"):
                raise ValueError("The catalog is not Turkish")
    if messages is None:
        raise ValueError("Qt catalog has no message section")

    position = 0
    source = ""
    translations = []
    record_open = False
    records = 0
    while position < len(messages):
        tag = messages[position]
        position += 1
        if tag == 1:  # Tag_End
            records += 1
            if records > _MAX_RECORDS:
                raise ValueError("Too many Qt translation records")
            # Keep an empty pair for coverage counts of stripped/null records.
            yield source, tuple(translations)
            source, translations, record_open = "", [], False
            continue
        record_open = True
        if len(messages) - position < 4:
            raise ValueError("Truncated Qt message field")
        if tag == 5:  # Tag_Obsolete1 is a fixed four-byte field, not a string.
            position += 4
            continue
        if tag not in (3, 6, 7, 8):
            raise ValueError("Unsupported Qt message tag")
        length = struct.unpack_from(">I", messages, position)[0]
        position += 4
        if tag == 3 and length == 0xFFFFFFFF:  # QString null sentinel.
            length = 0
        if length > _MAX_FIELD_BYTES or length > len(messages) - position:
            raise ValueError("Qt message field exceeds bounds")
        raw = messages[position:position + length]
        position += length
        if tag == 3:
            if length % 2:
                raise ValueError("Invalid UTF-16 Qt translation length")
            translations.append(raw.decode("utf-16-be"))
        elif tag == 6:
            value = raw.rstrip(b"\0").decode("utf-8")
            if source and source != value:
                raise ValueError("Conflicting Qt source fields")
            source = value
        # Context/comment fields are bounded but are not needed for exact
        # label lookup. All genuine catalog variants are valid search aliases.
    if record_open:
        raise ValueError("Unterminated Qt translation record")


def _catalog_paths():
    if _catalog_override is not None:
        return [_catalog_override]
    directories = []
    try:
        from qgis.core import QgsApplication
        for name in ("i18nPath", "pkgDataPath", "prefixPath"):
            method = getattr(QgsApplication, name, None)
            if method:
                value = method()
                if value:
                    base = Path(value)
                    directories.extend((base, base / "i18n", base.parent / "i18n", base / "share" / "qgis" / "i18n"))
    except Exception:
        # QGIS need not exist in standalone unit tests; incomplete/broken
        # installations must not prevent the rest of the palette opening.
        pass
    prefix = os.environ.get("QGIS_PREFIX_PATH")
    if prefix:
        base = Path(prefix)
        directories.extend((base / "i18n", base / "share" / "qgis" / "i18n"))
    paths = []
    seen = set()
    for directory in directories:
        path = directory / "qgis_tr.qm"
        key = os.path.normcase(str(path))
        if key not in seen:
            paths.append(path)
            seen.add(key)
    return paths


@lru_cache(maxsize=1)
def _catalog():
    empty = ({}, Counter(), {"path": "", "records": 0, "label_records": 0,
                             "labels": 0, "skipped_records": 0, "error": "Catalog not found"})
    errors = []
    for path in _catalog_paths():
        try:
            # Read a bounded amount even if the file changes after stat().
            with Path(path).open("rb") as handle:
                data = handle.read(_MAX_CATALOG_BYTES + 1)
            groups = defaultdict(set)
            vocabulary = Counter()
            records = label_records = skipped_records = 0
            for source, translations in _qm_pairs(data):
                records += 1
                english = _plain_label(source)
                if not _usable_label(english):
                    skipped_records += 1
                    continue
                valid_translations = [_plain_label(value) for value in translations]
                valid_translations = [value for value in valid_translations if _usable_label(value)]
                if not valid_translations:
                    skipped_records += 1
                    continue
                label_records += 1
                groups[_label_key(english)].update((english, *valid_translations))
                for word in re.findall(r"[A-Za-z]+", english.casefold()):
                    if len(word) >= 3 or word in _CONNECTORS:
                        vocabulary[word] += 1
            aliases = defaultdict(set)
            for variants in groups.values():
                for value in variants:
                    aliases[_label_key(value)].update(variants)
            index = {key: tuple(sorted(values, key=lambda value: (_label_key(value), value)))
                     for key, values in aliases.items() if key}
            return index, vocabulary, {"path": str(path), "records": records,
                                       "label_records": label_records, "labels": len(index),
                                       "skipped_records": skipped_records, "error": ""}
        except (OSError, ValueError, UnicodeError, struct.error) as exc:
            errors.append(str(exc))
    if errors:
        empty[2]["error"] = errors[-1]
    return empty


def set_catalog_path(path=None):
    """Override the catalog for tests, or pass None to restore discovery."""
    global _catalog_override
    _catalog_override = Path(path) if path is not None else None
    _catalog.cache_clear()
    bilingual_labels.cache_clear()
    bilingual_keywords.cache_clear()


def catalog_status():
    """Return provenance and coverage counters without modifying the locale."""
    return dict(_catalog()[2])


def catalog_match(title):
    """Whether this exact label occurs in the installed bilingual index."""
    return _label_key(title) in _catalog()[0]


def _segment_identifier_word(word, vocabulary):
    if word in vocabulary or not word.isascii() or not word.isalpha() or len(word) > 80:
        return (word,)
    # Require a complete dictionary segmentation; opaque suffixes are never
    # dropped. Prefer fewer words, then more common catalog vocabulary.
    best = {len(word): ((), 0)}
    for start in range(len(word) - 1, -1, -1):
        choices = []
        for end in range(start + 2, min(len(word), start + 40) + 1):
            part = word[start:end]
            if part not in vocabulary or end not in best:
                continue
            suffix, popularity = best[end]
            if len(suffix) >= 7:
                continue
            words = (part,) + suffix
            score = popularity + vocabulary[part]
            choices.append((len(words), -score, words))
        if choices:
            count, negative_score, words = min(choices)
            best[start] = words, -negative_score
    return best.get(0, ((word,), 0))[0]


def _identifier_phrases(identifier, vocabulary):
    identifier = str(identifier)
    if identifier.startswith("mAction"):
        identifier = identifier[len("mAction"):]
    identifier = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", identifier)
    identifier = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", identifier)
    full = normalize(identifier)
    leaf = normalize(identifier.rsplit(":", 1)[-1])
    phrases = []
    for value in (full, leaf):
        if value:
            phrases.append(value)
            parts = []
            for word in value.split():
                parts.extend(_segment_identifier_word(word, vocabulary))
            phrases.append(" ".join(parts))
    return tuple(dict.fromkeys(phrases))


@lru_cache(maxsize=4096)
def bilingual_labels(title, identifier=""):
    """Return genuine catalog label variants plus the current visible title.

    Identifier terms become exact-title aliases only when their complete
    phrase matches an actual catalog label, never merely a word fragment.
    """
    index, vocabulary, _status = _catalog()
    visible = _plain_label(title)
    labels = {_label_key(visible): visible} if visible else {}
    for phrase in (visible, *_identifier_phrases(identifier, vocabulary)):
        for variant in index.get(_label_key(phrase), ()):
            labels.setdefault(_label_key(variant), variant)
    return tuple(labels[key] for key in sorted(labels))


@lru_cache(maxsize=4096)
def bilingual_keywords(title, identifier=""):
    """Return exact English/Turkish label variants and safe identifier terms.

    Missing catalog labels retain English identifier terms. Callers should
    still append their curated synonyms; translation coverage is not complete
    for new tools, third-party plugins, or dynamically formatted labels.
    """
    index, vocabulary, _status = _catalog()
    phrases = list(bilingual_labels(title, identifier))
    phrases.extend(_identifier_phrases(identifier, vocabulary))
    result = {}
    for phrase in phrases:
        if phrase:
            result.setdefault(_label_key(phrase), phrase)
            for variant in index.get(_label_key(phrase), ()):
                result.setdefault(_label_key(variant), variant)
    return " ".join(result[key] for key in sorted(result))
