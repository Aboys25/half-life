import unicodedata
from datetime import datetime, timezone


def utc_now_iso(now=None):
    return (now or datetime.now(timezone.utc)).astimezone(timezone.utc) \
        .isoformat().replace("+00:00", "Z")


def clean_name(text):
    """Strip control / bidi-override characters from token names.

    Real long-tail names include U+202E and friends; a research dataset
    should not ship text that reorders itself in a reader's terminal.
    """
    if not text:
        return None
    out = "".join(c for c in str(text)
                  if unicodedata.category(c) not in ("Cc", "Cf"))
    return out.strip() or None
