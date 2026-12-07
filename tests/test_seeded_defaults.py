"""What every door seeds is what nothing stated is, wherever the catalogue's
words give a zero or a blank a meaning (stage 6b, milestone M1b).

Every door that makes a domain - the resolver, the chooser's answer, the
method dialog, Add phenomenon - writes the catalogue's default for every
parameter into it. Stage 6b's first review found the stress methods reading
those seeded zeros as zeros (N1, mended in the milestone's resolution), and
the scan behind it (`seeded_defaults.scan`) found the same defect in a dozen
more methods, listed as known in `tests/test_review_stage6b.py` until this
milestone:

  fatigue.miner              stress_amplitude: seeded, no swing - no fatigue
                             ("Leave at zero to take a fraction of the mean
                             stress")
  crack_growth.paris         stress_range: no growth; max_length: no
                             through-wall ceiling ("Zero uses the body's own
                             thickness")
  corrosion.parabolic        Q_linear: a surface reaction with no activation
                             energy ("Zero uses the same energy as the
                             diffusion term")
  flow_network (both)        density: a coolant of 1e-6 kg/m3 ("Zero uses the
                             body's own")
  flow_network.resistance    mass_flow: a stated flow of zero whatever the
                             pump's head
  flow_network.natural_circ. hot: an empty name, so the loop ran on the body's
                             starting temperature ("Blank uses this body")
  every schedule             stop: stopped at the first instant ("Zero runs to
                             the end of the clock") - heat, dose, flux, flow
                             and current schedules alike
  motion.rate_limited        initial_position: 0.0 under words that say blank
                             takes it from the geometry
  creep.norton               Q: declared on the method as 280 labelled kJ/mol,
                             which won over the parameter table's 280e3 J/mol,
                             and read in J/mol - a creep a thousand times too
                             easy (Gate's word: the inline one was the stray)
  heat.stack_1d              nodes: declared twice too, 20 on the method over
                             the table's 10 - declared once now, 20, as every
                             door seeded and every shipped stack states (Gate's
                             word); the code's fallback for a stack built with
                             no settings stays 10, listed with its cause

Each is read now as nothing stated (`Domain.stated_or`, a blank falling
through to the body, a blank default, one declaration). No shipped file
states any of these at zero or blank, so no shipped study moves; only what a
door seeds does. A study a person saved from the app before this milestone
carries what the door seeded as stated values - Norton's Q = 280 among them -
and keeps them, as stated values are kept (stage 5d); nothing here second-
guesses a stated number. Every test here fails on the code before this
milestone.

No solver, no display.
"""

import math
import os
import sys
import unittest
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for folder in (ROOT, HERE):
    if folder not in sys.path:
        sys.path.insert(0, folder)
os.chdir(ROOT)

import g4catalog            # noqa: E402
import g4domain             # noqa: E402
import g4gen                # noqa: E402
import g4molecule           # noqa: E402
import g4regions            # noqa: E402
import g4study              # noqa: E402
import g4system             # noqa: E402

g4catalog._ensure_registered()
D = g4domain.DOMAINS


def seeded(ident, **base):
    """What every door writes: the catalogue's default for every parameter,
    and the numbers a case states over them."""
    capability, method = ident.split(".", 1)
    spec = g4catalog.capability(capability).method(method)
    params = {p.name: p.default for p in spec.params}
    params.update(base)
    return params


def body(material="316 stainless steel", temperature=800.0, z=0.0):
    cfg = g4gen.default_config()
    cfg["volumes"] = [{
        "name": "Part", "shape": "box",
        "params": {"half_x": 5.0, "half_y": 5.0, "half_z": 5.0},
        "unit": "cm", "material": "G4_Fe", "mother": "World",
        "pos": {"x": 0, "y": 0, "z": z}, "pos_unit": "cm",
        "color": "0.7 0.7 0.7 0.5", "sensitive": False}]
    spec = g4regions.SystemSpec.from_config(cfg)
    spec.regions["Part"].mixture = g4molecule.material(material).mixture()
    spec.regions["Part"].temperature = temperature
    return spec


def run(domains, sources=None, t_end=3600.0, dt=60.0):
    """The app's own integrator on one body, as tests/test_new_domains.py
    runs its smoke cases."""
    import g4blocks
    model = g4system.System("seeded")
    model.solver.update({"integrator": "ros2", "t_end": t_end, "dt": dt})
    coupled = g4domain.CoupledModel("model", body(), domains)
    model.add(coupled)
    coupled.configure()
    for port, value in (sources or {}).items():
        tag = "src_" + port.replace("@", "_").replace(".", "_")
        model.add(g4blocks.Constant(tag, {"value": value}))
        model.connect(tag, "out", "model", port)
    return model.run()


class ASeededDefaultIsNothingStated(unittest.TestCase):
    """A domain made by a door that seeds the catalogue computes what the
    same method computes with nothing stated."""

    def same(self, seeded_run, blank_run, names):
        got = {n: seeded_run.final(n) for n in names}
        want = {n: blank_run.final(n) for n in names}
        for name in names:
            self.assertAlmostEqual(got[name], want[name],
                                   delta=1e-9 * max(abs(want[name]), 1e-30),
                                   msg=f"{name}: seeded {got[name]!r}, "
                                       f"nothing stated {want[name]!r}")
        return want

    def test_a_fatigue_and_a_crack_under_a_held_stress(self):
        def domains(seed):
            stated = {
                "thermal_stress.constrained_1d": {},
                "fatigue.miner": {"cycles_per_second": 1.0},
                "crack_growth.paris": {"cycles_per_second": 1.0, "C": 3e-12,
                                       "m": 3.0, "a0": 1e-3}}
            return [g4domain.HeatLumped()] + [
                D[ident](params=seeded(ident, **base) if seed else dict(base))
                for ident, base in stated.items()]
        sources = {"heat_source@Part": 200.0}
        want = self.same(run(domains(True), sources), run(domains(False), sources),
                         ["model:Part:usage", "model:Part:a"])
        # The seeded zeros hid these: a usage that accumulates, a crack that
        # grows.
        self.assertGreater(want["model:Part:usage"], 0.0)
        self.assertGreater(want["model:Part:a"], 1e-3)

    def test_a_parabolic_oxide_takes_its_own_activation_energy(self):
        def domains(seed):
            ident, base = "corrosion.parabolic", {"kp0": 1e-4, "Q": 140e3}
            return [g4domain.HeatLumped(),
                    D[ident](params=seeded(ident, **base) if seed else dict(base))]
        sources = {"heat_source@Part": 500.0}
        self.same(run(domains(True), sources), run(domains(False), sources),
                  ["model:Part:x", "model:Part:loss"])

    def test_a_loop_of_the_bodys_own_coolant_flows_on_its_own_heat(self):
        def domains(seed):
            ident = "flow_network.natural_circulation"
            base = {"cold_temperature": 300.0, "K": 20.0, "height": 3.0}
            return [g4domain.HeatLumped(),
                    D[ident](params=seeded(ident, **base) if seed else dict(base))]
        sources = {"heat_source@Part": 3000.0}
        want = self.same(run(domains(True), sources), run(domains(False), sources),
                         ["model.mass_flow@Part"])
        self.assertGreater(want["model.mass_flow@Part"], 0.0)

    def test_a_pumped_loop_of_the_bodys_own_coolant_flows_on_its_head(self):
        def domains(seed):
            ident = "flow_network.resistance"
            base = {"pressure_rise": 2.5e5, "K": 12.0, "flow_area": 0.02}
            return [g4domain.HeatLumped(),
                    D[ident](params=seeded(ident, **base) if seed else dict(base))]
        sources = {"heat_source@Part": 400.0}
        want = self.same(run(domains(True), sources), run(domains(False), sources),
                         ["model.mass_flow@Part", "model.velocity@Part"])
        self.assertGreater(want["model.mass_flow@Part"], 0.0)

    def test_a_schedule_with_no_stop_runs_to_the_end_of_the_clock(self):
        for ident in ("heat_load.profile", "dose_schedule.profile",
                      "flux_schedule.profile", "flow_schedule.profile",
                      "electrical_load.profile"):
            base = {"shape": "constant", "value": 100.0}
            source = D[ident](params=seeded(ident, **base))
            blank = D[ident](params=dict(base))
            for t in (0.0, 10.0, 1e6):
                self.assertEqual(source.value(t), blank.value(t), (ident, t))
                self.assertEqual(source.value(t), 100.0, (ident, t))

    def test_a_drive_starts_where_the_geometry_puts_it(self):
        ident = "motion.rate_limited"
        region = body(z=3.0).regions["Part"]
        seeded_start = D[ident](params=seeded(ident)).start_position(region)
        blank_start = D[ident](params={}).start_position(region)
        self.assertEqual(seeded_start, blank_start)
        self.assertEqual(blank_start, 3.0)


class NortonCreepIsInJoules(unittest.TestCase):
    """Gate's (b): the creep a door makes and the one written with no Q creep
    at one rate - the table's 280e3 J/mol, which the method reads in J/mol."""

    class Held:
        """A body held at 900 K under 100 MPa: all `rate` asks of a model."""

        @staticmethod
        def temperature(y, name):
            return 900.0

        @staticmethod
        def input(u, quantity, name):
            return 100e6 if quantity == "stress_vm" else 0.0

    def test_seeded_and_written_with_no_q_creep_alike_at_900_k(self):
        ident = "creep.norton"
        body = SimpleNamespace(name="Part")
        seeded_rate = D[ident](params=seeded(ident)).rate(self.Held, None, body, None)
        blank_rate = D[ident](params={}).rate(self.Held, None, body, None)
        self.assertEqual(seeded_rate, blank_rate)
        # A (sigma/sigma_ref)^n exp(-Q/RT): 1e-10 * 100^5 * exp(-280e3 / RT).
        expected = 1e-10 * 100.0 ** 5 * math.exp(
            -280e3 / (g4domain.GAS_CONSTANT * 900.0))
        self.assertAlmostEqual(blank_rate, expected, delta=1e-12 * expected)
        spec = g4catalog.capability("creep").method("norton")
        (q,) = [p for p in spec.params if p.name == "Q"]
        self.assertEqual((q.default, q.unit), (280e3, "J/mol"))


# Parameters declared both on a method and in METHOD_PARAMS with a different
# default or unit, laid before Gate and not touched: {(method, name): why}.
# Empty: Norton's Q (M1b, on Gate's word) and heat.stack_1d's nodes (declared
# once now, 20, on Gate's word) were the two.
DECLARED_TWICE = {}


class ADeclarationIsMadeOnce(unittest.TestCase):
    """Gate's (a): no method declares a parameter on itself and in the
    parameter table with a different default or unit. The one on the method
    wins (`g4catalog._attach_params` adds a table entry only where the name is
    new), so the table's - often what the code reads - is silently shadowed:
    that is how Norton's activation energy came to be 280 labelled kJ/mol."""

    def test_no_parameter_is_declared_twice_two_ways(self):
        twice = set()
        for key, table in g4catalog.METHOD_PARAMS.items():
            capability, _, method_id = key.partition(".")
            cap = g4catalog.capability(capability)
            method = cap.method(method_id) if cap else None
            if method is None:
                continue
            for entry in table:
                own = next((p for p in method.params if p.name == entry.name),
                           None)
                if own is None or own is entry:
                    continue
                if own.default != entry.default or \
                        (own.unit or "") != (entry.unit or ""):
                    twice.add((key, entry.name))
        self.assertEqual(sorted(twice - set(DECLARED_TWICE)), [],
                         "a parameter is declared on its method and in the "
                         "table with a different default or unit: lay it "
                         "before Gate before touching it")
        self.assertEqual(sorted(set(DECLARED_TWICE) - twice), [],
                         "a listed double declaration is gone: take it off")


class EveryWrappedBlockByBothDoors(unittest.TestCase):
    """M1b's first review, T1: a wrapped block is handed its settings by
    `BlockDomain` - the quantity `watch` names, a `PARAM_INPUTS` constant, the
    block's own params - and the doors differed there, unseen by the source
    scan: `watch` absent measured a quantity called '$watch', a constant
    absent read 0.0, a block's own default beat the catalogue's (a radiator
    losing heat by conduction to 0 K; a demo Mo-99 chain run in any body).
    Now nothing stated is the catalogue's, as every door seeds it. Asked by
    running them - Reviewer's method (S1), which found it - each of the eight
    made by a door and made with nothing stated, on one heated body: the same
    numbers, or the same refusal. Fails on 2149458 for the five Reviewer
    named."""

    WRAPPED = ["trips.threshold", "control_loop.pid", "control_loop.on_off",
               "semiconductor_damage.lifetime_damage", "embrittlement.hardening",
               "depletion.bateman", "radiative_exchange.gray_ambient",
               "convection.correlation"]

    @staticmethod
    def outcome(ident, params):
        try:
            result = run([g4domain.HeatLumped(), D[ident](params=params)],
                         {"heat_source@Part": 200.0}, t_end=600.0)
        except g4system.SystemError as error:
            return (type(error).__name__, str(error))
        return {name: result.final(name) for name in sorted(result.data)
                if not name.startswith("time")}

    def test_the_eight_are_every_wrapped_block(self):
        self.assertEqual(sorted(cls.ID for cls in g4domain.WRAPPED),
                         sorted(self.WRAPPED))

    def test_each_computes_or_refuses_alike_by_both_doors(self):
        for ident in self.WRAPPED:
            with self.subTest(ident):
                self.assertEqual(self.outcome(ident, seeded(ident)),
                                 self.outcome(ident, {}))

    def test_a_radiator_stated_with_nothing_radiates_to_a_room(self):
        # It used to lose heat by conduction to 0 K.
        domain = D["radiative_exchange.gray_ambient"](params={})
        self.assertEqual(domain._block_params()["mode"], "radiation")
        self.assertEqual(domain._setting("ambient_temperature", 0.0), 293.15)

    def test_a_decay_chain_stated_with_nothing_asks_for_its_nuclides(self):
        # It used to run a demo Mo-99 chain in whatever body it was put.
        kind, words = self.outcome("depletion.bateman", {})
        self.assertEqual(kind, "NeedsInput")
        self.assertIn("list at least one nuclide", words)


class ASetpointOrALimitIsGiven(unittest.TestCase):
    """M1b's first review, T2, placed by Gate: a number with no meaningful
    default is an input, not a default. A PID's setpoint, an on-off switch's
    limit and a trip's limit were seeded 0.0 and 1.0 on a temperature - every
    door's PID drove its body toward 0 K, and a trip added by Add phenomenon
    fired at 1 K. Now the catalogue gives none, in words, and a domain nobody
    gave one is refused as an input nobody gave, by name."""

    ASKS = {"control_loop.pid": "setpoint", "control_loop.on_off": "limit",
            "trips.threshold": "limit"}

    def test_the_catalogue_seeds_no_number(self):
        for ident, key in self.ASKS.items():
            capability, method = ident.split(".", 1)
            spec = g4catalog.capability(capability).method(method)
            (param,) = [p for p in spec.params if p.name == key]
            self.assertIsNone(param.default, ident)
            self.assertIn("Nothing is assumed", param.help, ident)

    def test_every_door_asks_for_it_by_name(self):
        for ident, key in self.ASKS.items():
            for params in (seeded(ident), {}):
                with self.assertRaises(g4system.NeedsInput, msg=ident) as caught:
                    run([g4domain.HeatLumped(), D[ident](params=params)],
                        {"heat_source@Part": 200.0}, t_end=120.0)
                self.assertEqual(caught.exception.region, "Part")
                self.assertIn(f"state {key}, in the unit of temperature",
                              str(caught.exception))

    def test_stated_it_runs_and_a_stated_zero_is_a_zero(self):
        # A setpoint of zero is a real setpoint, and is not read as nothing.
        for value in (800.0, 0.0):
            run([g4domain.HeatLumped(),
                 D["control_loop.pid"](params=seeded("control_loop.pid",
                                                     setpoint=value))],
                {"heat_source@Part": 200.0}, t_end=120.0)

    def test_the_shipped_trips_state_their_limits_and_compile(self):
        import g4compile
        for name in ("06_battery_runaway", "20_ev_crash"):
            study = g4study.Study.load(os.path.join(ROOT, "studies",
                                                    name + ".json"))
            self.assertIsNone(g4compile.refusal(study, study.spec()), name)

    def test_a_goal_on_a_position_brings_no_pid_and_asks_what_moves_it(self):
        # Measured (probe t2_controllers.py): the resolver brought a PID on its
        # own for a goal on position or position_demand - "Movement needs
        # it" - in 224 of the goals a person could add to a shipped file, over
        # the 47 files M1b measured; 228 since milestone 3b added the wall
        # placed from two files, whose two bodies bring four of their own
        # (measured per file: m3b\pid_count.py); 246 since 3c added the tube
        # bank, whose nine bodies bring eighteen (m3c_pid_count.py). From
        # M1b each asked for the PID's setpoint, about the first body it
        # claimed. Stage 7 (Gate's ruling on 6b's hand-over): none brings a
        # PID; each asks what moves the goal's own body, and adopts nothing.
        # 255 such goals, not 246: nine more on 22a420b brought no PID - in
        # 01_msr a position on Core, Vessel or Jacket was answered by
        # extending the Rod's stated schedule to that body, and a
        # position_demand was a gap; in couette_study a movement was adopted
        # with no controller. Each of the nine asks now too (measured:
        # stage7_measurements/m1, the 22a420b export).
        import glob
        import reopen_sweep
        files = sorted(glob.glob(os.path.join(ROOT, "studies", "*.json"))) + \
            sorted(glob.glob(os.path.join(ROOT, "examples", "engines",
                                          "*study*.json")))
        asked = 0
        for path in files:
            probe = g4study.Study.load(path)
            view = g4catalog.SystemView(probe.spec())
            quantities = {g.quantity for g in probe.goals}
            for body in view.names():
                for quantity in ("position", "position_demand"):
                    if (quantity in quantities
                            or reopen_sweep.owner_of(probe, quantity, body, view)
                            or not probe._candidates(quantity, body, view)):
                        continue
                    study = g4study.Study.load(path)
                    spec = study.spec()
                    study.goals.append(g4study.Goal(ask=quantity,
                                                    quantity=quantity,
                                                    where=[body]))
                    study.resolve(g4catalog.SystemView(spec))
                    self.assertFalse(
                        [d for d in study.domains if not d.kept()
                         and d.capability in ("control_loop", "motion")],
                        (path, body))
                    question = [o for o in study.open
                                if (o.quantity, o.where) == (quantity, body)]
                    self.assertEqual(len(question), 1, (path, body))
                    self.assertEqual((question[0].kind, question[0].blocking,
                                      question[0].provisional),
                                     ("choice", True, ""), (path, body))
                    self.assertTrue(question[0].question.startswith(
                        f"What moves {body}?"), (path, body))
                    asked += 1
        # 259 since stage 7's two examples: the slab and the converged
        # pellet, one body each, asked position and position_demand; 263
        # since stage 7b's M2, the heated plate's two bodies, the same two;
        # 265 since its M3, the natural loop's one body, the same two; 363
        # since stage 8's M2-14, KRUSTY's 49 bodies, the same two; 461
        # since its M3-6, the free run's 49 bodies, the same two; 463 since
        # stage B5's P-7 (82f9143), study 29's one body, Fuel, the same two.
        self.assertEqual(asked, 463)


if __name__ == "__main__":
    program = unittest.main(exit=False, verbosity=1)
    if program.result.wasSuccessful():
        print("\nWHAT EVERY DOOR SEEDS IS WHAT NOTHING STATED IS, EVERYWHERE")
    sys.exit(0 if program.result.wasSuccessful() else 1)
