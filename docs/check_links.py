"""Verify every internal link and anchor in docs/*.html resolves.

Run from the repository root:  python3 docs/check_links.py
Exits non-zero and prints each broken link. External URLs are skipped
(they cannot be verified offline); internal file links and #anchors
are checked against the files and id attributes on disk.
"""
import re
import sys
from pathlib import Path

DOCS = Path(__file__).resolve().parent
HREF = re.compile(r'(?:href|src)="([^"]+)"')
ID = re.compile(r'id="([^"]+)"')


def main() -> int:
    pages = sorted(DOCS.glob("*.html"))
    ids = {p.name: set(ID.findall(p.read_text(encoding="utf-8"))) for p in pages}
    broken = []
    checked = 0
    for page in pages:
        for target in HREF.findall(page.read_text(encoding="utf-8")):
            if target.startswith(("http://", "https://", "mailto:")):
                continue
            checked += 1
            file_part, _, anchor = target.partition("#")
            dest = file_part or page.name
            if not (DOCS / dest).exists():
                broken.append(f"{page.name}: missing file {target}")
            elif anchor and dest in ids and anchor not in ids[dest]:
                broken.append(f"{page.name}: missing anchor {target}")
    print(f"checked {checked} internal links across {len(pages)} pages")
    if broken:
        print("BROKEN LINKS:")
        for line in broken:
            print(f"  {line}")
        return 1
    print("all internal links OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
