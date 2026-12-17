"""Write protocol/fixtures/thought_keys.json from mpservice.thought_texts: every
thought-card key with its English template (as text.table gives it) and its
Turkish one, for app/src/i18n/tr/service.ts.

    python -I -B desktop/service/tools/make_thought_keys.py
"""

import json
import os
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
SERVICE = os.path.dirname(HERE)
sys.path.insert(0, SERVICE)
OUT = os.path.join(os.path.dirname(SERVICE), "protocol", "fixtures", "thought_keys.json")


def main():
    from mpservice import thought_texts
    doc = {"_about": "Every thought-card key, generated from service/mpservice/thought_texts.py by "
                     "service/tools/make_thought_keys.py: the English template (texts.TEXTS, text.table) and the "
                     "Turkish one for app/src/i18n/tr/service.ts. A Turkish template never hangs a suffix on a "
                     "{name}.",
           "count": len(thought_texts.T),
           "keys": {k: {"en": v[0], "tr": v[1]} for k, v in sorted(thought_texts.T.items())}}
    with open(OUT, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(doc, handle, indent=1, ensure_ascii=False)
        handle.write("\n")
    print("thought_keys.json:", len(doc["keys"]), "keys")


if __name__ == "__main__":
    main()
