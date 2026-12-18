# -*- coding: utf-8 -*-
"""Sanitising and translation helpers for catalogue synopsis text.

MetaTube providers occasionally return a complete HTML product page as the
``summary`` field.  Cleaning is deliberately conservative: remove executable
markup and storefront boilerplate, but keep the actual prose and its paragraphs.
"""
import html
import re
from typing import List


_CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
# ``・`` and the katakana length mark ``ー`` are common in Chinese prose too
# (names, lists, and translated titles).  They are punctuation marks rather
# than evidence of a Japanese/Korean sentence, so do not trigger translation
# or mark an otherwise Chinese translation as failed just because of them.
_KANA_HANGUL_RE = re.compile(
    r"[\u3040-\u309f\u30a0-\u30fa\u30fd-\u30ff"
    r"\u31f0-\u31ff\uff66-\uff9f\uac00-\ud7af\u1100-\u11ff]")
# Hiragana and Hangul are grammatical scripts.  Even one such character in a
# predominantly kanji title is strong evidence of Japanese/Korean prose, not
# a Chinese synopsis containing a foreign name.
_HIRAGANA_HANGUL_RE = re.compile(
    r"[\u3041-\u3096\u309d-\u309f\uac00-\ud7af\u1100-\u11ff]")
# Katakana is different: foreign names and loanwords are commonly written in
# katakana inside Chinese translations, so tolerate short names rather than
# sentencing an otherwise Chinese synopsis to repeated translation.
_KATAKANA_RE = re.compile(
    r"[\u30a1-\u30fa\u30fd-\u30ff\u31f0-\u31ff\uff66-\uff9f]")
_LATIN_RE = re.compile(r"[A-Za-z]")
# Count a catalogue identifier such as SSIS-001 or FC2-PPV-123456 as one
# foreign token, not as separate acronym + number fragments.  Pure Latin
# words, including all-caps English phrases, remain full-weight prose.
_LATIN_TOKEN_RE = re.compile(r"[A-Za-z0-9]+(?:[-_][A-Za-z0-9]+)*")
# Product-page synopses often end with a storefront or official-site link.
# Latin letters inside a URL are not evidence that the prose is untranslated.
_URL_RE = re.compile(
    r"(?:https?://|ftp://|www\.)[^\s<>\"'()（）\[\]【】{}，。；：！？、]+",
    re.IGNORECASE)
_SHOPPING_LINE = re.compile(r"^\d+\s*pt(?:あと\d+個)?カートに入れる$")
_BASE64_LINE = re.compile(r"^[A-Za-z0-9+/]{16,}={0,2}$")
_BASE64_TOKEN = re.compile(
    r"(?<![A-Za-z0-9+/])[A-Za-z0-9+/]{16,}={0,2}(?![A-Za-z0-9+/=])")
_CART_INLINE = re.compile(r"\d+\s*pt(?:あと\d+個)?\s*カートに入れる")


def needs_translation(text: str) -> bool:
    """Return True for an apparently Japanese/Korean or non-Chinese text.

    The engine keeps already-Chinese legacy plots intact (important for
    idempotent backfills) and only sends foreign text to the translator.
    Short catalogue numbers are not sent on their own.
    """
    value = str(text or "")
    if _KANA_HANGUL_RE.search(value):
        return True
    without_urls = _URL_RE.sub(" ", value)
    cjk = len(_CJK_RE.findall(without_urls))
    latin = len(_LATIN_RE.findall(without_urls))
    if cjk >= 2 and cjk * 100 >= (cjk + latin) * 45:
        return False
    return bool(cjk or latin)


def is_chinese_plot(text: str) -> bool:
    """Recognise an existing Chinese synopsis that must not be replaced.

    A plot mostly written in Chinese can still be misclassified by
    :func:`needs_translation` when it carries a long Latin URL or product
    names.  Refresh code uses this positive check on the *old* plot so a
    failed translation or an echoed foreign draft never overwrites it.
    Chinese characters must outweigh meaningful foreign prose.  Hiragana or
    Hangul anywhere marks the text as foreign.  Short katakana names or
    loanwords are tolerated in Chinese-dominant prose.  Latin words carry
    full weight (including all-caps titles); only identifiers containing
    digits, such as catalogue numbers and codec tags, are down-weighted.
    """
    value = _URL_RE.sub(" ", clean_plot(text))
    if not value:
        return False
    cjk = len(_CJK_RE.findall(value))
    if cjk < 2:
        return False
    if _HIRAGANA_HANGUL_RE.search(value):
        return False
    katakana = len(_KATAKANA_RE.findall(value))
    latin_weight = 0
    for token in _LATIN_TOKEN_RE.findall(value):
        letters = _LATIN_RE.findall(token)
        if not letters:
            continue
        # Catalogue numbers, resolutions and codecs (SSIS-001, FC2-PPV-…,
        # H264, 1080P) are descriptive identifiers, not English prose.
        latin_weight += 1 if any(char.isdigit() for char in token) else 2
    return cjk > katakana + latin_weight


def clean_plot(value):
    """Strip storefront markup and return readable, paragraph-preserving text."""
    if not isinstance(value, str):
        return ""
    text = value.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    # A product page can be huge.  The real synopsis precedes the storefront
    # markup; cap before regex processing so malformed input cannot be costly.
    text = text[:100_000]
    text = re.sub(r"<(script|style)\b[^>]*>.*?</\1\s*>", "",
                  text, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)
    text = re.sub(r"<%.*?%>", "", text, flags=re.DOTALL)
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.IGNORECASE)
    # Storefront exports sometimes append an encoded image or analytics
    # payload to the same line as real prose. Drop only the token (not the
    # entire paragraph); require a digit so ordinary long English words or
    # book titles are not mistaken for base64.
    text = _BASE64_TOKEN.sub(
        lambda match: "" if re.search(r"\d", match.group(0)) else match.group(0),
        text)

    raw_lines = text.split("\n")
    # FC2's storefront appends related-product cards after the synopsis.  Cut
    # at the first cart line itself.  Never walk backwards by a fixed number
    # of lines: the preceding lines are often the only real prose, especially
    # for a short synopsis.
    for index, line in enumerate(raw_lines):
        if _SHOPPING_LINE.match(line.strip()):
            raw_lines = raw_lines[:index]
            break

    result: List[str] = []
    for line in raw_lines:
        line = line.strip()
        if not line:
            continue
        if "<%" in line or "%>" in line or re.match(r"</?(?:script|style)\b", line, re.I):
            continue
        if re.match(r"^(?:window\s*\[|document\.|var\s+\w+\s*=|let\s+\w+\s*=|const\s+\w+\s*=)", line):
            continue
        if _BASE64_LINE.fullmatch(line) and re.search(r"\d", line):
            continue
        if re.fullmatch(r"[\s\-=_+*~.]{3,}", line):
            continue
        # Storefront card metadata.  Match only complete, unambiguous lines;
        # a title can be arbitrary prose, so never discard a line just because
        # it precedes a cart button.
        if line == "商品名" or re.fullmatch(r"評価\s*\d+(?:\.\d+)?", line):
            continue
        if re.search(r"ptカートに入れる|カートに保存済み", line):
            continue
        # Strip harmless inline tags while retaining their text.
        line = re.sub(r"<[^>]+>", " ", line)
        line = html.unescape(line)
        line = _CART_INLINE.sub("", line)
        line = re.sub(r"[\u00a0\u3000\t ]+", " ", line).strip()
        if not line:
            continue
        if result and line == result[-1]:
            continue
        result.append(line)
    return "\n".join(result).strip()


def split_for_translation(value: str, max_chars: int = 700) -> List[str]:
    """Split long prose at paragraph/sentence boundaries without lost text."""
    text = str(value or "").strip()
    if not text:
        return []
    limit = max(100, int(max_chars))
    if len(text) <= limit:
        return [text]

    pieces: List[str] = []
    for paragraph in text.split("\n"):
        paragraph = paragraph.strip()
        if not paragraph:
            continue
        if len(paragraph) <= limit:
            pieces.append(paragraph)
            continue
        # Keep terminal punctuation and following spaces with the sentence.
        sentences = re.split(r"(?<=[。！？!?])|(?<=\.)(?=\s)", paragraph)
        sentence_buffer = ""
        for sentence in sentences:
            sentence = sentence or ""
            if len(sentence) > limit:
                if sentence_buffer:
                    pieces.append(sentence_buffer.strip())
                    sentence_buffer = ""
                while len(sentence) > limit:
                    pieces.append(sentence[:limit].strip())
                    sentence = sentence[limit:]
                sentence_buffer = sentence
                continue
            if len(sentence_buffer) + len(sentence) > limit:
                if sentence_buffer.strip():
                    pieces.append(sentence_buffer.strip())
                sentence_buffer = sentence
            else:
                sentence_buffer += sentence
        if sentence_buffer.strip():
            pieces.append(sentence_buffer.strip())

    chunks: List[str] = []
    current = ""
    for piece in pieces:
        if not piece:
            continue
        if current and len(current) + 1 + len(piece) > limit:
            chunks.append(current)
            current = piece
        else:
            current = piece if not current else current + "\n" + piece
    if current:
        chunks.append(current)
    return chunks
