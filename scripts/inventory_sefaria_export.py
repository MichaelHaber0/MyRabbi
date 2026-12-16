"""Inventory every edition in the public Sefaria-Export bucket with its license metadata.

Read-only and polite: lists the bucket via the public JSON API, then reads only the first
~16 KB of each per-version JSON file (HTTP Range) because the metadata precedes ``text``.
Resumable (skips already-inventoried object generations). Output: SQLite, git-ignored.

Usage: uv run python scripts/inventory_sefaria_export.py [--prefix json/Tanakh/] [--workers 6]
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from myrabbi.sources.license import classify_license

BUCKET = "sefaria-export"
LIST_URL = f"https://storage.googleapis.com/storage/v1/b/{BUCKET}/o"
OBJ_URL = f"https://storage.googleapis.com/{BUCKET}/"
UA = "MyRabbi-Inventory/0.1 (read-only metadata survey)"
DB_PATH = Path(__file__).resolve().parent.parent / "var" / "corpus" / "inventory.db"
CHUNK = 16384

_STR = r'"((?:[^"\\]|\\.)*)"'
_FIELDS = {
    "language": re.compile(rf'"language"\s*:\s*{_STR}'),
    "title": re.compile(rf'"title"\s*:\s*{_STR}'),
    "version_title": re.compile(rf'"versionTitle"\s*:\s*{_STR}'),
    "version_source": re.compile(rf'"versionSource"\s*:\s*{_STR}'),
    "actual_language": re.compile(rf'"actualLanguage"\s*:\s*{_STR}'),
    "license": re.compile(rf'"license"\s*:\s*{_STR}'),
    "status": re.compile(rf'"status"\s*:\s*{_STR}'),
}
_TEXT_KEY = re.compile(r'"text"\s*:')


def _get(url: str, headers: dict[str, str] | None = None, retries: int = 5) -> bytes:
    delay = 1.0
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, **(headers or {})})  # noqa: S310
            with urllib.request.urlopen(req, timeout=40) as resp:  # noqa: S310
                return bytes(resp.read())
        except urllib.error.HTTPError as exc:
            if exc.code in (429, 500, 502, 503, 504) and attempt < retries - 1:
                time.sleep(delay)
                delay *= 2
                continue
            raise
        except (urllib.error.URLError, TimeoutError):
            if attempt < retries - 1:
                time.sleep(delay)
                delay *= 2
                continue
            raise
    raise RuntimeError("unreachable")


def parse_header(raw: bytes) -> dict[str, str]:
    """Extract top-level metadata strings from the start of a version JSON file."""
    head = raw.decode("utf-8", errors="replace")
    m = _TEXT_KEY.search(head)
    meta_zone = head[: m.start()] if m else head
    out: dict[str, str] = {}
    for key, pat in _FIELDS.items():
        found = pat.search(meta_zone)
        if found:
            try:
                out[key] = json.loads(f'"{found.group(1)}"')
            except ValueError:
                out[key] = found.group(1)
    out["_complete"] = "1" if m else "0"
    return out


def list_objects(prefix: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    token: str | None = None
    while True:
        params = {
            "prefix": prefix,
            "maxResults": "1000",
            "fields": "nextPageToken,items(name,size,generation,md5Hash,updated)",
        }
        if token:
            params["pageToken"] = token
        data = json.loads(_get(f"{LIST_URL}?{urllib.parse.urlencode(params)}"))
        items.extend(data.get("items", []))
        token = data.get("nextPageToken")
        if not token:
            return items


def probe(item: dict[str, Any]) -> dict[str, str]:
    url = OBJ_URL + urllib.parse.quote(item["name"])
    meta: dict[str, str] = {}
    for size in (CHUNK, 65536, 262144):
        raw = _get(url, {"Range": f"bytes=0-{size - 1}"})
        meta = parse_header(raw)
        if meta.get("_complete") == "1" or len(raw) < size:
            break
    return meta


def init_db(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.execute(
        "CREATE TABLE IF NOT EXISTS editions ("
        " name TEXT, generation TEXT, md5 TEXT, size INTEGER, updated TEXT,"
        " categories TEXT, work TEXT, lang_dir TEXT, version_title TEXT, language TEXT,"
        " actual_language TEXT, license_raw TEXT, license_class TEXT, version_source TEXT,"
        " status TEXT, header_complete INTEGER, PRIMARY KEY (name, generation))"
    )
    conn.commit()
    return conn


def split_path(name: str) -> tuple[str, str, str]:
    parts = name.split("/")  # json/<cats...>/<work>/<Lang>/<version>.json
    lang_dir = parts[-2]
    work = parts[-3]
    cats = "/".join(parts[1:-3])
    return cats, work, lang_dir


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--prefix", default="json/")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--db", default=str(DB_PATH))
    args = ap.parse_args(argv)

    conn = init_db(Path(args.db))
    objs = [
        o
        for o in list_objects(args.prefix)
        if o["name"].endswith(".json")
        and not o["name"].endswith("/merged.json")
        and o["name"].count("/") >= 4
        and o["name"].split("/")[-2] in {"English", "Hebrew"}
    ]
    done = {(r[0], r[1]) for r in conn.execute("SELECT name, generation FROM editions")}
    todo = [o for o in objs if (o["name"], o["generation"]) not in done]
    print(f"{len(objs)} version files under {args.prefix}; {len(todo)} to probe", flush=True)

    n = errors = 0
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futs = {pool.submit(probe, o): o for o in todo}
        for fut in as_completed(futs):
            o = futs[fut]
            try:
                meta = fut.result()
            except Exception as exc:
                errors += 1
                print(f"ERR {o['name']}: {type(exc).__name__}", file=sys.stderr, flush=True)
                continue
            cats, work, lang_dir = split_path(o["name"])
            lic = meta.get("license", "")
            conn.execute(
                "INSERT OR REPLACE INTO editions VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    o["name"],
                    o["generation"],
                    o.get("md5Hash"),
                    int(o["size"]),
                    o.get("updated"),
                    cats,
                    work,
                    lang_dir,
                    meta.get("version_title", ""),
                    meta.get("language", ""),
                    meta.get("actual_language", ""),
                    lic,
                    classify_license(lic).value,
                    meta.get("version_source", ""),
                    meta.get("status", ""),
                    1 if meta.get("_complete") == "1" else 0,
                ),
            )
            n += 1
            if n % 250 == 0:
                conn.commit()
                rate = n / (time.time() - t0)
                print(f"  {n}/{len(todo)} ({rate:.1f}/s, {errors} errors)", flush=True)
    conn.commit()
    print(f"done: {n} probed, {errors} errors, {time.time() - t0:.0f}s", flush=True)
    return 0 if errors == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
