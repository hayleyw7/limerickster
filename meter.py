"""Conservative English syllable and line-ending checks for generated limericks."""

from functools import lru_cache
import re
import unicodedata

import cmudict


_WORD = re.compile(r"[^\W\d_]+(?:['-][^\W\d_]+)*")
_TARGETS = ({8, 9}, {8, 9}, {5, 6}, {5, 6}, {8, 9})


@lru_cache(maxsize=1)
def _dictionary():
    return cmudict.dict()


@lru_cache(maxsize=4096)
def syllable_counts(word):
    word = "".join(c for c in unicodedata.normalize("NFKD", word.casefold()) if not unicodedata.combining(c))
    entries = _dictionary().get(word)
    if entries:
        return frozenset(sum(sound[-1].isdigit() for sound in entry) for entry in entries)
    if "-" in word:
        return _total_counts(word.split("-"))
    if word.endswith("'s"):
        entries = _dictionary().get(word[:-2])
        if entries:
            return frozenset(
                sum(sound[-1].isdigit() for sound in entry)
                + (entry[-1] in {"S", "Z", "SH", "ZH", "CH", "JH"})
                for entry in entries
            )
    return frozenset()


def _total_counts(words):
    total = {0}
    for word in words:
        counts = syllable_counts(word)
        if not counts:
            return frozenset()
        total = {a + b for a in total for b in counts}
    return frozenset(total)


def check_limerick(poem):
    """Return normalized text and any issues; don't guess an unknown pronunciation."""
    if not isinstance(poem, str):
        return "", ["Return the limerick as text."]
    lines = [line.strip() for line in poem.splitlines() if line.strip()]
    normalized = "\n".join(lines)
    if len(lines) != 5:
        return normalized, [f"Return exactly 5 separate lines; your draft had {len(lines)}."]
    issues, endings = [], []
    for index, (line, target) in enumerate(zip(lines, _TARGETS), 1):
        tokens = _WORD.findall(line.replace("’", "'"))
        endings.append(tokens[-1].casefold() if tokens else "")
        counts = _total_counts(tokens)
        required = " or ".join(map(str, sorted(target)))
        if not counts or any(c.isdigit() for c in line):
            issues.append(
                f"Line {index}: use words with verifiable English pronunciations and spell out numerals. "
                "An uncommon name can stay in the title while the verse uses other profile details."
            )
        elif not counts <= target:
            observed = "/".join(map(str, sorted(counts)))
            words = ", ".join(f"{word}:{'/'.join(map(str, sorted(syllable_counts(word))))}" for word in tokens)
            correction = ""
            if min(counts) > max(target):
                correction = f" Remove at least {max(counts) - max(target)} syllable(s), preferably by dropping a filler word without changing the final rhyme."
            elif max(counts) < min(target):
                correction = f" Add at least {min(target) - min(counts)} syllable(s) without changing the final rhyme."
            issues.append(f"Line {index}: counted {observed} syllables; needs {required}.{correction} Counts by word: {words}.")
    if len(set(endings)) != 5:
        issues.append("Use five distinct line-ending words.")
    return normalized, issues
