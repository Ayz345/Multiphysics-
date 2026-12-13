"""Write protocol/fixtures/assistant_apply_*.json from the running service:
one call `assistant.apply` accepts (story A's block, its words quoted) and
one it refuses (a start temperature the words do not say). The tests pin
them (tests/test_assistant_apply.py, Pinned). No model, no network.

    python -I -B desktop/service/tools/capture_apply.py
"""

import json
import os
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
SERVICE = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(SERVICE, "tests"))
FIXTURES = os.path.join(os.path.dirname(SERVICE), "protocol", "fixtures")

# story A's direction (the evaluation set's T01)
TEXT = ("10 cm'lik bir küp, 316 paslanmaz çelik. İçinde sabit 100 W ısıtıcı var, çevresinden yalıtılmış. "
        "Bir günde ne kadar ısınır? 250 °C'yi geçmesin.")


def build(client):
    """[(file name, state, request, result)] in the order they are made."""
    client.call("study.new")
    turn = client.call("study.snapshot", label="turn 1")["id"]
    accepted = {"tool": "part.add", "text": TEXT, "turn": turn,
                "input": {"shape": "box", "name": "Blok", "size": {"x": 10, "y": 10, "z": 10}, "unit": "cm",
                          "material": {"source": "library", "name": "316 stainless steel"},
                          "source": "stated", "sources": {"name": "proposed"},
                          "quotes": {"size": "10 cm'lik bir küp", "material": "316 paslanmaz çelik",
                                     "shape": "küp"}}}
    refused = {"tool": "part.edit", "text": TEXT, "turn": turn,
               "input": {"part": "Blok", "changes": {"temperature": {"value": 20, "unit": "C"}},
                         "source": "stated", "quotes": {"temperature": "250 °C'yi geçmesin"}}}
    out = []
    for name, state, params in (
            ("assistant_apply_accepted.json", "story A's block from the person's words: size, material and "
                                              "shape stated (each read from its quote), the name proposed", accepted),
            ("assistant_apply_refused.json", "a start temperature the person did not say, sent as stated: "
                                             "refused, the study unchanged", refused)):
        out.append((name, state, {"method": "assistant.apply", "params": params},
                    client.request("assistant.apply", params)))
    return out


def main():
    import support
    for name, state, request, result in build(support.Client()):
        with open(os.path.join(FIXTURES, name), "w", encoding="utf-8", newline="\n") as handle:
            json.dump({"state": state, "request": request, "result": result}, handle, ensure_ascii=False, indent=1)
            handle.write("\n")
        print("wrote", name, os.path.getsize(os.path.join(FIXTURES, name)), "bytes")


if __name__ == "__main__":
    main()
