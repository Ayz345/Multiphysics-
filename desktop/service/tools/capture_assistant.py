"""Write protocol/fixtures/assistant_*.json from the running service: story B
at the mockup's states (?soru, ?acik, ?kontrol), driven through the thought edits the way the app
drives them for the assistant (`source`, `place`, `assistant.ask`,
`study.snapshot`), with the tests' temp roots. No model, no network.

    python -I -B desktop/service/tools/capture_assistant.py
"""

import json
import os
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
SERVICE = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(SERVICE, "tests"))
import support  # noqa: E402

FIXTURES = os.path.join(os.path.dirname(SERVICE), "protocol", "fixtures")
CELLS = ["Hücre A", "Hücre B", "Hücre C"]
BARRIERS = ["Bariyer AB", "Bariyer BC"]
ORDER = ["Hücre A", "Bariyer AB", "Hücre B", "Bariyer BC", "Hücre C"]
CELL_RECIPE = {"source": "custom", "name": "Hücre karışımı",
               "components": [["Ethanol", 18.0], ["Graphite", 30.0], ["Copper", 22.0], ["Alumina", 30.0]],
               "basis": "mole"}
DIRECTION = ("Yan yana üç lityum hücre, aralarında ince PTFE bariyer. Ortadaki bir dakika sonra iki dakika boyunca "
             "500 W ısınıyor; hücreler 25 °C havaya ısı kaybediyor. Ortadaki yarım saatte 150 °C'yi geçer mi?")


class Recorder:
    def __init__(self, client):
        self.c = client
        self.calls = []

    def call(self, method, **params):
        reply = self.c.call(method, **params)
        self.calls.append({"method": method, "params": params})
        return reply


def write(name, state, request, result):
    from unittest import mock
    del mock
    payload = {"state": state, "request": request, "result": result}
    with open(os.path.join(FIXTURES, name), "w", encoding="utf-8", newline="\n") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=1)
        handle.write("\n")
    print("wrote", name, os.path.getsize(os.path.join(FIXTURES, name)), "bytes")


def drafted(r):
    """?soru: five parts side by side (each leans on the one before), the
    barriers PTFE (the person's word, asked as the check says), the sizes and
    the cells' material asked."""
    r.call("study.new")
    r.call("study.snapshot", label="turn 1")
    previous = None
    for name in ORDER:
        params = {"shape": "box", "name": name, "source": "stated"}
        if previous:
            params["place"] = {"against": previous, "face": "x+"}
        r.call("part.add", **params)
        previous = name
    r.call("part.material", parts=BARRIERS, choice={"source": "library", "name": "PTFE (Teflon)"}, source="stated")
    return r.call("assistant.ask", questions=[
        {"fields": [f"part:{p}/size" for p in CELLS], "prompt": "Hücrelerin ölçüsü (üçü aynı)"},
        {"fields": [f"part:{p}/size" for p in BARRIERS], "prompt": "Bariyerin kalınlığı (\"ince\" dedin)"},
        {"fields": [f"part:{p}/material" for p in CELLS], "prompt": "Hücrenin maddesi"}])


def applied(r):
    """?acik: the answers given (sizes, the cells' recipe), the effects, the
    goal and the duration from the words; the cells' start proposed."""
    for p in CELLS:
        r.call("part.edit", part=p, changes={"size": {"x": 6.2, "y": 12.5, "z": 15}, "unit": "cm"})
        r.call("part.edit", part=p, changes={"temperature": {"value": 20, "unit": "C"}}, source="proposed")
    for p in BARRIERS:
        r.call("part.edit", part=p, changes={"size": {"x": 0.3, "y": 12.5, "z": 15}, "unit": "cm"})
    r.call("part.material", parts=CELLS, choice=CELL_RECIPE)
    e1 = r.call("effect.add", kind="heating", parts=["Hücre B"], source="stated")["card"]["open"]["row"][7:]
    r.call("effect.set", effect=e1, amounts={"power": {"value": 500, "unit": "W"}}, source="stated",
           time={"shape": "pulse", "start": {"value": 60, "unit": "s"}, "lasts": {"value": 120, "unit": "s"}})
    e2 = r.call("effect.add", kind="heat_loss", parts=CELLS, source="stated")["card"]["open"]["row"][7:]
    r.call("effect.set", effect=e2, amounts={"surroundings": {"value": 25, "unit": "C"}}, source="stated")
    r.call("effect.set", effect=e2, amounts={"h": {"value": 12, "unit": "W/m2/K"}})
    r.call("study.set_sentence", text="Ortadaki hücre 150 °C'yi geçer mi?")
    g = r.call("goal.add", quantity="temperature", source="stated")["card"]["open"]["row"][5:]
    r.call("goal.set", goal=g, where=["Hücre B"], limit={"sense": "not_above", "value": 150, "unit": "C"},
           source="stated")
    r.call("study.set_kind", duration={"value": 30, "unit": "min"}, source="stated")
    return e1, e2, g


def main():
    from mpservice import thought
    r = Recorder(support.Client())
    asked = drafted(r)
    system = r.call("thought.card", card="system")
    write("assistant_B_1_questions.json",
          "?soru: the direction drafted as far as it goes; the sizes and the cells' material asked, not made up",
          {"method": "assistant.ask"}, {"ask": asked, "system": system})
    applied(r)
    open_b = r.call("thought.card", card="system", open={"row": "part:Hücre B"})
    write("assistant_B_2_applied.json", "?acik: your words and answers applied; the cells' start proposed",
          {"method": "thought.card", "params": {"card": "system", "open": {"row": "part:Hücre B"}}}, open_b)
    write("assistant_B_3_checkup.json", "?kontrol: the model-free check-up", {"method": "study.checkup"},
          r.call("study.checkup"))
    write("assistant_B_4_snapshot.json", "the turn strip: what the turn changed since its snapshot",
          {"method": "study.snapshot_summary", "params": {"id": "s1"}}, r.call("study.snapshot_summary", id="s1"))
    for card in thought.CARDS:
        write(f"assistant_B_5_digest_{card}.json", f"thought.digest of the {card} card at ?acik",
              {"method": "thought.digest", "params": {"card": card}}, r.call("thought.digest", card=card))
    write("assistant_B_6_confirm.json", "the proposal confirmed: nothing waits",
          {"method": "study.confirm", "params": {"all": True, "card": "system"}},
          r.call("study.confirm", all=True, card="system"))
    write("assistant_tools.json", "assistant.tools for story B's vocabulary", {"method": "assistant.tools"},
          r.call("assistant.tools"))
    checks = []
    for quote, kind, value, unit in [("bir dakika sonra", "time.start", 1, "min"),
                                     ("iki dakika boyunca", "time.lasts", 2, "min"),
                                     ("yarım saatte", "time", 30, "min"), ("500 W", "load:heat_load", 500, "W"),
                                     ("25 °C", "temperature", 25, "C"), ("150 °C", "temperature", 150, "C")]:
        checks.append({"params": {"quote": quote, "kind": kind, "value": value, "unit": unit},
                       "result": r.c.call("assistant.check_stated", text=DIRECTION, quote=quote, value=value,
                                          unit=unit, kind=kind)})
    for quote in ("lityum hücre", "PTFE bariyer"):
        checks.append({"params": {"quote": quote}, "result": r.c.call("assistant.check_material", text=DIRECTION,
                                                                      quote=quote)})
    write("assistant_check_stated.json", "story B's direction through the stated reader and the material check "
          "(the text is the call's own and is not kept)", {"text": DIRECTION}, checks)


if __name__ == "__main__":
    main()
