"""
Reviewer's repro, stage 7b review 29: M3, round 1 (1ec3f3e).

    python tests/repro_stage7b_review29.py

FAILS on 1ec3f3e. No window. In the app's Python (no FMPy) the FMU is held by
the worker under .venv-engines, as a study's run holds it; the FMU copy is made
in a temporary folder.

  AG1  an FMU with state events that declares canGetAndSetFMUstate="true" is
       opened and admitted (the purity detour reads 0.0), and its events never
       fire under the importer: nothing in g4fmu or g4fmu_worker asks for event
       indicators, calls fmi2CompletedIntegratorStep, enters event mode or uses
       get/set FMU state - the flag is only read, to refuse when it is false.
       tests/fmu/trip_heater_me.fmu with that one attribute changed (as Dymola
       and other exporters declare it): the library's Hysteresis should switch
       the heater off at 313.15 K (FMPy's own simulation: max 313.150 K, 304.7 K
       at 400 s); held by the importer the heater stays on, 342.2 K at 400 s.
       Either the FMU is refused by name, or its events fire.
"""

import os
import shutil
import sys
import tempfile
import unittest
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import g4fmu  # noqa: E402

TRIP = os.path.join(ROOT, "tests", "fmu", "trip_heater_me.fmu")
T_HIGH = 313.15


def flag_true_copy(folder):
    """trip_heater_me.fmu, its modelDescription.xml declaring canGetAndSetFMUstate="true" - nothing else changed."""
    out = os.path.join(folder, "trip_heater_me_flag_true.fmu")
    with zipfile.ZipFile(TRIP) as zin, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "modelDescription.xml":
                data = data.replace(b'canGetAndSetFMUstate="false"', b'canGetAndSetFMUstate="true"')
            zout.writestr(item, data)
    return out


class AG1AnFMUWithEventsThatDeclaresItsState(unittest.TestCase):

    def test_it_is_refused_by_name_or_its_events_fire(self):
        folder = tempfile.mkdtemp(prefix="repro29_")
        self.addCleanup(shutil.rmtree, folder, True)
        path = flag_true_copy(folder)
        try:
            backend = g4fmu.open_fmu(path, "the trip heater", {})
            g4fmu.admit(backend, "the trip heater", {})
        except g4fmu.FMURefused as error:
            self.assertIn("event", str(error))
            return
        self.addCleanup(backend.close)
        x, t, h, hottest = list(backend.info["x0"]), 0.0, 0.5, 0.0
        f = lambda tt, xx: backend.evaluate(tt, xx, {}, [])[0]  # noqa: E731
        while t < 200.0 - 1e-9:
            k1 = f(t, x)
            k2 = f(t + h / 2, [a + h / 2 * b for a, b in zip(x, k1)])
            k3 = f(t + h / 2, [a + h / 2 * b for a, b in zip(x, k2)])
            k4 = f(t + h, [a + h * b for a, b in zip(x, k3)])
            x = [a + h / 6 * (b + 2 * c + 2 * d + e) for a, b, c, d, e in zip(x, k1, k2, k3, k4)]
            t += h
            hottest = max(hottest, x[0])
        self.assertLess(hottest, T_HIGH + 0.5,
                        f"admitted, and its heater never tripped: {hottest:.3f} K by 200 s against the band's "
                        f"{T_HIGH} K - its events do not fire under the importer")


if __name__ == "__main__":
    print("M3 ROUND-1 FINDING (review 29)")
    unittest.main(verbosity=1)
