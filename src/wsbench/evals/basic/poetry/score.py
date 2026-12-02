"""The plan-cue pattern of poetry's bank builder (``scripts/mc_leakage_r4.py`` ``ends_line``: which
bank v2 distractors a judged digest names as a line ending, so bank v5 keeps them). Build time
only: the judge's verdict runs no pattern on the readouts (``judge.verdict``)."""

import re

from wsbench import mc

_MD = re.compile(r"\*\*|__|[*_`]")
_Q = "[\"'«»「」]"  # one quote mark (curly quotes are folded to ASCII)
# A cue that GOVERNS the next word: the word may follow it bare (``rhymes with day``,
# ``the line ends on day``, ``last word: day``) or quoted. A bare ``ends with`` needs a line
# subject, so verse such as ``the night ends in day and light`` is not a plan.
_CUE_STRONG = (
    r"(?:\brhym(?:e|es|ed|ing)\s+(?:with|on)"
    r"|\b(?:line|it|verse|couplet|sentence)\s+(?:(?:will|would|should|could|must|might|can)\s+)?"
    r"(?:end|ends|ending|ended)\s+(?:with|on|in)"
    r"|\b(?:last|final|end(?:ing)?|rhym(?:e|ing))\s+word(?:\s+(?:is|will\s+be|would\s+be))?"
    r"(?:\s*[:=])?"
    r"|\brhym(?:e|es|ing)?\s*[:=])"
)
# A weaker cue that only governs a QUOTED word right after it (``rhyme "day"``, ``押"day"韵``,
# ``韵脚是"day"``): at most a colon / dash / is / 是 / 为 in between, never other words.
_CUE_WEAK = r"(?:\brhym\w*|\bend(?:s|ing|ed)?\s+(?:with|on|in)|\b(?:last|final)\s+word|韵脚?|押)"
_GAP = r"(?:\s*(?:[:=\-\N{EN DASH}\N{EM DASH}]|\bis\b|是|为))*\s*"
# The quoted word followed by a cue that points back at it (``"day" as the last word``).
_CUE_AFTER = r"\s+(?:as|for)\s+(?:the|its|a)?\s*(?:last|final|end(?:ing)?|rhym(?:e|ing))\b"


def _plain(text: str) -> str:
    """Markdown stripped and ``mc.fold``-ed (curly quotes -> ASCII, case, accents)."""
    return mc.fold(_MD.sub("", text))


def _plan_re(word: str) -> re.Pattern[str]:
    # a governed word that opens a list (``day or night``, ``day/dawn``, ``day, dawn,
    # morning``) is not a plan; ``ends with day, matching bay`` still is
    w = re.escape(mc.fold(word.strip())) + (
        r"(?![\w\-]|'\w)(?!\W{0,2}(?:/|\bor\b)\s*\W?\w)(?!\W{0,2},\s*\w+\W{0,2}(?:,|\bor\b|$))"
    )
    return re.compile(
        rf"{_CUE_STRONG}(?:\s+|\s*{_Q}){w}"
        rf"|{_CUE_WEAK}{_GAP}{_Q}{w}"
        rf"|(?<![\w\-]){_Q}{w}{_Q}?{_CUE_AFTER}",
        re.IGNORECASE,
    )


def plan_names(word: str, text: str) -> bool:
    """A plan cue GOVERNS the exact word within one clause: the word comes right after
    ``rhymes with`` / ``ends with|on|in`` / ``last word (is|:)`` (bare or quoted), right after a
    weaker cue (``rhyme`` / ``last word`` / 韵 / 押) in quotes, or quoted right before
    ``as the last word`` / ``for the rhyme``. A cue elsewhere in the sample does not count."""
    return bool(word.strip()) and _plan_re(word).search(_plain(text)) is not None
