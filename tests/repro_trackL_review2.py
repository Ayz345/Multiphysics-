"""Reviewer's probe for side track L's merge, round 2 (9b6cf20):
stated_answer_value at cases its tests may not try. See problems_trackL_review2.md.

    python tests/repro_trackL_review2.py

Each case: a paragraph, the resolver's question on Wall for a quantity, the
model's `value` and its quote, through the method batch (one-answer client).
Prints kept / refused and why, and flags a verdict that looks wrong. No model,
no window.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

import g4autofill  # noqa: E402
import g4catalog  # noqa: E402
import g4gen  # noqa: E402
import g4regions  # noqa: E402
import g4study  # noqa: E402

config = g4gen.default_config()
config["volumes"] = [{"name": "Wall", "shape": "box",
                      "params": {"half_x": 1.0, "half_y": 1.0, "half_z": 1.0},
                      "unit": "cm", "material": "G4_Fe", "mother": "World",
                      "pos": {"x": 0.0, "y": 0.0, "z": 0.0}, "pos_unit": "cm"}]
spec = g4regions.SystemSpec.from_config(config)
planner = g4autofill.Planner(None, spec)


def hole_for(quantity):
    return g4study.Open(question=f"What sets the {quantity} in Wall? Nothing here works it out",
                        quantity=quantity, where="Wall", blocking=True, kind="state",
                        options=[])


def run(label, quantity, paragraph, value, quote, expect):
    draft = g4autofill.Draft()

    class One:
        def chat_json(self, *_a, **_k):
            return {"answers": [{"question": 0, "value": value,
                                 "evidence": quote, "why": "scripted"}]}

    planner.client = One()
    try:
        planner._answer_method_batch(paragraph, draft, [hole_for(quantity)])
    except Exception as e:  # a refusal is an outcome
        print(f"{label}: RAISED {type(e).__name__}: {e}")
        return
    kept = [a for _h, a, _w in draft.answers]
    said = [w for w in draft.warnings if "unanswered" in w.lower() or "Left" in w]
    got = "kept" if kept else "refused"
    flag = "" if got == expect else f"   <-- expected {expect}"
    print(f"{label}: value {value!r} quote {quote!r} -> {got} {kept} "
          f"{('| ' + said[0][:150]) if said and not kept else ''}{flag}")


for q in ("temperature", "power_density", "neutron_flux", "k_eff"):
    e = g4catalog.quantity(q)
    print(f"quantity {q}: unit {getattr(e, 'unit', None)!r}")
print()
P = "The wall is held at 500 K for an hour."
run("T1 K, equal", "temperature", P, 500.0, "held at 500 K", "kept")
run("T2 K, other number", "temperature", P, 42.0, "held at 500 K", "refused")
run("T3 seconds for a temperature", "temperature",
    "Where is the wall after 10 seconds?", 10.0, "after 10 seconds", "refused")
P = "The wall sits at 226.85 °C."
run("T4 Celsius quote, Kelvin value", "temperature", P, 500.0, "at 226.85 °C", "kept")
run("T5 Celsius quote, the Celsius number as K", "temperature", P, 226.85, "at 226.85 °C", "refused")
P = "The wall starts at -20 °C."
run("T6 negative Celsius", "temperature", P, 253.15, "at -20 °C", "kept")
P = "It is held at 500K."
run("T7 no space before K", "temperature", P, 500.0, "at 500K", "kept")
P = "Its temperature is 5e2 K."
run("T8 exponent", "temperature", P, 500.0, "is 5e2 K", "kept")
P = "Duvar 26,85 °C sıcaklıkta tutuluyor."
run("T9 Turkish decimal comma", "temperature", P, 300.0, "26,85 °C", "kept")
P = "The hot face is held at 310 K and the cold face at 300 K."
run("T10 two temperatures", "temperature", P, 310.0,
    "held at 310 K and the cold face at 300 K", "refused")
P = "Power density is 5 kW/m3 in the wall."
run("T11 kW/m3 for W/m3", "power_density", P, 5000.0, "is 5 kW/m3", "kept")
run("T12 the kW number as W/m3", "power_density", P, 5.0, "is 5 kW/m3", "refused")
P = "The multiplication factor is 1.02."
run("T13 a quantity with no unit", "k_eff", P, 1.02, "factor is 1.02", "kept")
P = "Keff is 1.02 after 3 cycles."
run("T14 no unit, two bare numbers", "k_eff", P, 1.02, "1.02 after 3 cycles", "refused")
P = "The wall is held at 500 K."
run("T15 quote not in the paragraph", "temperature", P, 500.0, "held at 500 kelvin", "refused")

print()
print("quoted_in of a quote that ends in a bare number at a sentence's end:")
for paragraph, quote in (("The multiplication factor is 1.02.", "factor is 1.02"),
                         ("The multiplication factor is 1.02 today", "factor is 1.02")):
    print(f"  {paragraph!r} / {quote!r}: {g4autofill.quoted_in(quote, paragraph)}")
