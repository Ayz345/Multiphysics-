"""Write protocol/fixtures/thought_*.json for Cards 1-3 from the running
service (in this process, with the tests' temp roots), and
protocol/fixtures/thought_keys.json from texts (make_thought_keys).

    python -I -B desktop/service/tools/capture_thought.py
"""

import json
import os
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
SERVICE = os.path.dirname(HERE)
sys.path.insert(0, SERVICE)
sys.path.insert(0, os.path.join(SERVICE, "tests"))
sys.path.insert(0, HERE)

import support  # noqa: E402  (temp roots, the person's catalog replaced)
import thought_stories  # noqa: E402
import make_thought_keys  # noqa: E402
from capture import neutral_paths  # noqa: E402  (the folders written in their neutral form)

FIXTURES = os.path.join(os.path.dirname(SERVICE), "protocol", "fixtures")


def document(story, state, request, reply):
    return {"_from": "service/tools/capture_thought.py (the running service, in process; pinned by "
                     "tests/test_thought.py)",
            "_story": story, "_state": state, "request": request, "result": reply}


def main():
    written = 0
    for build in thought_stories.STORIES:
        client = support.Client()
        for name, story, state, request, reply in build(client):
            with open(os.path.join(FIXTURES, name), "w", encoding="utf-8", newline="\n") as handle:
                text = json.dumps(document(story, state, request, reply), indent=1, ensure_ascii=False)
                handle.write(neutral_paths(text) + "\n")
            written += 1
            print("wrote", name)
    make_thought_keys.main()
    print(written, "fixtures")


if __name__ == "__main__":
    main()
