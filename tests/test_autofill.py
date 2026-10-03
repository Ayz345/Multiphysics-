"""
What a language model says, and what the app is willing to believe of it.

The feature is not "a model fills in the form". It is "a model proposes, and
nothing invented survives the check". So none of this checks that a model is
clever - there is no model here at all. It scripts one that is confidently
wrong in every way a real one is wrong, and checks that each wrong thing is
either corrected onto something legal or dropped and reported:

    a quantity that is misspelled, and one that does not exist
    a limit that belongs to a different quantity
    a body name nothing is called, in a goal and in a load
    an external condition the catalog has never heard of
    a run length written as "40 years" where a number was asked for
    a method choice that was not one of the options offered
    an answer to a question that was never asked

The other half is what it must *not* do without an explicit model operation.
This scripted request asks only about the study, so the check is that the
existing bodies come out the far side byte for byte identical.

The wire is checked the same way, against a stub server that behaves like the
awkward half of the ecosystem: it refuses a JSON schema, and its first answer
is prose with no JSON in it at all.
"""

import copy
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import g4autofill
import g4catalog
import g4compile
import g4gen
import g4llm
import g4molecule
import g4regions
import g4study

CHECKS = []


def check(claim, ok, detail=""):
    CHECKS.append((claim, bool(ok), detail))
    return ok


check("the LLM transport accepts only this computer",
      g4llm.is_local_url("http://127.0.0.1:11434")
      and g4llm.is_local_url("http://localhost:1234/v1")
      and not g4llm.is_local_url("https://example.com/v1"))


# ===========================================================================
# A system the user built, which this study-only request may not touch
# ===========================================================================

def user_model():
    config = g4gen.default_config()
    config["volumes"] = [
        {"name": "Coolant", "shape": "tube",
         "params": {"rmax": 150.0, "rmin": 0.0, "half_z": 200.0}, "unit": "cm",
         "material": "G4_WATER", "mother": "World",
         "pos": {"x": 0.0, "y": 0.0, "z": 0.0}, "pos_unit": "cm",
         "color": "0.2 0.5 1.0 0.5", "sensitive": False},
        {"name": "Wall", "shape": "tube",
         "params": {"rmax": 170.0, "rmin": 150.0, "half_z": 200.0},
         "unit": "cm", "material": "G4_STAINLESS-STEEL", "mother": "World",
         "pos": {"x": 0.0, "y": 0.0, "z": 0.0}, "pos_unit": "cm",
         "color": "0.6 0.6 0.6 0.5", "sensitive": False},
    ]
    spec = g4regions.SystemSpec.from_config(config)
    spec.regions["Coolant"].mixture = g4molecule.Mixture([("Water", 1.0)])
    spec.regions["Coolant"].temperature = 573.0
    spec.regions["Wall"].mixture = g4molecule.Mixture(
        [("Iron", 0.70), ("Chromium", 0.18), ("Nickel", 0.12)], basis="mass")
    spec.regions["Wall"].temperature = 563.0
    return config, spec


# ===========================================================================
# A model that is confidently wrong
# ===========================================================================

class ScriptedModel:
    """Answers the focused stages the way a small model actually does."""

    def __init__(self):
        self.pass_no = 0
        self.last_prompt = ""
        self.prompts = []

    def chat_json(self, messages, schema=None, cancel=None, log=None):
        self.last_prompt = messages[-1]["content"]
        self.prompts.append(self.last_prompt)
        if ("THE CURRENT MODEL" in self.last_prompt
                and "operations" in self.last_prompt):
            return {"operations": []}
        self.pass_no += 1
        method = getattr(self, "_pass_%d" % self.pass_no, None)
        return method() if method else self._settings_pass()

    def _settings_pass(self):
        choices = []
        for line in self.last_prompt.splitlines():
            if line.startswith('METHOD "'):
                choices.append({"choice": line.split('"')[1], "params": {},
                                "param_evidence": {}})
        return {"methods": choices}

    def _pass_1(self):
        return {
            "title": "Vessel wall embrittlement",
            "summary": "A steel wall against hot water under a fast flux.",
            "study_type": "lifetime",
            "rigor": "safety",
            # It also tries to redesign the system, which is not its job and
            # is not read: there is nowhere in the schema for it to land.
            "bodies": [{"name": "Reactor", "shape": "sphere",
                        "params": {"rmax": 500.0}}],
            "new_molecules": [{"name": "Handwavium", "formula": "Hw"}],
            "goals": [
                {"ask": "does the wall stay tough", "quantity": "dbtt_shift",
                 "where": ["Wall"], "against": "dbtt_limit"},
                # The body name quoted back with the gloss it was shown with
                # still stuck to it - this module's own formatting coming home.
                {"ask": "how hot is the coolant", "quantity": "temprature",
                 "where": ['"Coolant" - a tube of Water 100%'],
                 "against": "yield_ss316"},
                {"ask": "nonsense", "quantity": "gobbledegook", "where": []},
                {"ask": "how hot somewhere else", "quantity": "temperature",
                 "where": ["Atlantis"]},
            ],
        }

    def _pass_2(self):
        return {
            "loads": [
                # A conversion the model is entitled to make: 155 bar in Pa.
                {"load": "ambient_pressure", "where": [], "value": 1.55e7,
                 "note": "sitting at 155 bar"},
                # The exponent slip a real 7B makes, quoting the right words.
                {"load": "neutron_flux", "where": ["Wall"], "value": 1e11,
                 "note": "about 1e14 n/cm2/s"},
                # The same slip, but the quote is invented, so it stands.
                {"load": "dose_rate", "where": ["Narnia"], "value": 10.0,
                 "note": "a gamma field of 4000 Gy/s"},
                # A number nothing in the request states, quoting words that
                # contain no number at all.
                {"load": "applied_stress", "where": ["Wall"], "value": 1.0e8,
                 "note": "does it embrittle past its transition temperature"},
                {"load": "vibes", "where": [], "value": 3},
                {"load": "heat_load", "where": [], "value": "quite a lot"},
            ],
            "t_end_seconds": "40 years",
            "t_end_note": "Forty years",
        }

    def _pass_3(self):
        """One invented choice, then a legal one for every other question."""
        answers = [{"question": 0, "choice": "not/a/real/option"}]
        current = None
        for line in self.last_prompt.splitlines():
            if line.startswith("QUESTION "):
                current = int(line.split()[1].rstrip(":"))
            elif current not in (None, 0) and 'choice "' in line \
                    and 'choice "none"' not in line:
                # Quoted: a "nothing" with no quote is not taken (track L,
                # N1), and these answers are here to be counted against the
                # questions really raised, not to test that rule.
                answers.append({"question": current, "choice": "none",
                                "evidence": "Forty years of fast flux",
                                "why": "the request does not say"})
                current = None
        answers.append({"question": 99, "choice": "none"})
        return {"answers": answers}


REQUEST = ("Forty years of fast flux on this vessel wall, about 1e14 n/cm2/s, "
           "sitting at 155 bar and 290 C. Does it embrittle past its "
           "transition temperature limit? A safety case - somebody audits it.")

config, spec = user_model()
before = copy.deepcopy(spec.to_dict())
study = g4study.Study()
model = ScriptedModel()
draft = g4autofill.Planner(model, spec).run(REQUEST)
repairs = " | ".join(draft.repairs)


# -- what it must not do ----------------------------------------------------
check("the geometry is untouched", spec.to_dict() == before,
      "the model changed under it")
check("the bodies are still only the ones the user built",
      [v["name"] for v in config["volumes"]] == ["Coolant", "Wall"],
      [v["name"] for v in config["volumes"]])
check("no molecule was added to the library", spec.molecules == {},
      list(spec.molecules))
check("what fills each body is unchanged",
      spec.regions["Wall"].mixture.describe()
      == g4molecule.Mixture([("Iron", 0.70), ("Chromium", 0.18),
                             ("Nickel", 0.12)], basis="mass").describe())
check("a Draft cannot carry a body at all",
      not hasattr(draft, "bodies") and not hasattr(draft, "new_molecules"))
check("the model is shown the bodies it may name",
      "Coolant" in model.prompts[0] and "Wall" in model.prompts[0])


# -- what it kept -----------------------------------------------------------
check("the title comes through", draft.title == "Vessel wall embrittlement",
      draft.title)
check("the study type is carried through", draft.study_type == "lifetime",
      draft.study_type)
check("the rigor is carried through", draft.rigor == "safety", draft.rigor)
check("a goal pointing at a real body survives whole",
      any(g.quantity == "dbtt_shift" and g.where == ["Wall"]
          and g.against == "dbtt_limit" for g in draft.goals),
      [(g.quantity, g.where, g.against) for g in draft.goals])
check("a load pointing at a real body survives whole",
      any(a.load == "neutron_flux" and a.where == ["Wall"]
          for a in draft.loads),
      [a.describe() for a in draft.loads])


# -- a number checked against the words it was read out of -------------------
#
# The exponent slip is the mistake that looks completely plausible on the
# review page: a legal load, a sane-looking number, and the right quote beside
# it. The quote is the evidence, and where it is really in the request and
# really carries the load's own unit, it settles the matter.
flux = [a for a in draft.loads if a.load == "neutron_flux"][0]
check("a number contradicted by its own quote is corrected to the quote",
      flux.amount() == 1e14, flux.amount())
check("the correction is reported, not made quietly",
      "1e+11" in repairs and "1e+14" in repairs, repairs)

pressure = [a for a in draft.loads if a.load == "ambient_pressure"][0]
check("a genuine unit conversion is left alone",
      pressure.amount() == 1.55e7, pressure.amount())
check("a quote that is not in the request settles nothing",
      all(a.load != "dose_rate" for a in draft.loads),
      [a.describe() for a in draft.loads])

pressure_spec = g4catalog.load("ambient_pressure")
flux_spec = g4catalog.load("neutron_flux")
check("the check fires only on the load's own unit",
      g4autofill.stated_in_request(flux_spec, "about 1e14 n/cm2/s", REQUEST)
      == 1e14
      and g4autofill.stated_in_request(pressure_spec, "at 155 bar", REQUEST)
      is None)
check("the check needs a real quote, not a paraphrase",
      g4autofill.stated_in_request(flux_spec, "a flux of 1e14 n/cm2/s",
                                   REQUEST) is None)
check("the check does nothing without a note",
      g4autofill.stated_in_request(flux_spec, "", REQUEST) is None)
check("common engineering units are converted from a real quote",
      g4autofill.stated_load_value(
          "ambient_pressure", "sitting at 155 bar", REQUEST) == 1.55e7
      and g4autofill.stated_load_value(
          "heat_load", "decay heat is 18 MW", "decay heat is 18 MW") == 18e6)
# -- the evidence check must be harder to fool than the model ---------------
#
# From the LLM integration review: the two defects below both let a *wrong*
# number through the check whose entire job is to catch wrong numbers, and a
# safeguard that installs a wrong value is worse than no safeguard.
check("SI prefixes are read by case, not folded together",
      g4autofill.stated_load_value("heat_load", "5 mW", "5 mW") == 0.005
      and g4autofill.stated_load_value("heat_load", "5 MW", "5 MW") == 5e6
      and g4autofill.stated_load_value("current", "5 mA", "5 mA") == 0.005
      and g4autofill.stated_load_value("current", "5 MA", "5 MA") == 5e6,
      [g4autofill.stated_load_value("heat_load", "5 mW", "5 mW"),
       g4autofill.stated_load_value("heat_load", "5 MW", "5 MW")])
check("a spelling that folds onto two prefixes is refused, not guessed",
      g4autofill.stated_load_value("heat_load", "5 mw", "5 mw") is None,
      g4autofill.stated_load_value("heat_load", "5 mw", "5 mw"))
check("a case-blind spelling with only one meaning is still read",
      g4autofill.stated_load_value(
          "ambient_pressure", "155 BAR", "held at 155 BAR") == 1.55e7)
check("a quote may not lose the decimal point on its way to the source",
      g4autofill.stated_load_value(
          "ambient_pressure", "15 bar", "1.5 bar") is None,
      g4autofill.stated_load_value("ambient_pressure", "15 bar", "1.5 bar"))
check("nor the minus sign",
      g4autofill.stated_load_value(
          "ambient_pressure", "5 bar", "-5 bar") is None)
check("while a quote that is genuinely there still counts",
      g4autofill.stated_load_value(
          "ambient_pressure", "1.5 bar", "held at 1.5 bar, hot") == 1.5e5
      and g4autofill.quoted_in("about 1e14 n/cm2/s",
                               "flux, about 1e14 n/cm2/s."))
check("a number too large to be one is not a number",
      g4autofill._number("1e999") is None
      and g4autofill._number("-3.5e2") == -350.0,
      g4autofill._number("1e999"))

check("a number with an unrelated unit is not load evidence",
      g4autofill.stated_load_value(
          "neutron_flux", "over 40 years", "over 40 years") is None)

# A unit alias containing a caret is the ordinary way to write a flux, and a
# caret is a regex anchor: escaped wrongly, `n/cm^2/s` becomes a pattern that
# can never match anything, and the evidence check then silently accepts every
# value the model invents. It failed open, which is why it is pinned here.
CARET = "the wall sees 1e14 n/cm^2/s, pulled at 0.001 s^-1"
check("a flux written with a caret is recognised",
      g4autofill.stated_load_value("neutron_flux", "1e14 n/cm^2/s", CARET)
      == 1e14)
check("and written without one it is still recognised",
      g4autofill.stated_load_value(
          "neutron_flux", "1e14 n/cm2/s", "the wall sees 1e14 n/cm2/s")
      == 1e14)
check("a strain rate written as s^-1 is recognised",
      g4autofill.stated_load_value("strain_rate", "0.001 s^-1", CARET)
      == 0.001)
check("every unit alias in the table can match its own spelling",
      all(g4autofill.stated_load_value(load_id, phrase, phrase) is not None
          for load_id, aliases in g4autofill.LOAD_UNITS.items()
          for unit, _factor in aliases
          for phrase in ["a value of 2 " + unit]),
      [(load_id, unit) for load_id, aliases in g4autofill.LOAD_UNITS.items()
       for unit, _f in aliases
       if g4autofill.stated_load_value(
           load_id, "a value of 2 " + unit, "a value of 2 " + unit) is None])
check("written-out durations are checked against their quote",
      g4autofill.duration_in_request("Forty years", REQUEST)
      == 40 * 31557600.0)
check("explicit licensing language controls the rigor",
      g4autofill.inferred_rigor("This is a licensing analysis") == "safety")
check("explicit peak pressure cannot become peak temperature",
      g4autofill.stated_goal_quantity("peak RPV pressure") == "pressure"
      and g4autofill.stated_goal_quantity(
          "peak reactor pressure vessel temperature") == "temperature_max")
check("reactor power cannot become wind-turbine power output",
      g4autofill.stated_goal_quantity("show neutron power")
      == "neutron_power")
# This override replaces the model's own choice, so a rule that fires too
# eagerly is worse than one that never fires: "transition temperature shift"
# contains the word temperature and *is* embrittlement, and a bare temperature
# rule reaching it first turns a correct dbtt_shift into temperature and
# reports the damage as a correction.
EMBRITTLEMENT_WORDINGS = [
    "transition-temperature shift",
    "RPV embrittlement and transition-temperature shift",
    "Does it embrittle past its transition-temperature limit?",
    "does it embrittle",
    "the wall embrittled badly",
    "transition-temperature limit",
    "the dbtt shift",
]
check("every way of asking about embrittlement keeps its own meaning",
      all(g4autofill.stated_goal_quantity(text) == "dbtt_shift"
          for text in EMBRITTLEMENT_WORDINGS),
      [(t, g4autofill.stated_goal_quantity(t))
       for t in EMBRITTLEMENT_WORDINGS
       if g4autofill.stated_goal_quantity(t) != "dbtt_shift"])
check("a plain temperature still beats a component name",
      g4autofill.stated_goal_quantity("reactor pressure vessel temperature")
      == "temperature")
check("a phase transition temperature is not embrittlement",
      g4autofill.stated_goal_quantity(
          "the phase transition temperature of the alloy") == "temperature")
check("a small-model lead verb is removed without inventing evidence",
      g4autofill.recover_goal_evidence(
          "find steam void fraction", "find steam void fraction",
          "Find pressure, steam void fraction, and temperature")
      == "steam void fraction")
solid_pressure = g4autofill.Draft()
g4autofill.Planner(ScriptedModel(), spec)._read_goals(
    [{"ask": "peak Wall pressure", "evidence": "peak Wall pressure",
      "quantity": "temperature_max", "where": ["Wall"]}],
    solid_pressure, ["Coolant", "Wall"], "find peak Wall pressure")
check("vessel pressure cannot silently become fission-gas pressure in a wall",
      not solid_pressure.goals
      and "coolant control volume" in " | ".join(solid_pressure.warnings))

# A quote with no number in it did not supply the number beside it.
check("a value with no evidence is identified as a model guess",
      "Applied stress" in repairs and "not stated" in repairs, repairs)
check("an unsupported guessed load is dropped",
      all(a.load != "applied_stress" for a in draft.loads))
check("a value really quoted from the request survives",
      any(a.load == "neutron_flux" for a in draft.loads))


# -- the clock against what the model actually contains ----------------------
#
# The macro step was chosen from how many points make a readable plot, and that
# rule has no scale in it: a two hundredth of twenty seconds resolves a
# reactor, a two hundredth of forty years is seventy-three days and resolves
# nothing. Measured on the excursion case, a macro step past the precursor
# timescale reports peak power as exactly rated - the transient is not wrong,
# it is absent - so this has to be said out loud.
class _Scratch:
    def __init__(self, caps):
        self.domains = [g4study.Domain(capability=c, method="m") for c in caps]


def _clock_notes(caps, t_end, dt):
    d = g4autofill.Draft()
    d.clock = {"t_end": t_end, "dt": dt}
    g4autofill.Planner.__new__(g4autofill.Planner)._check_clock(d, _Scratch(caps))
    return d.warnings


check("a reactor on a forty-year clock is objected to",
      any("clock and the model disagree" in n for n in
          _clock_notes(["neutronics", "heat"], 1262304000.0, 6311520.0)))
check("and it says shortening the step is not the way out",
      any("not the way out" in n for n in
          _clock_notes(["neutronics", "heat"], 1262304000.0, 6311520.0)))
check("the same reactor over twenty seconds is not objected to",
      not _clock_notes(["neutronics", "heat"], 20.0, 0.1))
check("a genuinely slow model on a forty-year clock is not objected to",
      not _clock_notes(["creep", "corrosion"], 1262304000.0, 6311520.0))
check("a capability with no declared timescale never raises it",
      not _clock_notes(["heat"], 1262304000.0, 6311520.0))
check("the catalog is where the timescales live",
      g4catalog.timescale("neutronics") == 0.1
      and g4catalog.timescale("creep") is None)
method_hole = g4study.Open(quantity="heat_source", where="Suppression_Pool")
check("method evidence must name the body receiving that physics",
      not g4autofill.Planner._method_evidence(
          "decay_heat/from_inventory", "decay heat is 18 MW", method_hole)
      and g4autofill.Planner._method_evidence(
          "decay_heat/from_inventory",
          "decay heat enters Suppression Pool", method_hole))
param_draft = g4autofill.Draft()
param_entry = {
    # Deliberately reproduce common small-model exponent mistakes. The source
    # quote, not the generated arithmetic, must settle these values.
    "params": {"rated_power": 250e9, "generation_time": 0.4,
               "invented_knob": 7},
    "param_evidence": {
        "rated_power": "rated power is 250 MW",
        "generation_time": "generation time is 0.4 ms",
        "invented_knob": "invented knob is 7",
    },
}
param_text = ("The rated power is 250 MW and the generation time is 0.4 ms; "
              "the invented knob is 7.")
criterion_planner = g4autofill.Planner(ScriptedModel(), spec)
criterion_planner._read_method_params(
    param_entry, "neutronics/point_kinetics", param_text, param_draft)
check("explicit method constants survive with their source quotes",
      param_draft.method_params["neutronics/point_kinetics"]
      == {"rated_power": 250e6, "generation_time": 0.0004})
check("method setting unit mistakes are visibly corrected",
      sum("model wrote" in item for item in param_draft.repairs) >= 2,
      param_draft.repairs)
check("an invented method setting is rejected",
      "invented_knob" in " | ".join(param_draft.repairs))
trip_param_draft = g4autofill.Draft()
criterion_planner._read_method_params(
    {"params": {"limit": 1.2},
     "param_evidence": {"limit": "1.2 seconds"}},
    "trips/threshold", "scram at 1.2 seconds", trip_param_draft)
check("an event time cannot become a trip threshold",
      not trip_param_draft.method_params
      and "does not identify that setting" in " | ".join(trip_param_draft.repairs))

reactor_config = g4gen.default_config()
reactor_spec = g4regions.SystemSpec.from_config(reactor_config)
reactor_spec.regions["Target"].mixture = g4molecule.Mixture(
    [("Uranium dioxide (4.95% enriched)", 1.0)])
landing_draft = g4autofill.Draft()
landing_draft.study_type = "transient"
landing_draft.rigor = "sizing"
landing_draft.goals = [g4study.Goal(
    id="g1", ask="power", quantity="neutron_power", where=["Target"])]
landing_draft.method_params = {
    "neutronics/point_kinetics": {"rated_power": 250e6}}
landing_study = g4study.Study()
g4autofill.apply(landing_draft, landing_study, spec=reactor_spec)
check("stated settings land on automatically selected methods",
      landing_study.domain("neutronics").params["rated_power"] == 250e6)
landing_study.resolve(g4catalog.SystemView(reactor_spec))
check("stated settings survive the interview's next resolution",
      landing_study.domain("neutronics").params["rated_power"] == 250e6
      and landing_study.domain("neutronics").pinned)

ambiguous_study = g4study.Study()
ambiguous_study.rigor = "safety"
ambiguous_study.goals = [g4study.Goal(
    id="g1", ask="wall thinning", quantity="wall_loss", where=["Wall"])]
ambiguous_study.resolve(g4catalog.SystemView(spec))
wall_choices = [hole for hole in ambiguous_study.open
                if hole.quantity == "wall_loss" and hole.where == "Wall"]
check("different phenomena producing one quantity require a visible choice",
      len(wall_choices) == 1
      and {cap for cap, _method, _label in wall_choices[0].options}
      == {"corrosion", "ablation"}
      and ambiguous_study.domain("corrosion") is None
      and ambiguous_study.domain("ablation") is None)
choice = g4autofill.Planner._goal_provider_choice(
    wall_choices[0], type("D", (), {
        "goals": ambiguous_study.goals,
        "goal_notes": {"g1": "wall thinning"}})())
check("explicit wall thinning selects corrosion rather than ablation",
      choice and choice[0] == "corrosion", choice)


# -- what it refused --------------------------------------------------------
check("a misspelled quantity is snapped onto the real one",
      any(g.quantity == "temperature" for g in draft.goals)
      and "temprature" in repairs)
check("a body name quoted back with its gloss still finds the body",
      any(g.quantity == "temperature" and g.where == ["Coolant"]
          for g in draft.goals),
      [(g.quantity, g.where) for g in draft.goals])
check("stripping a gloss does not rescue a name that is really wrong",
      g4autofill._snap("Atlantis (tube)", ["Coolant", "Wall"]) == ""
      and g4autofill._snap("Wall (tube)", ["Coolant", "Wall"]) == "Wall")


# -- a quantity nothing in *this* model can produce --------------------------
#
# Applicability is per method, not per capability. `temperature_max` comes only
# from the layered stack, which needs a body with a profile to resolve; the
# capability it belongs to applies to everything. Checked loosely, "how hot
# does the wall get at its hottest" resolves to no domains and one blocking
# question - a study that cannot run, from an entirely ordinary question.
check("a quantity an applicable method produces is available",
      g4autofill.applicable_bodies("temperature", spec) == {"Coolant", "Wall"},
      g4autofill.applicable_bodies("temperature", spec))

# The restriction is imposed here rather than read off the catalog. Which
# methods are fenced by an `applies_when` is a physics decision that moves -
# `heat/stack_1d` was fenced when this was written and is not any more - and a
# test that asserts today's fencing tests the catalog, not this code.
_STACK = g4catalog.capability("heat").method("stack_1d")
_WAS = _STACK.applies_when
try:
    _STACK.applies_when = "is_mesh"          # nothing here is a mesh
    check("a quantity only a non-applicable method produces is unavailable",
          g4autofill.applicable_bodies("temperature_max", spec) == set(),
          g4autofill.applicable_bodies("temperature_max", spec))
    check("the substitute comes from the same capability and is unambiguous",
          g4autofill.obtainable_instead("temperature_max", ["Wall"], spec)
          == "temperature",
          g4autofill.obtainable_instead("temperature_max", ["Wall"], spec))
    check("a still-reachable quantity is not substituted away",
          g4autofill.applicable_bodies("temperature", spec) == {"Coolant", "Wall"})
finally:
    _STACK.applies_when = _WAS

check("a quantity nothing provides at all offers no substitute",
      g4autofill.applicable_bodies("gobbledegook", spec) is None
      and g4autofill.obtainable_instead("gobbledegook", [], spec) == "")

# Provenance is read through providers_of, which forces backend registration.
# Read off `Capability.provides` directly it is half-assembled: temperature_max
# and face_power looked ownerless and heat_flux named only the radiative model.
QUANTITY_LINES = g4autofill.quantity_list().splitlines()
check("every quantity a backend produces names its owner",
      all(any(line.strip().startswith(name + " ")
              or line.strip().startswith(name + " [")
              for line in QUANTITY_LINES if "computed by" in line)
          for name in ("temperature_max", "temperature_back", "face_power",
                       "heat_flux")),
      [n for n in ("temperature_max", "temperature_back", "face_power",
                   "heat_flux")
       if not any(l.strip().startswith(n + " ") and "computed by" in l
                  for l in QUANTITY_LINES)])
check("and the owner named is the one that really produces it",
      any("heat_flux" in line and "Temperature" in line
          for line in QUANTITY_LINES),
      [l for l in QUANTITY_LINES if "heat_flux" in l])
check("a limit belonging to another quantity is dropped, and the goal kept",
      all(g.against != "yield_ss316" for g in draft.goals)
      and "yield_ss316" in repairs)
check("a quantity that does not exist at all takes its goal with it",
      "gobbledegook" in repairs
      and all(g.quantity != "gobbledegook" for g in draft.goals))
# Track L, F6 (Gate, 3 October 2026): this check used to read "a body name
# nothing is called becomes 'anywhere', and the goal lives" - it pinned the
# widening F6 removes. The goal still lives, held unplaced and named; it is
# never put on everywhere in place of the body asked for.
check("a body name nothing is called is held unplaced and named, never "
      "widened to anywhere",
      "Atlantis" in " | ".join(draft.warnings)
      and not any(g.ask == "how hot somewhere else" for g in draft.goals)
      and any(u["ask"] == "how hot somewhere else"
              for u in draft.unplaced_goals),
      ([(g.ask, g.where) for g in draft.goals], draft.unplaced_goals))
check("a load pointed at a nonexistent body is not allowed through",
      "Narnia" in repairs and all(a.load != "dose_rate" for a in draft.loads))
check("an invented external condition is dropped",
      "vibes" in repairs and all(a.load != "vibes" for a in draft.loads))
check("a load whose value is not a number is dropped",
      all(a.load != "heat_load" for a in draft.loads)
      and "heat_load" in repairs)
check("every repair is reported rather than done quietly",
      len(draft.repairs) >= 6, len(draft.repairs))

criterion_draft = g4autofill.Draft()
criterion_planner = g4autofill.Planner(ScriptedModel(), spec)
criterion_planner._read_goals([
    {"ask": "wall thinning", "quantity": "remaining_thickness",
     "where": ["Wall"], "against": "wall_thinned"},
    {"ask": "fatigue spent", "quantity": "cycles_to_failure",
     "where": ["Wall"], "against": "fatigue_spent"},
], criterion_draft, ["Coolant", "Wall"])
check("a related lifetime quantity is corrected onto its limit quantity",
      [(g.quantity, g.against) for g in criterion_draft.goals]
      == [("wall_loss", "wall_thinned"),
          ("fatigue_usage", "fatigue_spent")],
      [(g.quantity, g.against) for g in criterion_draft.goals])

# Role notes disambiguate similarly constituted reactor regions.
spec.regions["Coolant"].notes = "suppression pool"
spec.regions["Wall"].notes = "steam dome and separator"
role_draft = g4autofill.Draft()
criterion_planner._read_goals([
    {"ask": "steam temperature", "evidence": "steam temperature",
     "quantity": "temperature", "where": ["Coolant"]},
], role_draft, ["Coolant", "Wall"], "show steam temperature")
check("goal evidence repairs a clear many-body role mismatch",
      role_draft.goals[0].where == ["Wall"], role_draft.goals[0].where)
spec.regions["Coolant"].notes = ""
spec.regions["Wall"].notes = ""


# -- what it worked out -----------------------------------------------------
check("'40 years' is read as seconds",
      abs(draft.clock["t_end"] - 40 * 31557600.0) < 1.0, draft.clock["t_end"])
check("the step resolves the reporting interval",
      draft.clock["dt"] <= draft.clock["output_every"], draft.clock)
# Reporting cadence is deterministic; the model is not asked to divide.
points = draft.clock["t_end"] / draft.clock["output_every"]
check("the reporting interval gives a useful number of points",
      50 <= points <= 500, "%.0f points" % points)
check("the model's own questions were reached and answered",
      len(draft.answers) >= 1, len(draft.answers))
check("an answer that was not one of the options is refused",
      "not/a/real/option" in repairs)
# The scripted model answers a question 99 that was never asked. The resolver
# is run again here, the same way the planner ran it, so the answers can be
# counted against the questions that actually existed.
probe = g4study.Study()
g4autofill.apply(draft, probe, with_answers=False)
probe.resolve(g4catalog.SystemView(spec))
asked = [h for h in probe.open if not h.answered()]
check("an answer to a question that does not exist is ignored",
      0 < len(draft.answers) <= len(asked),
      "%d answers for %d questions" % (len(draft.answers), len(asked)))
check("every answer belongs to a question that was really raised",
      all((hole.quantity, hole.where) in
          {(h.quantity, h.where) for h in asked}
          for hole, _a, _w in draft.answers))


# -- and it makes a study that works ----------------------------------------
done = g4autofill.apply(draft, study, spec=spec)
check("applying it says what it did", len(done) >= 4, done)
check("the geometry is still untouched after applying",
      spec.to_dict() == before)
check("the study carries the title, type and rigor",
      study.title == "Vessel wall embrittlement"
      and study.study_type == "lifetime" and study.rigor == "safety")
check("the goals landed with ids",
      [g.id for g in study.goals]
      == ["g%d" % (i + 1) for i in range(len(study.goals))],
      [g.id for g in study.goals])
check("the loads landed", len(study.loads) == len(draft.loads))

study.resolve(g4catalog.SystemView(spec))
check("the study resolves", bool(study.domains), len(study.domains))

# Shortened: what matters is that it is runnable, not the physics.
study.schedule["t_end"] = 20.0 * float(study.schedule["dt"])
try:
    plan = g4compile.compile_study(study, spec)
    compiled, why = plan.ready(), "; ".join(plan.problems[:2])
except Exception as problem:
    compiled, why = False, "%s: %s" % (type(problem).__name__, problem)
check("what it filled in compiles", compiled, why)

reloaded = g4study.Study.from_dict(json.loads(json.dumps(study.to_dict())))
check("it survives being written and read back",
      len(reloaded.goals) == len(study.goals)
      and len(reloaded.loads) == len(study.loads)
      and reloaded.study_type == study.study_type)


# -- with no bodies at all, it says so rather than inventing one -------------
empty_config = g4gen.default_config()
empty_config["volumes"] = []
empty_spec = g4regions.SystemSpec.from_config(empty_config)
bare = g4autofill.Planner(ScriptedModel(), empty_spec).run("same again")
check("with no bodies it says so instead of making some",
      any("no bodies" in note for note in bare.notes)
      and empty_config["volumes"] == [], bare.notes)
# Track L, F6 (and Gate's reading of f92f67f): with no bodies, each goal the
# scripted model put on a body is held unplaced, naming that body, and none is
# put on everywhere - so these two checks say exactly what the draft holds.
# They read "with no bodies every goal is about 'anywhere'" - all() over the
# goals, which after F6 is an empty list and passed on nothing - and
# `bool(bare.goals)`, which only widening could satisfy.
check("with no bodies no goal is placed: each that named a body is held "
      "unplaced, naming it",
      bare.goals == []
      and [(u["quantity"], u["names"][0].split(" ")[0].strip('"'))
           for u in bare.unplaced_goals]
      == [("dbtt_shift", "Wall"), ("temperature", "Coolant"),
          ("temperature", "Atlantis")],
      ([(g.quantity, g.where) for g in bare.goals],
       [(u["quantity"], u["names"]) for u in bare.unplaced_goals]))
check("with no bodies the question is still answered - three goals carried, "
      "each named as not placed",
      bare.study_type == "lifetime" and len(bare.unplaced_goals) == 3
      and sum("Not placed" in w for w in bare.warnings) == 3,
      (bare.study_type, len(bare.unplaced_goals),
       sum("Not placed" in w for w in bare.warnings)))


# ===========================================================================
# The wire, against the awkward half of the ecosystem
# ===========================================================================

ATTEMPTS = []


class Awkward(BaseHTTPRequestHandler):
    """Refuses a JSON schema, and answers with prose the first time."""

    def log_message(self, *args):
        pass

    def _send(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/api/tags":
            self._send({"models": [{"name": "nomic-embed-text"},
                                   {"name": "qwen2.5:7b-instruct"}]})
        else:
            self._send({"error": "no such route"}, 404)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        payload = json.loads(self.rfile.read(length) or b"{}")
        wanted = payload.get("format")
        ATTEMPTS.append(wanted if isinstance(wanted, str) else "schema")
        if not isinstance(wanted, str):
            self._send({"error": "format: unsupported value"}, 400)
            return
        prose = "Sure - I'd say roughly forty two, give or take."
        fenced = 'Here you go:\n```json\n{"ok": true, "n": 1,}\n```\nHope that helps!'
        real = [a for a in ATTEMPTS if a != "schema"]
        self._send({"message": {"content": prose if len(real) == 1 else fenced}})


server = HTTPServer(("127.0.0.1", 0), Awkward)
threading.Thread(target=server.serve_forever, daemon=True).start()
base = "http://127.0.0.1:%d" % server.server_address[1]
client = g4llm.Client(g4llm.Settings(provider="ollama", base_url=base,
                                     model="qwen2.5:7b-instruct", timeout=15))

ok, message = client.check()
check("a server that is up is recognised", ok, message)
answer = client.chat_json([{"role": "user", "content": "hi"}],
                          schema={"type": "object"})
check("a refused schema steps down to plain JSON rather than failing",
      answer == {"ok": True, "n": 1}, answer)
check("prose with no JSON in it is retried, not returned",
      ATTEMPTS.count("json") == 2, ATTEMPTS)
mark = len(ATTEMPTS)
client.chat_json([{"role": "user", "content": "again"}],
                 schema={"type": "object"})
check("the refusal is remembered, so the schema is not offered again",
      "schema" not in ATTEMPTS[mark:], ATTEMPTS[mark:])

dead = g4llm.Client(g4llm.Settings(provider="ollama",
                                   base_url="http://127.0.0.1:1", timeout=2))
alive, why = dead.check()
check("a server that is not there says so plainly",
      not alive and "could not reach" in why, why)
server.shutdown()

check("a fence, a trailing comma and a reasoning block are all survivable",
      g4llm.extract_json('<think>hmm</think>```json\n{"a": [1,2,],}\n```')
      == {"a": [1, 2]})
check("a brace inside a string does not end the object",
      g4llm.extract_json('text {"a": "}"} more') == {"a": "}"})


print("what a model says, and what the app believes of it")
print()
bad = 0
for claim, ok, detail in CHECKS:
    if not ok:
        bad += 1
        print("   BAD  %-64s %s" % (claim, detail))
print("   %d checks, %d goals kept, %d repairs reported, geometry untouched"
      % (len(CHECKS), len(draft.goals), len(draft.repairs)))
print()
print("NOTHING INVENTED SURVIVES" if not bad else "%d did not" % bad)
raise SystemExit(1 if bad else 0)
