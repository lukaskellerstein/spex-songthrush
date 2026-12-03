"""Developer helper: add texts to both dictionaries. stdin: {"section.key": ["česky", "english"]}"""

import json
import pathlib
import sys

here = pathlib.Path(__file__).parents[1] / "src" / "i18n"
new = json.load(sys.stdin)
for i, language in enumerate(["cs", "en"]):
    path = here / f"{language}.json"
    data = json.loads(path.read_text())
    for key, pair in new.items():
        section, name = key.split(".", 1)
        data.setdefault(section, {})[name] = pair[i]
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n")
