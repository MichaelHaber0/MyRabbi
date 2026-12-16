"""UI strings (English / Hebrew). Hebrew lives in ``strings/he.json`` as literal text.

``t()`` returns HTML-ESCAPED text, so templates can interpolate it directly. Arguments are plain
text and are escaped as well. The Hebrew strings are an ENGINEERING DRAFT: UNVERIFIED by a native
speaker or a reviewing rabbi.
"""

from __future__ import annotations

import html
import json
from functools import lru_cache
from pathlib import Path
from typing import Literal

Lang = Literal["en", "he"]
LANGS: tuple[Lang, ...] = ("en", "he")
_DIR = Path(__file__).parent / "strings"


@lru_cache(maxsize=4)
def catalog(lang: str) -> dict[str, str]:
    if lang not in LANGS:
        raise ValueError("unsupported language")
    data = json.loads((_DIR / f"{lang}.json").read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in data.items()
    ):
        raise ValueError("string catalogue must be a flat str->str object")
    return data


def pick_lang(value: str | None, default: Lang = "en") -> Lang:
    return "he" if value == "he" else "en" if value == "en" else default


def direction(lang: str) -> Literal["rtl", "ltr"]:
    return "rtl" if lang == "he" else "ltr"


class Translator:
    def __init__(self, lang: Lang) -> None:
        self.lang: Lang = lang
        self._c = catalog(lang)

    def raw(self, key: str, **kw: object) -> str:
        """Unescaped formatted text (for titles etc. that are escaped by the caller)."""
        template = self._c[key]  # KeyError on a missing key is deliberate (tests enforce parity)
        return template.format(**{k: str(v) for k, v in kw.items()}) if kw else template

    def __call__(self, key: str, **kw: object) -> str:
        return html.escape(self.raw(key, **kw), quote=True)
