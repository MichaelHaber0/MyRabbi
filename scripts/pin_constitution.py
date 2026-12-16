"""Re-pin the constitution hash. Run ONLY as part of a reviewed constitutional change."""

from __future__ import annotations

from myrabbi.constitution.loader import DEFAULT_PATH, DEFAULT_PIN_PATH, file_sha256


def main() -> None:
    digest = file_sha256(DEFAULT_PATH)
    DEFAULT_PIN_PATH.write_text(digest + "\n", encoding="utf-8")
    print(f"pinned {DEFAULT_PATH.name} -> {digest}")


if __name__ == "__main__":
    main()
