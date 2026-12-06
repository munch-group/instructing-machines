#!/usr/bin/env python3
"""Put the frozen pixi course files back at their old paths in the rendered book.

After the swap, the site publishes the uv course folder under uv/. Students on
a pixi-era folder (retakers, re-exam students, TAs) still run an `im` from
before uv, which fetches the course folder, its pixi.toml and pixi.lock from
the site root and the projects from project-files/. Those were built for the
last time before the swap and attached to the book repo's `pixi-final` GitHub
release. The publish workflow downloads that release into docs/_pixi-final/
before rendering, and this, run from post-render, copies it into the book:

    _pixi-final/instructing-machines.zip  ->  _book/instructing-machines.zip
    _pixi-final/pixi.toml, pixi.lock      ->  _book/
    _pixi-final/project-files-*.zip       ->  _book/project-files/*.zip
    _pixi-final/project-files-index.txt   ->  _book/project-files/index.txt

It runs on every render, so the second render `quarto publish` does cannot
leave them out. With no docs/_pixi-final/ (a local render) it does nothing.
Remove it, and the release, a term after the last re-exam on a pixi folder.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

DOCS = Path(__file__).resolve().parent.parent / "docs"
FROZEN = DOCS / "_pixi-final"
BOOK = DOCS / "_book"
PROJECT_PREFIX = "project-files-"


def main() -> int:
    if not FROZEN.is_dir():
        print("restore_pixi_final: no docs/_pixi-final/, nothing to restore")
        return 0
    copied = 0
    for source in sorted(FROZEN.iterdir()):
        name = source.name
        if name.startswith(PROJECT_PREFIX):
            stem = name[len(PROJECT_PREFIX):]
            target = BOOK / "project-files" / stem
        else:
            target = BOOK / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        copied += 1
    if not (BOOK / "pixi.toml").is_file() or not (BOOK / "instructing-machines.zip").is_file():
        print("restore_pixi_final: the release is missing the pixi folder files",
              file=sys.stderr)
        return 1
    print(f"restore_pixi_final: put back {copied} frozen pixi file(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
