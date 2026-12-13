"""Fetch the Phase 0 proof-of-concept corpus from Sefaria's public API (read-only, free).

Reproducibility: every item pins an exact ref + edition; every stored segment records its
request URL, fetch time and a SHA-256 of the text. ``--verify`` re-fetches and reports drift.
Limitation (honest): the Sefaria API exposes no snapshot id, so the "snapshot" recorded is the
fetch date; a pinned Sefaria-Export git commit is the intended Phase 1 mechanism.

Policy: items whose edition license fails ``LicensePolicy`` are NOT stored (only a rejection
record without text is written). Negative-control items must be rejected, else the run fails.

Usage:  uv run python scripts/fetch_poc_corpus.py [--verify]
"""

from __future__ import annotations

import json
import sys
import time
import urllib.parse
import urllib.request
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from myrabbi.errors import SourceRejectedError
from myrabbi.sources import Edition, Provenance, SourceSegment, SourceStore
from myrabbi.sources.license import classify_license
from myrabbi.sources.models import sha256_text

ROOT = Path(__file__).resolve().parent.parent
POC_DIR = ROOT / "data" / "poc"
USER_AGENT = "MyRabbi-PoC/0.0 (read-only research fetch)"

Fetcher = Callable[[str], dict[str, Any]]


def http_fetch(url: str) -> dict[str, Any]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})  # noqa: S310
    with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310
        data: dict[str, Any] = json.load(resp)
    time.sleep(1.0)  # be polite to a free public API
    return data


def request_url(api_base: str, ref: str, language: str, version_title: str) -> str:
    # Sefaria expects underscores in place of spaces inside the version title.
    family = {"he": "hebrew", "arc": "hebrew", "en": "english"}[language]
    q = urllib.parse.urlencode({"version": f"{family}|{version_title.replace(' ', '_')}"})
    return f"{api_base}{urllib.parse.quote(ref.replace(' ', '_'), safe='_,')}?{q}"


def segment_from_response(
    data: dict[str, Any], *, language: str, version_title: str, url: str, fetched_at: datetime
) -> SourceSegment:
    if "error" in data:
        raise SourceRejectedError(f"API error: {str(data['error'])[:80]}")
    matches = [
        v
        for v in data.get("versions", [])
        if v.get("versionTitle") == version_title and v.get("language") == language
    ]
    if len(matches) != 1:
        raise SourceRejectedError("requested edition not returned exactly once")
    v = matches[0]
    text = v.get("text")
    if not isinstance(text, str) or not text.strip():
        raise SourceRejectedError("text is not a single non-empty segment string")
    try:
        return SourceSegment(
            ref=data["ref"],
            work=data.get("indexTitle") or data.get("book") or data["ref"],
            text=text,
            edition=Edition(
                provider="sefaria",
                version_title=v["versionTitle"],
                version_source=v.get("versionSource") or "",
                license=v.get("license") or "",
                language=language,
            ),
            provenance=Provenance(
                fetched_at=fetched_at,
                url=url,
                snapshot=f"sefaria-api-v3@{fetched_at.date().isoformat()}",
                content_sha256=sha256_text(text),
            ),
        )
    except (ValidationError, KeyError) as exc:
        raise SourceRejectedError(f"API record failed validation: {type(exc).__name__}") from exc


def build(
    manifest: dict[str, Any], fetch: Fetcher, now: datetime
) -> tuple[list[SourceSegment], list[dict[str, str]]]:
    """Return (accepted segments, rejection records). Raises if a negative control is accepted."""
    store = SourceStore()
    accepted: list[SourceSegment] = []
    rejected: list[dict[str, str]] = []
    try:
        for item in manifest["items"]:
            url = request_url(
                manifest["api_base"], item["ref"], item["language"], item["version_title"]
            )
            data = fetch(url)
            try:
                seg = segment_from_response(
                    data,
                    language=item["language"],
                    version_title=item["version_title"],
                    url=url,
                    fetched_at=now,
                )
                store.add(seg)  # enforces the license policy
            except SourceRejectedError as exc:
                reason = str(exc)
                lic = ""
                for v in data.get("versions", []):
                    if v.get("versionTitle") == item["version_title"]:
                        lic = str(v.get("license"))
                rejected.append(
                    {
                        "ref": item["ref"],
                        "version_title": item["version_title"],
                        "reported_license": lic,
                        "license_class": classify_license(lic).value,
                        "reason": reason,
                        "role": item["role"],
                    }
                )
                if item["role"] == "expect":
                    raise SourceRejectedError(
                        f"expected item rejected: {item['ref']}: {reason}"
                    ) from exc
                continue
            if item["role"] == "negative_control":
                raise SourceRejectedError(f"negative control was ACCEPTED: {item['ref']}")
            accepted.append(seg)
    finally:
        store.close()
    return accepted, rejected


def main(argv: list[str]) -> int:
    manifest = json.loads((POC_DIR / "manifest.json").read_text(encoding="utf-8"))
    corpus_path = POC_DIR / "corpus.jsonl"
    now = datetime.now(UTC).replace(microsecond=0)
    accepted, rejected = build(manifest, http_fetch, now)

    if "--verify" in argv:
        old = {
            (s["ref"], s["edition"]["version_title"]): s["provenance"]["content_sha256"]
            for s in map(json.loads, corpus_path.read_text(encoding="utf-8").splitlines())
        }
        drift = [
            (s.ref, s.edition.version_title)
            for s in accepted
            if old.get((s.ref, s.edition.version_title)) != s.provenance.content_sha256
        ]
        print(f"verified {len(accepted)} segments; drift: {drift or 'none'}")
        return 1 if drift else 0

    corpus_path.write_text("".join(s.model_dump_json() + "\n" for s in accepted), encoding="utf-8")
    (POC_DIR / "rejected.json").write_text(
        json.dumps(rejected, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"stored {len(accepted)} segments, rejected {len(rejected)} (negative controls)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
