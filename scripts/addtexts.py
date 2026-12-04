#!/usr/bin/env python3
"""For developers: add texts. Lines of "key|Czech|English" on stdin ("-" English: staff only)."""

import json
import sys
from pathlib import Path

folder = Path(__file__).resolve().parent.parent / "web" / "src" / "locales"
texts = {lang: json.loads((folder / f"{lang}.json").read_text()) for lang in ("cs", "en")}
for line in sys.stdin:
    if not line.strip():
        continue
    key, cs, en = line.rstrip("\n").split("|")
    texts["cs"][key] = cs
    if en != "-":
        texts["en"][key] = en
for lang, values in texts.items():
    (folder / f"{lang}.json").write_text(json.dumps(values, ensure_ascii=False, indent=2) + "\n")
