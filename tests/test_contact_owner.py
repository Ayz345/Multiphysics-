"""One contact, one conductor, one flow (core findings F-1 and F-5; R-158, R-159).

A contact was conducted by a stack AND by every lumped domain of the model, whoever owned the bodies: the second term sat in the
stack's first cell whichever face touched, so energy was made, a mirrored pair was not mirrored, and a lumped body elsewhere
conducted a contact of two stacks. And a stack's `net_power`, which the ledger integrates, read no contact at all. Bodies here
are 1 x 2 x 2 cm boxes side by side on x, touching on 4 cm2; nothing is sourced.
"""

import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import g4blocks                                            # noqa: E402,F401
import g4compile                                           # noqa: E402
import g4domain                                            # noqa: E402
import g4gen                                               # noqa: E402
import g4molecule                                          # noqa: E402
import g4regions                                           # noqa: E402
import g4study                                             # noqa: E402

CELLS = {"nodes": 10}


def compiled(bodies, domains, t_end=1.0, dt=0.1, held=(), ledger=False):
    """bodies: (name, place on x in cm, start K); domains: (method, bodies)."""
    config = g4gen.default_config()
    config["volumes"] = [
        {"name": name, "shape": "box", "mother": "World", "unit": "cm", "params": {"half_x": 0.5, "half_y": 1.0, "half_z": 1.0},
         "pos": {"x": float(x), "y": 0, "z": 0}, "pos_unit": "cm", "material": "G4_Cu", "sensitive": True}
        for name, x, _t in bodies]
    spec = g4regions.SystemSpec.from_config(config)
    for name, _x, kelvin in bodies:
        spec.regions[name].mixture = g4molecule.Mixture([(g4molecule.lookup("UO2"), 1)], density=10.4)
        spec.regions[name].temperature = kelvin
        spec.regions[name].fixed_temperature = name in held
    study = g4study.Study("contact owner")
    study.goals = [g4study.Goal(quantity="temperature", where=[bodies[0][0]])]
    for method, where in domains:
        study.domains.append(g4study.Domain(capability="heat", method=method, where=list(where),
                                            params=dict(CELLS) if method == "stack_1d" else {}, why="asked for"))
    if ledger:
        study.domains.append(g4study.Domain(capability="conservation", method="ledger", where=[b[0] for b in bodies],
                                            params={}, why="asked for"))
    study.schedule.update(t_end=t_end, dt=dt)
    plan = g4compile.compile_study(study, spec)
    assert plan.wired(), plan.problems
    return plan


def model_of(plan):
    return next(b for b in plan.model.blocks.values() if isinstance(b, g4domain.CoupledModel))


def start(plan):
    model = model_of(plan)
    model._external_inputs = {}
    y = list(model.initial_state())
    model.last_state = y
    return model, y


def capacities(model, y):
    """Heat capacity of each temperature slot, by slot: (body, J/K)."""
    out = {}
    for (group, name), owner in model._owner.items():
        if group != "temperature":
            continue
        base, width = model.span("temperature", name)
        for k in range(width):
            out[base + k] = (name, owner._blocks[name][0].capacity_of(k, y[base + k]) if isinstance(owner, g4domain.HeatStack1D)
                             else model.region(name).heat_capacity(model.at_temperature(y, name)))
    return out


def watts(model, y, dy):
    """Watts into each body by dT/dt times capacity, and their sum."""
    by = {}
    for slot, (name, capacity) in capacities(model, y).items():
        by.setdefault(name, []).append(dy[slot] * capacity)
    by = {name: math.fsum(values) for name, values in by.items()}
    return by, math.fsum(by.values())


def held_joules(model, y):
    """What each body holds above its start by its own owner's account, and the sum."""
    out = {}
    for (group, name), owner in model._owner.items():
        if group == "temperature":
            out[name] = owner.stored_energy(model, y, model.region(name))
    return out


def cells(model, y, name):
    base, width = model.span("temperature", name)
    return y[base:base + width]


class NoContactIsConductedTwice(unittest.TestCase):

    def evaluated(self, bodies, domains, **kwargs):
        model, y = start(compiled(bodies, domains, **kwargs))
        dy = model.derivatives(0.0, y, {})
        by, total = watts(model, y, dy)
        return model, y, by, total

    def balanced(self, by, total):
        self.assertLess(abs(total), 1e-9 * max(abs(v) for v in by.values()))

    ARRANGEMENTS = (("S on the left, named first", [("S", 0, 400.0), ("L", 1, 300.0)]),
                    ("S on the right, named first", [("S", 1, 400.0), ("L", 0, 300.0)]),
                    ("S on the left, named second", [("L", 1, 300.0), ("S", 0, 400.0)]),
                    ("S on the right, named second", [("L", 0, 300.0), ("S", 1, 400.0)]))

    def test_a_lumped_body_beside_a_stack(self):
        for title, bodies in self.ARRANGEMENTS:
            with self.subTest(title):
                model, y, by, total = self.evaluated(bodies, [("stack_1d", ["S"]), ("lumped", ["L"])])
                self.balanced(by, total)
                self.assertLess(by["S"], 0.0)
                stack = next(d for d in model.domains if isinstance(d, g4domain.HeatStack1D))
                dy = [0.0] * len(y)
                g4domain.conduct_contacts(stack, model, y, dy)
                once, _sum = watts(model, y, dy)
                for name in ("S", "L"):
                    self.assertAlmostEqual(by[name], once[name], delta=1e-9 * abs(once[name]))
                self.assertIs(model.contact_owner("S", "L"), stack)
                self.assertIs(model.contact_owner("L", "S"), stack)

    def test_the_flow_is_the_stacks_own_series(self):
        """Half a cell of the stack and the lump's characteristic length, in series: 1 cm long S of 10 cells (0.5 mm half a
        cell), the lump's V/A = 4e-6 / 16e-4 m. By hand from the materials the bodies carry."""
        model, y, by, _total = self.evaluated([("S", 0, 400.0), ("L", 1, 300.0)], [("stack_1d", ["S"]), ("lumped", ["L"])])
        s, lump = model.region("S"), model.region("L")
        area = 4e-4
        k_s = s.conductivity(400.0)
        k_l = lump.conductivity(300.0)
        series = 0.0005 / (k_s * area) + 0.0025 / (k_l * area)
        self.assertAlmostEqual(by["L"], 100.0 / series, delta=1e-6 * 100.0 / series)

    def test_a_lumped_body_elsewhere_adds_nothing(self):
        for domains in ([("stack_1d", ["S1", "S2"])], [("stack_1d", ["S1"]), ("stack_1d", ["S2"])]):
            with self.subTest(domains=domains):
                alone = self.evaluated([("S1", 0, 400.0), ("S2", 1, 300.0)], domains)[2]
                model, y, beside, total = self.evaluated([("S1", 0, 400.0), ("S2", 1, 300.0), ("L", 5, 300.0)],
                                                         domains + [("lumped", ["L"])])
                self.balanced(beside, total)
                self.assertEqual(beside["L"], 0.0)
                for name in ("S1", "S2"):
                    self.assertAlmostEqual(beside[name], alone[name], delta=1e-12 * abs(alone[name]))

    def test_two_lumped_domains_conduct_as_one(self):
        one = self.evaluated([("A", 0, 400.0), ("B", 1, 300.0)], [("lumped", ["A", "B"])])[2]
        two = self.evaluated([("A", 0, 400.0), ("B", 1, 300.0)], [("lumped", ["A"]), ("lumped", ["B"])])
        self.balanced(two[2], two[3])
        self.assertEqual(one, two[2])

    def test_three_in_a_row_each_contact_once(self):
        bodies = [("A", 0, 400.0), ("B", 1, 300.0), ("C", 2, 250.0)]
        one = self.evaluated(bodies, [("lumped", ["A", "B", "C"])])[2]
        two = self.evaluated(bodies, [("lumped", ["A"]), ("lumped", ["B", "C"])])
        self.balanced(two[2], two[3])
        self.assertEqual(one, two[2])

    def test_who_owns_a_contact(self):
        model, _y = start(compiled([("A", 0, 400.0), ("B", 1, 300.0)], [("lumped", ["A"]), ("lumped", ["B"])]))
        lumps = {d.where[0]: d for d in model.domains if isinstance(d, g4domain.HeatLumped)}
        self.assertIs(model.contact_owner("A", "B"), lumps["A"])
        self.assertIs(model.contact_owner("B", "A"), lumps["B"])
        self.assertIs(model.contact_owner("nobody", "B"), lumps["B"])
        self.assertIsNone(model.contact_owner("nobody", "nowhere"))

    def test_a_held_body_takes_no_temperature_of_it(self):
        model, y, by, _total = self.evaluated([("S", 0, 400.0), ("L", 1, 300.0)], [("stack_1d", ["S"]), ("lumped", ["L"])], held=("L",))
        self.assertEqual(by["L"], 0.0)
        self.assertLess(by["S"], 0.0)


class ItIsMirrored(unittest.TestCase):

    def ended(self, bodies, domains, t_end):
        plan = compiled(bodies, domains, t_end=t_end, dt=0.1)
        plan.run()
        model = model_of(plan)
        return model, model.last_state

    def test_which_face_touches_changes_nothing(self):
        rows = []
        for bodies, contact in (([("S", 0, 400.0), ("L", 1, 300.0)], -1), ([("S", 1, 400.0), ("L", 0, 300.0)], 0)):
            model, y = self.ended(bodies, [("stack_1d", ["S"]), ("lumped", ["L"])], 2.0)
            s = cells(model, y, "S")
            joules = held_joules(model, y)
            # nothing made: what the stack lost the lump holds
            self.assertLess(abs(math.fsum(joules.values())), 1e-6 * abs(joules["S"]))
            rows.append((cells(model, y, "L")[0], s[contact], s[-1 - contact if contact == 0 else 0]))
        for left, right in zip(*rows):
            self.assertAlmostEqual(left, right, delta=1e-6)

    def test_two_alike_at_both_ends_stay_alike(self):
        for t_end in (2.0, 10.0):
            model, y = self.ended([("L1", 0, 300.0), ("S", 1, 400.0), ("L2", 2, 300.0)],
                                  [("stack_1d", ["S"]), ("lumped", ["L1", "L2"])], t_end)
            s = cells(model, y, "S")
            self.assertAlmostEqual(cells(model, y, "L1")[0], cells(model, y, "L2")[0], delta=1e-6)
            self.assertAlmostEqual(s[0], s[-1], delta=1e-6)

    def test_two_profiles_either_side_of_a_lump_stay_alike(self):
        for t_end in (2.0, 10.0):
            model, y = self.ended([("S1", 0, 400.0), ("L", 1, 300.0), ("S2", 2, 400.0)],
                                  [("stack_1d", ["S1", "S2"]), ("lumped", ["L"])], t_end)
            one, two = cells(model, y, "S1"), cells(model, y, "S2")
            for left, right in zip(one, reversed(two)):
                self.assertAlmostEqual(left, right, delta=1e-6)


class TheLedgerReadsTheFlowTheModelApplies(unittest.TestCase):

    CASES = (("a lump beside a stack", [("S", 0, 400.0), ("L", 1, 300.0)], [("stack_1d", ["S"]), ("lumped", ["L"])]),
             ("two stacks, one domain", [("S1", 0, 400.0), ("S2", 1, 300.0)], [("stack_1d", ["S1", "S2"])]),
             ("two stacks, two domains", [("S1", 0, 400.0), ("S2", 1, 300.0)], [("stack_1d", ["S1"]), ("stack_1d", ["S2"])]),
             ("two lumps, one domain", [("A", 0, 400.0), ("B", 1, 300.0)], [("lumped", ["A", "B"])]),
             ("two lumps, two domains", [("A", 0, 400.0), ("B", 1, 300.0)], [("lumped", ["A"]), ("lumped", ["B"])]),
             ("three in a row", [("L", 0, 300.0), ("S", 1, 400.0), ("M", 2, 350.0)], [("stack_1d", ["S"]), ("lumped", ["L", "M"])]))

    def test_net_power_is_what_the_model_gives_the_body(self):
        for title, bodies, domains in self.CASES:
            with self.subTest(title):
                model, y = start(compiled(bodies, domains))
                dy = model.derivatives(0.0, y, {})
                by, _total = watts(model, y, dy)
                for domain in model.domains:
                    if not hasattr(domain, "net_power"):
                        continue
                    for region in domain.regions(model):
                        got = domain.net_power(model, y, {}, region)
                        self.assertAlmostEqual(got, by[region.name], delta=1e-9 * abs(by[region.name]))

    def test_the_balance_closes_over_a_run(self):
        for title, bodies, domains in self.CASES:
            with self.subTest(title):
                result = compiled(bodies, domains, t_end=100.0, dt=0.5, ledger=True).run()
                for name, _x, _t in bodies:
                    self.assertNotEqual(result.final("model.energy_in@" + name), 0.0)
                    self.assertLess(abs(result.final("model.energy_balance@" + name)), 1e-4)


if __name__ == "__main__":
    unittest.main(verbosity=2)
