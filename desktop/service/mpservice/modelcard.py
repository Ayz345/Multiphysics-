"""
Card 4, "This is how it will be computed":

  - one list of solver rows: each built-in phenomenon and each engine use,
    the same kind of row (plain words, real name, parts, cadence, cost, runs
    here or why not, a stand-in said as one);
  - a chain for two or more solvers: the rows in the order what passes
    between them runs, and the edges (quantity, direction, cadence, proven);
  - a "what passes between them" row: the links, and the loop where solvers
    feed each other, with the schedule's coupling settings;
  - the levels of a phenomenon (built-in methods and engine levels in one
    list), its parts and its lead inputs;
  - the verdict: can it run here; if not, which solver and why, and the
    switch where the app's own safety setting is the only obstacle.

Every number in a line is raw with its unit beside it, every word the app
can name carries its key or id (words.py).
"""

from . import catalog_api, core, effects as fx, geometry, model
from .texts import TEXTS, app
from .texts import core as ctext
from .words import Num, Word, say, word

ASKED = "you asked for it"
WHY_STANDIN = "you stated it in place of a solver"
PLAIN_ENGINE = ("openmc", "meshfem", "fem", "cfd", "geant4", "cantera", "thermo")
WSL_ENGINES = ("openmc", "cfd")          # no Windows build; run in WSL, never started here
CASE_ENGINES = {"fem": "case", "cfd": "case", "thermo": "database", "cantera": "mechanism"}

# The table of real solver chains, with what exercises each: kinds are a
# built-in capability, an engine id, "table:<engine>" or "formula".
PROVEN = {
    ("formula", "formula", None): "examples/engines/coupled_study.json",
    ("openmc", "meshfem", "precompute"): "studies/28_coupled_pin.json",
    ("meshfem", "openmc", "precompute"): "studies/28_coupled_pin.json",
    ("openmc", "meshfem", "per_step"): "tests/check_openmc_live_cut_fuel.py",
    ("meshfem", "openmc", "per_step"): "tests/check_openmc_live_cut_fuel.py",
    ("neutronics", "meshfem", None): "examples/engines/krusty_free_run_study.json",
    ("meshfem", "neutronics", None): "examples/engines/krusty_free_run_study.json",
    ("table:openmc", "neutronics", None): "examples/engines/krusty_free_run_study.json",
    ("table:openmc", "meshfem", None): "examples/engines/krusty_free_run_study.json",
    ("fem", "openmc", None): "tests/check_openmc_fields.py",
    ("cfd", "formula", None): "tests/check_coupled_openfoam.py",
    ("formula", "cfd", None): "tests/check_coupled_openfoam.py",
    ("heat_load", "meshfem", None): "examples/engines/slab_too_hot_study.json",
}

# The 2-4 inputs that decide each method's answer: real
# parameter names (METHOD_PARAMS) or a part's material property.
LEAD = {
    "heat.lumped": ["material:specific_heat", "material:density"],
    "heat.stack_1d": ["nodes", "material:conductivity", "material:specific_heat", "gap_conductance"],
    "combustion.global_rate": ["Ea", "heat_of_reaction", "A", "fuel"],
    "creep.norton": ["A", "n", "Q"],
    "creep.larson_miller": ["lmp_a", "lmp_b", "C"],
    "fatigue.miner": ["stress_amplitude", "cycles_per_second", "sigma_f", "b"],
    "crack_growth.paris": ["a0", "C", "m", "Y"],
    "corrosion.parabolic": ["kp0", "Q", "k_linear"],
    "corrosion.electrochemical": ["i0", "overpotential", "Q", "oxidant_concentration"],
    "phase_change.enthalpy": ["melting_point", "latent_heat"],
    "phase_transformation.jmak": ["k0", "Q", "n"],
    "grain_growth.power_law": ["d0", "k0", "Q", "n"],
    "gas_release.booth": ["D0", "Q", "grain_radius", "production_rate"],
    "thermal_stress.gradient_1d": ["stress_free_temperature", "material:expansion", "material:youngs_modulus"],
    "thermal_stress.constrained_1d": ["constraint", "stress_free_temperature", "biaxial"],
    "neutronics.point_kinetics": ["generation_time", "alpha_fuel", "reactivity_external"],
    "lattice_damage.niel_dpa": ["displacement_energy", "initial_dpa"],
    "joule_heating.resistive": ["resistivity", "alpha_resistivity", "length", "section_area"],
    "battery_ageing.empirical_fade": ["capacity_Ah", "calendar_B0", "Ea", "cycle_fade_per_cycle"],
    "biological_response.linear_quadratic": ["alpha", "beta", "repair_half_life"],
    "reliability.constant_rate": ["failure_rate", "activation_energy", "reference_temperature"],
}
DAMAGE_FLAGS = {"lattice_damage": ("damage",), "defect_kinetics": ("damage", "defect_kinetics")}
COUPLING_DEFAULTS = {"coupling": "explicit", "coupling_tol": 1e-4, "coupling_iters": 20, "coupling_relax": 1.0}


# an effect's own carrier, by the effect kind whose words name it
CARRIER_KIND = {"heat_load": "heating", "dose_schedule": "dose", "flux_schedule": "neutron_flux",
                "flow_schedule": "fluid_cooling", "electrical_load": "current"}


def cost_word(cost):
    """A cost class as a keyed word: {text, key, id}."""
    return {"text": app(f"model.cost.{cost}")["text"], "key": f"model.cost.{cost}", "id": cost}


def _key_or(key, fallback):
    return app(key) if key in TEXTS else fallback


def engine_name(engine_id):
    """A program's proper name, keyed (the same in every language)."""
    return _key_or(f"model.engine.{engine_id}", {"key": None, "text": str(engine_id), "source": "core",
                                                 "from": "g4catalog.Engine.id"})


def engine_word(engine_id):
    name = engine_name(engine_id)
    return Word(name["text"], key=name.get("key"), id=engine_id)


def short_name(capability, method=None):
    """The chain strip's two-or-three-word name of a built-in phenomenon."""
    if method and f"model.short.{capability}.{method}" in TEXTS:
        return app(f"model.short.{capability}.{method}")
    return _key_or(f"model.short.{capability}", _key_or(f"model.plain.{capability}", ctext(
        capability, "g4catalog.Capability.id")))


LIMIT_KEYS = {("heat", "lumped"): "model.limits.heat.lumped", ("heat", "stack_1d"): "model.limits.heat.stack_1d",
              ("heat", "fem"): "model.limits.heat.fem", ("heat", "meshfem"): "model.limits.heat.mesh",
              ("neutronics", "point_kinetics"): "model.limits.neutronics.point_kinetics",
              ("combustion", "global_rate"): "model.limits.combustion.global_rate",
              ("heat_load", "stated"): "model.limits.heat_load.stated",
              ("heat_load", "profile"): "model.limits.heat_load.profile",
              ("dose_schedule", "profile"): "model.limits.dose_schedule.profile",
              ("flux_schedule", "profile"): "model.limits.flux_schedule.profile",
              ("flow_schedule", "profile"): "model.limits.flow_schedule.profile",
              ("electrical_load", "profile"): "model.limits.electrical_load.profile",
              ("convection", "wall_film"): "model.limits.convection.wall_film",
              ("radiative_exchange", "gray_ambient"): "model.limits.radiative_exchange.gray_ambient"}


def limits_of(capability, method, core_text=None):
    """What a level does not show: the card's own sentence where it has one
    (heat's four levels, point kinetics, the global reaction rate), the
    catalogue's `limits` as a fallback otherwise."""
    key = LIMIT_KEYS.get((capability, method))
    if key:
        return app(key)
    return ctext(core_text, "g4catalog.Method.limits") if core_text else None


def lead_label(method_id, name, core_label):
    """A lead input's label, keyed (the catalogue's label only as fallback)."""
    if name.startswith("material:"):
        return _key_or(f"model.lead.material.{name.split(':', 1)[1]}", core_label)
    return _key_or(f"model.lead.{method_id}.{name}", core_label)


def _filled(session):
    return [r.name for r in session.view().filled()]


def _plumbing(domain):
    """A domain the resolver adopted only to feed an effect carrier that runs
    without it on purpose (a zero flow under a heat-loss carrier)."""
    if domain.capability == "flow_schedule" and str(domain.why or "").startswith("Convective cooling"):
        return True
    # the resolver's own source for an open source question, giving exactly
    # nothing: no row and no chain for an effect that is not there
    return (domain.capability in fx.PROFILE_CAPS and domain.method == "profile" and fx._resolver_made(domain)
            and model.profile_gives_nothing(domain.params))


def domain_row_id(session, index):
    """A built-in solver row's stable address: its capability, and
    its parts when the capability holds more than one row; never an index an
    edit can renumber."""
    d = session.study.domains[index]
    same = [dd for _i, dd in shown_domains(session) if dd.capability == d.capability]
    if len(same) <= 1:
        return f"solver:{d.capability}"
    where = "+".join(d.where) if d.where else "all"
    twins = [dd for dd in same if ("+".join(dd.where) if dd.where else "all") == where]
    return f"solver:{d.capability}@{where}" + (f":{d.method}" if len(twins) > 1 else "")


OLD_ROW = __import__("re").compile(r"^solver:(?P<cap>[^#@]+)#(?P<n>\d+)$")


def row_alias(session, row_id, rows):
    """An old `solver:<capability>#<index>` id (accepted for one version)
    as today's stable id, when a row of that capability holds that index."""
    m = OLD_ROW.match(str(row_id or ""))
    if not m:
        return row_id
    for r in rows:
        if r.get("source") == "domain" and r.get("domain") == int(m.group("n")) \
                and r.get("capability") == m.group("cap"):
            return r["id"]
    return row_id


def shown_domains(session):
    """(index, domain) of the domains that are solver rows: not an effect's
    carrier (those are the Effects card's), not the resolver's plumbing."""
    out = []
    for index, d in enumerate(session.study.domains):
        if (fx.owned(d) and d.why != fx.WHY_LEVEL) or _plumbing(d):
            continue
        out.append((index, d))
    return out


# ---------------------------------------------------------------------------
# solvers
# ---------------------------------------------------------------------------

def adapter_of(use):
    import g4engine
    kind = g4engine.adapter_class(use.engine, use.params)
    if kind is g4engine.TableAdapter:
        return "table"
    if kind is g4engine.AnalyticAdapter:
        return "formula"
    if kind is g4engine.CommandAdapter:
        return "command"
    return "native"


def _solver_kind(row):
    if row["source"] == "domain":
        return row["capability"]
    if row["adapter"] == "table":
        return f"table:{row['engine']}"
    if row["adapter"] == "formula":
        return "formula"
    return row["engine"]


def _engine_runs_here(session, use, blocked):
    """(runs_here, why Text or None, switch or None) for one engine use, under
    the app's safety setting - nothing is started to find out."""
    adapter = adapter_of(use)
    if adapter in ("table", "formula"):
        return True, None, None
    if use.engine in WSL_ENGINES:
        return False, say("model.verdict.wsl", solver=engine_word(use.engine)), None
    mine = [r for r in blocked if (r.get("args") or {}).get("use") == use.id]
    if not mine:
        return True, None, None
    runtime = (mine[0].get("args") or {}).get("runtime")
    switch = None
    if core.fence_enabled() and core.fence_mode() == "all" and runtime == "native":
        switch = {"method": "service.set_settings", "params": {"fence": "native"},
                  "label": app("model.switch.native"), "says": app("model.switch.native.says")}
    why = say("model.verdict.fenced", solver=engine_word(use.engine))
    why["core"] = mine[0]
    return False, why, switch


def _lead_inputs(session, domain, parts):
    method = domain.spec()
    names = LEAD.get(f"{domain.capability}.{domain.method}")
    if not names or method is None:
        return [], 0
    params = {p.name: p for p in method.params}
    method_id = f"{domain.capability}.{domain.method}"
    out = []
    for name in names:
        if name.startswith("material:"):
            prop = name.split(":", 1)[1]
            per_part = {}
            label = None
            for part in parts:
                if prop == "density":
                    body = next((b for b in geometry.scene(session)["bodies"] if b["name"] == part), None)
                    density = ((body or {}).get("matter") or {}).get("density_g_cm3")
                    per_part[part] = {"value": density, "unit": "g/cm3"}
                    label = ctext("Density", "g4molecule.Mixture")
                    continue
                for p in geometry.properties(session, part, [prop]):
                    if "refused" in p:
                        continue
                    per_part[part] = {"value": p["value"], "unit": p["unit"], "tier": p["tier"]}
                    label = ctext(p["label"], "g4props")
            out.append({"name": name, "label": lead_label(method_id, name, label or ctext(prop, "g4props")),
                        "from": "material",
                        "per_part": per_part, "assumed": False,
                        "line": app("model.lead.from_material")})
            continue
        p = params.get(name)
        if p is None:
            continue
        out.append(_setting(domain, method_id, p, lead=True))
    if method_id == "heat.lumped":
        contacts = contact_conductances(session, parts)
        if contacts:
            out.append(contacts)
    others = len([p for p in method.params if p.name not in names])
    return out, others


def contact_conductances(session, parts):
    """How heat passes between touching parts at one temperature each
   , read-only, with its source: the core's HeatLumped
    takes, per contact, G = A / (d/2 / k_a + d/2 / k_b) from the shared
    area A, the conduction length d (the mean of the two parts' volume over
    outer area, g4regions.interfaces l.402-422) and the parts' own
    conductivities (g4domain l.1028-1041; k at each part's start here, at
    its temperature in the run)."""
    k = {}
    for part in parts:
        for p in geometry.properties(session, part, ["conductivity"]):
            if "refused" not in p and p.get("value") is not None:
                k[part] = float(p["value"])
    per_contact = []
    for a, b, area, distance in fx._interfaces(session):
        if a not in parts or b not in parts or distance <= 0 or not k.get(a) or not k.get(b):
            continue
        g = area / (0.5 * distance / k[a] + 0.5 * distance / k[b])
        per_contact.append({"between": [a, b], "value": g, "unit": "W/K", "area_m2": area, "distance_m": distance,
                            "line": say("model.lead.contact.line", a=a, b=b, g=Num(g, "W/K"),
                                        area=Num(area * 1e4, "cm2"), d=Num(distance * 1000, "mm"))})
    if not per_contact:
        return None
    return {"name": "contact_conductance", "label": app("model.lead.heat.lumped.contacts"), "from": "computed",
            "per_contact": per_contact, "assumed": False, "editable": False,
            "line": app("model.lead.contacts.from"),
            "source": {"from": "g4domain.HeatLumped (l.1028-1041)", "formula": "A / (d/2 / k_a + d/2 / k_b)"}}


def _setting(domain, method_id, p, lead=False):
    """One parameter of a method as the card shows it: a keyed label (the
    catalogue's own label as fallback for a setting outside the lead table),
    its value with its unit, assumed or stated, and the catalogue's help
    under `core`."""
    value = domain.params.get(p.name, p.default)
    assumed = value == p.default
    numeric = isinstance(value, (int, float)) and not isinstance(value, bool)
    label = lead_label(method_id, p.name, ctext(p.label, "g4system.Param.label"))
    name = word(label) if label.get("key") else Word(label["text"], id=p.name)
    line = (say("model.lead.assumed" if assumed else "model.lead.stated", name=name, value=Num(value, p.unit or ""))
            if numeric else
            say("model.lead.missing" if value in ("", None) else
                ("model.lead.assumed.word" if assumed else "model.lead.stated.word"), name=name, value=str(value)))
    return {"name": p.name, "label": label, "value": value,
            "unit": p.unit or "", "kind": p.kind, "default": p.default, "assumed": assumed,
            "from": "catalogue" if assumed else "stated", "minimum": p.minimum, "maximum": p.maximum,
            "choices": list(p.choices), "required": lead and p.kind == "text" and p.name == "fuel",
            "help": None, "core": {"label": ctext(p.label, "g4system.Param.label"),
                                   "help": ctext(p.help, "g4system.Param.help") if p.help else None},
            "line": line}


def other_settings(session, domain):
    """A method's settings outside its lead inputs, for the `other` section."""
    method = domain.spec()
    if method is None:
        return []
    names = LEAD.get(f"{domain.capability}.{domain.method}") or []
    method_id = f"{domain.capability}.{domain.method}"
    return [_setting(domain, method_id, p) for p in method.params if p.name not in names]


def points_to(session, row_):
    """The level the one-solver line points to: the next one up that is
    offered here."""
    if row_["source"] != "domain":
        return None
    levels = heat_levels(session, row_) if row_["capability"] == "heat" else method_levels(session, row_)
    ids = [lv["id"] for lv in levels]
    here = next((i for i, lv in enumerate(levels) if lv.get("chosen")), None)
    if here is None:
        return None
    return next((ids[i] for i in range(here + 1, len(levels)) if levels[i].get("available")), None)


def solver_rows(session, blocked):
    from .thought import row, pill
    study = session.study
    filled = _filled(session)
    rows = []
    for index, d in shown_domains(session):
        cap, method = d.cap(), d.spec()
        parts = list(d.where) or filled
        kind = CARRIER_KIND.get(d.capability)
        name = _key_or(f"model.plain.{d.capability}", app(f"effect.kind.{kind}") if kind else ctext(
            cap.label if cap else d.capability, "g4catalog.Capability.label"))
        ready = bool(method and method.ready())
        level = _key_or(f"model.level.{d.capability}.{d.method}",
                        app(f"model.level.carrier.{d.method}") if kind and d.method in ("profile", "stated") else
                        ctext(method.label if method else d.method, "g4catalog.Method.label"))
        line = say("model.row.line", level=word(level) if level.get("key") else Word(level["text"], id=d.method),
                   method=Word(f"{d.capability}.{d.method}", id=f"{d.capability}.{d.method}"), parts=parts)
        cost = (method.cost if method else None) or "free"
        leads, others = _lead_inputs(session, d, parts)
        rows.append(row(domain_row_id(session, index), "solver", name, line,
                        [pill("cost", say("model.cost", cost=Word(app(f"model.cost.{cost}")["text"], key=f"model.cost.{cost}", id=cost)), None,
                              "muted")],
                        status="ok" if ready else "blocked", refusal=None if ready else app("model.not_built"),
                        parts=parts, can_remove=d.why == ASKED,
                        source="domain", domain=index, capability=d.capability, method=d.method,
                        short=short_name(d.capability, d.method), real=f"{d.capability}.{d.method}",
                        summary=_key_or(f"model.summary.{d.capability}", None),
                        core={"label": ctext(d.label(), "g4study.Domain.label"),
                              "why": ctext(d.why, "g4study.Domain.why") if d.why else None,
                              "limits": ctext(method.limits, "g4catalog.Method.limits")
                              if method and method.limits else None},
                        cadence=say("model.cadence", cadence=Word(app("model.cadence.substep")["text"],
                                                                  key="model.cadence.substep", id="substep")),
                        tier=method.tier if method else None, cost_id=cost, runs_here=True, runs_here_why=None,
                        switch=None, stand_in=None, lead_inputs=leads,
                        other_settings=say("model.other_settings", count=others),
                        limits=domain_limit(d)))
    bodies = session.body_names()
    for use in study.engine_uses:
        eng = use.spec()
        adapter = adapter_of(use)
        parts = use.regions(bodies)
        runs, why, switch = _engine_runs_here(session, use, blocked)
        name = _key_or(f"model.plain.engine.{use.engine}", ctext(eng.label if eng else use.engine,
                                                                  "g4catalog.Engine.label"))
        stand_in = None
        yours = ".yours" if use.why == WHY_STANDIN else ""
        if adapter == "table":
            stand_in = say(f"solver.stand_in.table{yours}", engine=engine_word(use.engine),
                           path=str(use.params.get("path")))
        elif adapter == "formula":
            formulas = use.params.get("formulas") or {}
            stand_in = say(f"solver.stand_in.formula{yours}", engine=engine_word(use.engine),
                           formulas=[f"{q} = {f}" for q, f in formulas.items()] or ["(shapes)"])
        line = say("model.row.engine", engine=engine_word(use.engine),
                   usage=Word(app(f"model.usage.{use.usage}")["text"], key=f"model.usage.{use.usage}", id=use.usage), parts=parts)
        cost = "minutes" if adapter == "native" else "free"
        rows.append(row(f"solver:{use.id}", "solver", name, line,
                        [pill("cost", say("model.cost", cost=Word(app(f"model.cost.{cost}")["text"], key=f"model.cost.{cost}", id=cost)), None,
                              "muted")] + ([pill("stand_in", app(f"solver.pill.{adapter}"), None, "plain")]
                                           if adapter in ("table", "formula") else []),
                        status="ok" if runs else "blocked", refusal=None if runs else why, parts=parts,
                        can_remove=use.why in (WHY_STANDIN, fx.WHY_MESH),
                        source="engine", engine_use=use.id, engine=use.engine, usage=use.usage, adapter=adapter,
                        short=engine_name(use.engine), real=engine_name(use.engine)["text"],
                        summary=_key_or(f"model.summary.engine.{use.engine}", None),
                        core={"label": ctext(use.label(), "g4study.EngineUse.label"),
                              "why": ctext(use.why, "g4study.EngineUse.why") if use.why else None},
                        limits=(limits_of("heat", "meshfem") if use.engine == "meshfem" and adapter == "native"
                                else None),
                        cadence=say("model.cadence", cadence=Word(app(f"model.usage.{use.usage}")["text"],
                                                                  key=f"model.usage.{use.usage}", id=use.usage)),
                        produces=list(use.produces), config=use.params.get("config"),
                        cost_id=cost, runs_here=runs, runs_here_why=why, switch=switch, stand_in=stand_in,
                        program_written=use.why in (WHY_STANDIN, fx.WHY_MESH), lead_inputs=[],
                        other_settings=say("model.other_settings", count=len(use.params))))
    for r in rows:
        r["parts"] = list(r["highlight"]["parts"])
    if any(r["source"] == "engine" and r.get("adapter") == "table" and r.get("engine") == "openmc" for r in rows):
        # the core's sentence: what the table hands
        # point kinetics, and what it does not; no link is drawn for it
        for r in rows:
            if r["source"] == "domain" and r.get("real") == "neutronics.point_kinetics":
                r["note"] = app("model.row.note.kinetics_table")
    return rows


# ---------------------------------------------------------------------------
# links, loops, the chain
# ---------------------------------------------------------------------------

def _domain_for(session, rows, capability, where, quantity=None, reads=False):
    for r in rows:
        if r["source"] != "domain":
            continue
        if capability is not None and r["capability"] != capability:
            continue
        if where not in (None, "*") and where not in r["parts"]:
            continue
        if quantity is not None:
            d = session.study.domains[r["domain"]]
            method, cap = d.spec(), d.cap()
            names = (list((method.requires if method else None) or (cap.requires if cap else [])) if reads
                     else list((method.provides if method else None) or (cap.provides if cap else [])))
            if quantity not in names:
                continue
        return r
    return None


def _from_provider(session, rows, provider, where, quantity, reads):
    if provider.startswith("domain:"):
        return _domain_for(session, rows, provider.split(":", 1)[1], where)
    if provider.startswith("engine:"):
        return next((r for r in rows if r.get("engine_use") == provider), None)
    return None


def links(session, rows, summary, plan):
    """The edges between solver rows: the study's couplings (resolved, or
    derived on a copy where a file states none) and, for what passes between
    engines and the model, the compiled plan's own wires (bug B2: the
    resolver records no coupling between two engines)."""
    edges = {}
    couplings = list(summary.get("couplings") or [])
    derived = summary.get("couplings_derived") or {}
    couplings += list(derived.get("couplings") or [])
    for c in couplings:
        if c.get("cadence") == "material":
            continue
        a = _from_provider(session, rows, c["from"], c["where"], c["quantity"], False)
        b = _from_provider(session, rows, c["to"], c["where"], c["quantity"], True)
        if a is None or b is None or a is b:
            continue
        edges.setdefault((a["id"], b["id"], c["quantity"], c["where"]), c.get("cadence") or "substep")
    if plan is not None:
        engines = {}
        for use_id, block in (getattr(plan, "engines", None) or {}).items():
            engines[getattr(block, "name", None)] = use_id
        for conn in getattr(getattr(plan, "model", None), "connections", None) or []:
            src, dst = getattr(conn, "src", None), getattr(conn, "dst", None)
            port = str(getattr(conn, "dst_port", "") or getattr(conn, "src_port", ""))
            quantity, _, where = port.partition("@")
            if "." in quantity or not quantity:
                continue          # a field's own wire beside its number (.profile, .mesh)
            where = where or "*"
            a = b = None
            if src in engines:
                a = next((r for r in rows if r.get("engine_use") == engines[src]), None)
            elif src == "model":
                a = _domain_for(session, rows, None, where, quantity, reads=False)
            if dst in engines:
                b = next((r for r in rows if r.get("engine_use") == engines[dst]), None)
            elif dst == "model":
                b = _domain_for(session, rows, None, where, quantity, reads=True)
            if a is None or b is None or a is b:
                continue
            usage = None
            for r in (a, b):
                if r["source"] == "engine":
                    usage = r["usage"]
            cadence = "constant" if usage in ("precompute", "post") else "macro"
            edges.setdefault((a["id"], b["id"], quantity, where), cadence)
    # an engine's answer a domain reads as a coefficient, not through a wire
    # (an OpenMC table handing point kinetics its k and delayed constants)
    for a in rows:
        if a["source"] != "engine":
            continue
        for b in rows:
            if b["source"] != "domain":
                continue
            d = session.study.domains[b["domain"]]
            method, cap = d.spec(), d.cap()
            reads = set((method.requires if method else None) or (cap.requires if cap else []))
            for quantity in a.get("produces") or []:
                if quantity in reads and not any(k[0] == a["id"] and k[1] == b["id"] and k[2] == quantity
                                                 for k in edges):
                    usage = a.get("usage")
                    edges.setdefault((a["id"], b["id"], quantity, "*"),
                                     "constant" if usage in ("precompute", "post") else "macro")
    by_id = {r["id"]: r for r in rows}
    out = []
    for (a, b, quantity, where), cadence in edges.items():
        ra, rb = by_id[a], by_id[b]
        within = ra["source"] == "domain" and rb["source"] == "domain"
        proven = None
        if not within:
            usage = next((r["usage"] for r in (ra, rb) if r["source"] == "engine" and r["adapter"] == "native"), None)
            key = PROVEN.get((_solver_kind(ra), _solver_kind(rb), usage)) or PROVEN.get(
                (_solver_kind(ra), _solver_kind(rb), None))
            proven = {"by": key} if key else None
        named = catalog_api.quantity_name(quantity)
        out.append({"id": f"link:{quantity}@{where}:{a}>{b}", "quantity": quantity, "where": where,
                    "from": a, "to": b, "cadence": cadence, "within_model": within, "proven": proven,
                    "line": say("model.link.line", quantity=Word(named["name"], id=quantity),
                                **{"from": word(ra["name"]) if ra["name"].get("key") else Word(ra["name"]["text"]),
                                   "to": word(rb["name"]) if rb["name"].get("key") else Word(rb["name"]["text"])},
                                where=where, cadence=Word(app(f"model.cadence.{cadence}")["text"],
                                                          key=f"model.cadence.{cadence}", id=cadence)),
                    "proof": (app("model.link.within") if within else
                              say("model.link.proven", by=proven["by"]) if proven else app("model.link.not_proven"))})
    return out


def _sccs(nodes, edges):
    """Strongly connected groups (Tarjan), in the order found."""
    index, low, on, stack, out = {}, {}, set(), [], []
    graph = {n: [b for a, b in edges if a == n] for n in nodes}
    counter = [0]

    def visit(v):
        index[v] = low[v] = counter[0]
        counter[0] += 1
        stack.append(v)
        on.add(v)
        for w in graph[v]:
            if w not in index:
                visit(w)
                low[v] = min(low[v], low[w])
            elif w in on:
                low[v] = min(low[v], index[w])
        if low[v] == index[v]:
            group = []
            while True:
                w = stack.pop()
                on.discard(w)
                group.append(w)
                if w == v:
                    break
            out.append(group)
    for n in nodes:
        if n not in index:
            visit(n)
    return out


def loops_and_chain(session, rows, edges):
    ids = [r["id"] for r in rows]
    pairs = [(e["from"], e["to"]) for e in edges]
    groups = _sccs(ids, pairs)
    by_id = {r["id"]: r for r in rows}
    loops = []
    sched = session.study.schedule
    for group in groups:
        if len(group) < 2:
            continue
        members = [i for i in ids if i in group]
        if all(by_id[m]["source"] == "domain" for m in members):
            continue           # one model, one integrator: no loop of solvers
        live_mc = [m for m in members if by_id[m].get("engine") == "openmc" and by_id[m].get("adapter") == "native"]
        settings = {k: sched.get(k, v) for k, v in COUPLING_DEFAULTS.items()}
        loops.append({"id": "loop:" + ",".join(members), "members": members, "settings": settings,
                      "line": (say("model.loop.picard", iters=settings["coupling_iters"],
                                   tol=Num(settings["coupling_tol"], ""))
                               if settings["coupling"] == "picard" else app("model.loop.explicit")),
                      "mc_noise": app("model.loop.mc_noise") if live_mc else None})
    # chain order: groups in dependency order (producers first), members adjacent
    order = []
    group_of = {n: i for i, g in enumerate(groups) for n in g}
    deps = {i: set() for i in range(len(groups))}
    for a, b in pairs:
        if group_of[a] != group_of[b]:
            deps[group_of[b]].add(group_of[a])
    done = set()
    while len(done) < len(groups):
        ready = [i for i in range(len(groups)) if i not in done and deps[i] <= done]
        if not ready:
            ready = [min(i for i in range(len(groups)) if i not in done)]
        first = min(ready, key=lambda i: min(ids.index(n) for n in groups[i]))
        done.add(first)
        order += [n for n in ids if n in groups[first]]
    linked = {n for p in pairs for n in p}
    nodes = [n for n in order if n in linked] + [n for n in ids if n not in linked]
    chain = {"nodes": nodes, "edges": [e["id"] for e in edges]} if len(rows) >= 2 and edges else None
    return loops, chain


def links_row(session, rows, edges, loops, open_):
    from .thought import row, field, _is_open
    if not edges:
        return None
    loop = loops[0] if loops else None
    line = say("model.links.line", count=len(edges),
               loop=word(loop["line"]) if loop else word(app("model.loop.none")))
    r = row("links", "links", app("model.links.name"), line, can_remove=False,
            parts=sorted({e["where"] for e in edges if e["where"] not in ("*", "")}))
    if _is_open(open_, "links"):
        sections = [{"id": "links", "label": app("model.links.name"), "fields": [],
                     "links": edges, "info": []}]
        if loop is not None:
            s = loop["settings"]
            sections.append({"id": "loop", "label": app("model.loop.label"), "loop": loop["id"], "fields": [
                field("coupling", app("model.loop.field.coupling"), "choice", s["coupling"],
                      choices=[{"id": "explicit", "label": app("model.loop.choice.explicit")},
                               {"id": "picard", "label": app("model.loop.choice.picard")}],
                      default=COUPLING_DEFAULTS["coupling"]),
                field("coupling_iters", app("model.loop.field.iters"), "int", s["coupling_iters"],
                      default=COUPLING_DEFAULTS["coupling_iters"], minimum=1),
                field("coupling_tol", app("model.loop.field.tol"), "number", s["coupling_tol"],
                      default=COUPLING_DEFAULTS["coupling_tol"], minimum=0, minimum_exclusive=True),
                field("coupling_relax", app("model.loop.field.relax"), "number", s["coupling_relax"],
                      default=COUPLING_DEFAULTS["coupling_relax"], minimum=0, maximum=2,
                      minimum_exclusive=True)],
                "info": [app("model.loop.help")] + ([loop["mc_noise"]] if loop["mc_noise"] else [])})
        r["form"] = {"sections": sections, "focus": "loop" if loop else "links"}
    return r


# ---------------------------------------------------------------------------
# levels
# ---------------------------------------------------------------------------

def heat_levels(session, row_):
    """How heat in a solid can be solved, for this row's parts: one
    temperature; through the thickness (every part, each with an axis); on a
    3-D mesh (meshfem, one body at a time, in the configuration a shipped
    study exercises); CalculiX (a hand-made case)."""
    parts = row_["parts"]
    method = row_.get("method")
    lone = fx.without_axis(session)
    losses = [e for e in session.effects or [] if e.get("kind") == "heat_loss"]
    blockers = fx.needs_profile(session)
    out = [{"id": "heat/lumped", "plain": app("model.level.heat.lumped"), "help": app("model.level.heat.lumped.help"),
            "real": "heat.lumped", "core": {"label": ctext('One temperature per body, conduction across contacts', "g4catalog.Method.label")},
            "limits": limits_of("heat", "lumped"),
            "kind": "method", "tier": "screening", "cost": cost_word("free"),
            "chosen": method == "lumped", "available": not blockers,
            "why_not": app("model.level.lumped.needed_profile") if blockers else None,
            "runs_here": True, "runs_here_why": None, "switch": None}]
    why = None
    refused = stack_not_offered(session)
    if lone:
        why = say("model.level.stack.no_axis", parts=lone)
    elif refused:
        why = refused
    elif losses:
        why = app("effects.loss.not_on_profile")
    out.append({"id": "heat/stack_1d", "plain": app("model.level.heat.stack_1d"),
                "help": app("model.level.heat.stack_1d.help"),
                "real": "heat.stack_1d", "core": {"label": ctext("Finite elements through a body's thickness", "g4catalog.Method.label")},
            "limits": limits_of("heat", "stack_1d"),
                "kind": "method", "tier": "working", "cost": cost_word("seconds"),
                "chosen": method == "stack_1d", "available": why is None, "why_not": why,
                "runs_here": True, "runs_here_why": None, "switch": None,
                "applies_to": "every part"})
    out.append(mesh_level(session, parts))
    out.append({"id": "heat/fem", "plain": app("model.level.heat.fem"), "help": app("model.level.heat.fem.help"),
                "real": "heat.fem", "core": {"label": ctext('Temperature from a supplied CalculiX case', "g4catalog.Method.label")},
            "limits": limits_of("heat", "fem"),
                "kind": "method+engine", "tier": None, "cost": None, "side": app("model.level.outside_program"),
                "chosen": method == "fem", "available": False, "why_not": app("model.level.fem.case"),
                "runs_here": False, "runs_here_why": None, "switch": None, "program_writable": False})
    return out


def stack_not_offered(session):
    """Why the core does not offer heat.stack_1d here, or None: the method's
    own applies_when asked of every part it would solve (g4catalog.applies
    through the session's view - the core's one source), in the core's words
    for where a tube is met (g4regions.how_met). What the core
    will refuse is not offered."""
    import g4catalog
    cap = g4catalog.capability("heat")
    method = cap.method("stack_1d") if cap else None
    if method is None:
        return None
    view = session.view()
    solved = set(fx._filled(session)) - set(fx.mesh_parts(session))
    refused = [r.name for r in view.regions if r.name in solved and not g4catalog.applies(method.applies_when, r, view)]
    if not refused:
        return None
    met = [entry for entry in fx.tube_ends_met(session) if entry[0] in refused]
    if met:
        tube, other, where = met[0]
        out = say("model.level.stack.end_met", tube=tube, other=other, where=where)
        out["core"] = ctext(where, "g4regions.how_met")
        return out
    return say("model.level.stack.not_offered", parts=refused)


def mesh_level(session, parts):
    """The 3-D level: meshfem, transient, one body at
    a time, as krusty_free_run_study exercises; a part that touches another
    part with a temperature would have its contact faces insulated in that
    solve, a pairing the core's own studies do not prove."""
    entry = {"id": "engine/meshfem", "plain": app("model.level.heat.mesh"), "help": app("model.level.heat.mesh.help"),
             "real": "meshfem", "core": {"label": ctext('Conduction on a mesh built from the geometry', "g4catalog.Engine.label")},
            "limits": limits_of("heat", "meshfem"),
             "kind": "engine", "tier": "reference", "cost": cost_word("minutes"),
             "chosen": all(p in fx.mesh_parts(session) for p in parts) and bool(parts),
             "exercised_by": "examples/engines/krusty_free_run_study.json (transient, one body)",
             "program_writable": True, "writes": "engine_uses: meshfem per_step, inline settings",
             "needs": [app(f"model.level.mesh.needs.{n}") for n in ("body", "gmsh", "backend")]}
    why = None
    if len(parts) != 1:
        why = app("model.level.mesh.one_part")
    else:
        part = parts[0]
        touching = []
        for a, b, _area, _d in fx._interfaces(session):
            if part in (a, b):
                touching.append(b if a == part else a)
        shape = next((b.get("shape") for b in geometry.scene(session)["bodies"] if b["name"] == part), None)
        kinds = {e.get("kind") for e in session.effects or [] if not e.get("assumed") and part in fx._parts(session, e)}
        if shape not in ("box", "tube", "sphere"):
            why = app("model.level.mesh.shape")
        elif touching:
            why = say("model.level.mesh.touching", part=part, others=touching)
        elif kinds & {"heat_loss", "fluid_cooling", "held"}:
            why = app("model.level.mesh.effects_not_carried")
    entry["available"] = why is None
    entry["why_not"] = why
    runs_why, switch = None, None
    if core.fence_enabled():
        runs_why = app("model.runs_here.fenced", engine="meshfem")
        if core.fence_mode() == "all":
            switch = {"method": "service.set_settings", "params": {"fence": "native"},
                      "label": app("model.switch.native"), "says": app("model.switch.native.says")}
    # fenced: it is not started here; unfenced: whether gmsh and scikit-fem are
    # here is known only when it starts (nothing is started to find out)
    entry.update(runs_here=False if core.fence_enabled() else None, runs_here_why=runs_why, switch=switch,
                 runs_here_said=None if core.fence_enabled() else app("model.runs_here.checked_at_start"))
    return entry


def method_levels(session, row_):
    """Any other phenomenon: the capability's methods, built ones offered,
    an engine-backed one only as what it needs."""
    import g4catalog
    d = session.study.domains[row_["domain"]]
    cap = d.cap()
    out = []
    for m in (cap.methods if cap else []):
        engine = g4catalog.engine(m.engine) if m.engine else None
        why = None
        if not m.ready():
            why = app("model.not_built")
        elif engine is not None:
            what = app(f"model.level.engine.{CASE_ENGINES.get(engine.id, 'program')}")
            why = say("model.level.engine.needs", engine=engine_word(engine.id), what=word(what))
        out.append({"id": f"{d.capability}/{m.id}", "plain": _key_or(f"model.level.{d.capability}.{m.id}",
                                                                    ctext(m.label, "g4catalog.Method.label")),
                    "real": f"{d.capability}.{m.id}", "core": {"label": ctext(m.label, "g4catalog.Method.label")},
                    "kind": "engine" if engine else "method",
                    "tier": m.tier, "cost": cost_word(m.cost),
                    "limits": limits_of(d.capability, m.id, m.limits),
                    "chosen": m.id == d.method, "available": why is None, "why_not": why,
                    "runs_here": engine is None, "runs_here_why": None, "switch": None})
    return out


def _setting_field(s):
    from .thought import field
    kind = ("number_unit" if s.get("kind") in ("float", "int") and s.get("unit") else
            "number" if s.get("kind") in ("float", "int") else
            "choice" if s.get("choices") else "bool" if s.get("kind") == "bool" else "text")
    return field(s["name"], s["label"], kind, s.get("value"), s.get("unit") or None,
                 [s["unit"]] if s.get("unit") else [], default=s.get("default"), assumed=s.get("assumed", False),
                 source=s["from"], minimum=s.get("minimum"), maximum=s.get("maximum"),
                 choices=[{"id": c, "label": {"key": None, "text": str(c), "source": "core",
                                              "from": "g4system.Param.choices"}} for c in s["choices"]]
                 if s.get("choices") else None, core=s.get("core"))


def solver_form(session, row_, section=None):
    from .thought import field
    sections = []
    if row_["source"] == "domain":
        levels = heat_levels(session, row_) if row_["capability"] == "heat" else method_levels(session, row_)
        sections.append({"id": "level", "label": app("model.section.level"), "levels": levels, "fields": []})
        filled = _filled(session)
        heat = row_["capability"] == "heat"
        sections.append({"id": "parts", "label": app("model.add.which_parts"), "fields": [
            field("parts", app("model.field.parts"), "parts", row_["parts"],
                  choices=[{"id": p, "label": {"key": None, "text": p, "source": "study"}} for p in filled],
                  editable=not heat, why_not=app("model.parts.heat_all") if heat else None)]})
        leads = row_.get("lead_inputs") or []
        sections.append({"id": "lead", "label": app("model.section.lead"), "lead_inputs": leads, "fields": [
            field(l["name"], l["label"], "number_unit" if l.get("kind") in ("float", "int") else
                  ("per_part" if l["from"] == "material" else "per_contact" if l["from"] == "computed" else "text"),
                  l.get("value"), l.get("unit"),
                  [l["unit"]] if l.get("unit") else [], default=l.get("default"), assumed=l.get("assumed", False),
                  source=l["from"], help=None, core=l.get("core"), required=l.get("required", False),
                  minimum=l.get("minimum"), maximum=l.get("maximum"), per_part=l.get("per_part"),
                  per_contact=l.get("per_contact"), line=l.get("line"),
                  editable=l["from"] not in ("material", "computed"),
                  edit_at="system" if l["from"] == "material" else None) for l in leads],
                         "info": [row_["other_settings"]]})
        if section == "other":
            d = session.study.domains[row_["domain"]]
            sections.append({"id": "other", "label": row_["other_settings"], "settings": other_settings(session, d),
                             "fields": [_setting_field(s) for s in other_settings(session, d)]})
    else:
        settings = session.study.engine_uses[[u.id for u in session.study.engine_uses].index(row_["engine_use"])]
        if settings.why == fx.WHY_MESH:
            # a part the person put on a 3-D mesh: the heat levels, to go back
            sections.append({"id": "level", "label": app("model.section.level"),
                             "levels": heat_levels(session, dict(row_, method="meshfem")), "fields": []})
        sections.append({"id": "solver", "label": app("model.section.solver"),
                         "fields": engine_settings(session, settings, settings.why == WHY_STANDIN),
                         "info": [x for x in (row_.get("stand_in"), row_.get("runs_here_why")) if x]
                         + ([app("model.connect.yours")] if settings.why == WHY_STANDIN else [])})
    return {"sections": sections, "focus": section or "level"}


# ---------------------------------------------------------------------------
# what may be added
# ---------------------------------------------------------------------------

def phenomena_offered(session):
    """"+ Something else also happens": each capability with the parts it
    applies to, built methods only (Method.ready()); the
    effects' own capabilities are the Effects card's. A reaction on a solid
    part is valid only where its fuel is a species of that part."""
    from . import modeledit
    out = []
    effect_caps = set(fx.PROFILE_CAPS) | {"heat"}
    filled = _filled(session)
    in_study = {d.capability for _i, d in shown_domains(session)}
    for fieldset in modeledit.phenomena(session):
        for cap in fieldset["capabilities"]:
            if cap["id"] in effect_caps:
                continue
            applies = [p for p in cap["applies_to"] if p in filled]
            note = None
            if cap["id"] == "combustion":
                applies = [p for p in filled if species_of(session, [p])]
                note = app("model.add.combustion.note")
            why = None
            if not cap["built"]:
                why = app("model.not_built")
            elif not applies and cap["id"] == "combustion":
                why = app("model.add.combustion.no_species")
            elif not applies:
                rule = cap["applies_when"]
                why = say("model.add.nowhere", rule=word(app(f"applies.{rule}")) if f"applies.{rule}" in TEXTS
                          else Word(rule, id=rule, args={"raw": True}))
            entry = {"id": cap["id"], "label": cap["label"],
                     "plain": _key_or(f"model.plain.{cap['id']}", short_name(cap["id"])), "core": {"label": cap["label"]},
                     "field": fieldset["id"], "applies_to": applies, "available": why is None, "why_not": why,
                     "note": note, "in_study": cap["id"] in in_study,
                     "sets_flags": list(DAMAGE_FLAGS.get(cap["id"], ()))}
            if cap["id"] == "combustion" and why is None:
                entry["form"] = combustion_form(session, applies)
            out.append(entry)
    return out


def combustion_form(session, applies):
    """What "+ Something else also happens -> heat-giving reaction" asks
    before it is added: its parts, its fuel as a choice
    among the chosen parts' own species (each choice says which parts hold
    it: the fuel must be a species of every part it burns in),
    and its lead inputs with the catalogue's values. Sent as
    `phenomenon.add {capability: combustion, parts, params: {fuel, ...}}`."""
    import g4catalog
    from .thought import field
    method = next((m for m in g4catalog.capability("combustion").methods if m.ready()), None)
    species = {}
    for part in applies:
        for name in species_of(session, [part]):
            species.setdefault(name, []).append(part)
    fields = [field("parts", app("model.add.which_parts"), "parts", list(applies),
                    choices=[{"id": p, "label": {"key": None, "text": p, "source": "study"}} for p in applies]),
              field("fuel", app("model.add.fuel.label"), "choice", None, required=True,
                    choices=[{"id": s, "label": {"key": None, "text": s, "source": "study",
                                                 "from": "the part's own species"}, "parts": parts}
                             for s, parts in species.items()],
                    help=app("model.add.fuel.help"))]
    if method is not None:
        params = {p.name: p for p in method.params}
        for name in LEAD["combustion.global_rate"]:
            p = params.get(name)
            if p is None or name == "fuel":
                continue
            label = lead_label("combustion.global_rate", p.name, ctext(p.label, "g4system.Param.label"))
            fields.append(field(p.name, label, "number_unit" if p.unit else "number", p.default, p.unit or None,
                                [p.unit] if p.unit else [], default=p.default, assumed=True, source="catalogue",
                                minimum=p.minimum, maximum=p.maximum,
                                core={"label": ctext(p.label, "g4system.Param.label"),
                                      "help": ctext(p.help, "g4system.Param.help") if p.help else None}))
    return {"sections": [{"id": "add", "label": app("model.add"), "fields": fields,
                          "info": [app("model.add.combustion.note")]}],
            "method": "phenomenon.add", "params": {"capability": "combustion"}, "focus": "fuel"}


def species_of(session, parts):
    names = []
    for part in parts:
        region = session.spec.regions.get(part)
        if region is None or region.mixture is None:
            continue
        for molecule in region.mixture.molecules():
            if molecule.name not in names:
                names.append(molecule.name)
    return names


def solvers_offered(session):
    """"+ Connect a solver": what a program may write: your own
    formula or a stored table in place of a solver, said as your statement;
    meshfem is a level of the heat row; the rest are listed with why not."""
    import g4catalog
    out = [{"id": "formula", "label": app("model.connect.formula"), "help": app("model.connect.formula.help"),
            "available": True, "writes": "engine_uses: a use with `formulas` and `needs` (an analytic stand-in)",
            "method": "solver.add", "form": connect_form(session, "formula")},
           {"id": "table", "label": app("model.connect.table"), "help": app("model.connect.table.help"),
            "available": True, "writes": "engine_uses: a use with `path` (a stored table)",
            "method": "solver.add", "form": connect_form(session, "table")}]
    for eng in g4catalog.ENGINES:
        if eng.id == "meshfem":
            why = app("model.connect.meshfem")
        elif eng.id in WSL_ENGINES:
            why = say("model.verdict.wsl", solver=engine_word(eng.id))
        elif eng.id in CASE_ENGINES:
            why = say("model.level.engine.needs", engine=engine_word(eng.id),
                      what=word(app(f"model.level.engine.{CASE_ENGINES[eng.id]}")))
        else:
            why = app("model.connect.not_exercised")
        out.append({"id": f"engine/{eng.id}", "label": engine_name(eng.id),
                    "core": {"label": ctext(eng.label, "g4catalog.Engine.label")}, "available": False,
                    "why_not": why, "modes": [m for m in eng.mode_ids() if m != "on_trigger"]})
    return out


def quantity_text(q):
    """A quantity's name as a Text with its id (the app names it by the id)."""
    named = catalog_api.quantity_name(q)
    return {"key": None, "text": named["name"], "source": "core", "from": "catalog.quantity_name", "id": q,
            "quantity_id": q}


def _model_reads(session):
    """What the model's own solvers work out: what a stand-in may read."""
    reads = []
    for _i, d in shown_domains(session):
        method, cap = d.spec(), d.cap()
        for q in (method.provides if method else None) or (cap.provides if cap else []):
            if q not in reads:
                reads.append(q)
    return reads


SETTING_KEYS = {"formulas": "model.connect.field.formulas", "needs": "model.connect.field.needs",
                "path": "model.connect.field.path", "where": "model.connect.field.parts"}


def engine_settings(session, use, editable):
    """An engine use's own settings as fields: a stand-in's formula text per
    quantity it gives, what it reads, its table file and its parts, keyed
    and of their own kinds (as in the connect form); any other setting by
    its id, as the file holds it."""
    from .thought import field
    filled = _filled(session)
    out = []
    params = dict(use.params)
    if "formulas" in params or (editable and adapter_of(use) == "formula"):
        out.append(field("formulas", app(SETTING_KEYS["formulas"]), "formulas", dict(params.get("formulas") or {}),
                         required=True, help=app("model.connect.formulas.help"), one_per="produces",
                         quantities=[quantity_text(q) for q in use.produces], editable=editable))
    if "formulas" in params or "needs" in params:
        reads = _model_reads(session)
        needs = list(params.get("needs") or [])
        out.append(field("needs", app(SETTING_KEYS["needs"]), "checklist", needs,
                         choices=[quantity_text(q) for q in reads + [n for n in needs if n not in reads]],
                         editable=editable))
    if "path" in params:
        out.append(field("path", app(SETTING_KEYS["path"]), "file", params.get("path"), required=True,
                         help=app("model.connect.path.help"), file_types=["json"], editable=editable))
    if "where" in params or editable:
        out.append(field("where", app(SETTING_KEYS["where"]), "parts", list(params.get("where") or use.regions(
            session.body_names())), choices=[{"id": p, "label": {"key": None, "text": p, "source": "study"}}
                                             for p in filled], editable=editable))
    for k in sorted(params):
        if k in SETTING_KEYS:
            continue
        # the settings a person meets on the shipped examples are named in
        # the card's words; any other stays its id, marked as one (Batch 2, 11)
        known = k in ENGINE_SETTING
        label = app(f"model.engine.setting.{k}") if known else {
            "key": None, "text": k, "source": "core", "from": "the engine use's setting id", "raw_id": True}
        unit = ENGINE_SETTING.get(k, {}).get("unit")
        out.append(field(k, label, "number_unit" if unit else "json", params[k], unit, [unit] if unit else None,
                         editable=False, raw_id=not known,
                         help=app(f"model.engine.setting.{k}.help") if f"model.engine.setting.{k}.help" in TEXTS
                         else None))
    return out


# the engine settings of the shipped studies and examples, by id (their unit where they have one)
ENGINE_SETTING = {"config": {}, "workdir": {}, "map": {}, "mesh_size": {"unit": "m"}, "cells": {},
                  "boundary": {}, "shapes": {}, "volume_tolerance": {}, "backend": {}, "transient": {},
                  "carry_state": {}, "conductivity": {"unit": "W/m/K"}, "specific_heat": {"unit": "J/kg/K"}}


def connect_form(session, kind):
    """The form behind "+ Connect a solver" for your own formula or a stored
    table in place of a solver: which program it stands for (with each mode
    the catalogue lists for it, never on_trigger, and what it gives in that
    mode), when it gives its answer, what it gives, what it reads (a
    formula), the formula text or the table file, and on which parts. Sent
    as `solver.add {kind, engine, usage, produces, needs, formulas | path,
    parts}`; the row afterwards says it is your statement."""
    import g4catalog
    from .thought import field
    engines = []
    for eng in g4catalog.ENGINES:
        if eng.id == "geant4":
            continue        # Geant4 always runs as itself (g4engine.adapter_class l.1751)
        modes = []
        for m in eng.mode_ids():
            if m == "on_trigger":
                continue
            gives = list(eng.produces(m))
            if gives:
                modes.append({"id": m, "label": app(f"model.usage.{m}"),
                              "produces": [{"id": q, "quantity_id": q, "label": quantity_text(q)}
                                           for q in gives]})
        if modes:
            engines.append({"id": eng.id, "label": engine_name(eng.id), "modes": modes})
    reads = _model_reads(session)
    fields = [field("engine", app("model.connect.field.engine"), "choice", None, required=True,
                    choices=[{"id": e["id"], "label": e["label"]} for e in engines]),
              field("usage", app("model.connect.field.usage"), "choice", None, required=True,
                    choices_from="engine.modes"),
              field("produces", app("model.connect.field.produces"), "checklist", [], required=True,
                    choices_from="engine.modes.produces")]
    if kind == "formula":
        fields += [field("needs", app("model.connect.field.needs"), "checklist", [],
                         choices=[{"id": q, "label": quantity_text(q)}
                                  for q in reads]),
                   field("formulas", app("model.connect.field.formulas"), "formulas", {}, required=True,
                         help=app("model.connect.formulas.help"), one_per="produces")]
    else:
        fields.append(field("path", app("model.connect.field.path"), "file", None, required=True,
                            help=app("model.connect.path.help"), file_types=["json"]))
    filled = _filled(session)
    fields.append(field("parts", app("model.connect.field.parts"), "parts", list(filled),
                        choices=[{"id": p, "label": {"key": None, "text": p, "source": "study"}} for p in filled]))
    return {"kind": kind, "engines": engines, "sections": [{"id": "connect", "label": app(f"model.connect.{kind}"),
                                                           "fields": fields, "info": [app("model.connect.yours")]}],
            "focus": "connect"}


# ---------------------------------------------------------------------------
# the card
# ---------------------------------------------------------------------------

def verdict(session, contract, rows):
    can = contract["can_run"]
    blocked = can.get("blocked_here") or []
    reasons = []
    switches = []
    # which solver and why: each solver that does not run here, in its row's own words
    for r in rows:
        if r["source"] == "engine" and not r["runs_here"]:
            reasons.append({"solver": r["id"], "text": r["runs_here_why"]})
            switches.append(r.get("switch"))
    # and what else the contract says stops it (a goal nothing computes, ...)
    for reason in blocked:
        args = reason.get("args") or {}
        if args.get("use"):
            continue
        if reason.get("key") == "C4.blocked.goal_zero":
            # a solver that is there and does not start here would compute it:
            # its own reason is said above; "nothing works it out" is not true
            if any(r["source"] == "engine" and not r["runs_here"] and args.get("quantity_id") in (r.get("produces") or [])
                   and (not args.get("body") or args.get("body") in r["parts"]) for r in rows):
                continue
            text = say("model.verdict.goal_zero", quantity=Word(args.get("quantity"), id=args.get("quantity_id")),
                       part=args.get("body"))
            text["core"] = reason
            reason = text
        reasons.append({"solver": None, "text": reason})
    switch = switches[0] if switches and all(s is not None for s in switches) else None
    problems = [keyed_problem(p) for p in can.get("problems") or []]
    ready = bool(can.get("ready")) and not any(r["source"] == "engine" and not r["runs_here"] for r in rows)
    state = can.get("state") if not ready or can.get("state") != "ready" else "ready"
    if not ready and state == "ready":
        state = "not_exercised"
    # the head line says what kind of reason stops it: the machine's (a program not started here, one
    # missing) or the model's (the core refuses it, or a goal nothing computes)
    if ready:
        text = app("model.verdict.ready")
    elif state == "not_yet":
        text = app("model.verdict.model")
    else:
        text = app("model.verdict.not_here")
    return {"can_run": ready, "state": state, "text": text, "reasons": reasons, "switch": switch,
            "problems": problems, "unavailable": can.get("unavailable") or []}


LOAD_EFFECT = dict({k: v[0] for k, v in fx.LOAD_KIND.items()}, mass_flow="fluid_cooling")


def keyed_problem(text):
    """A contract problem in the card's words where it has them (the core's
    sentence under `core`): a measurement file the core cannot read."""
    import re
    found = re.search(r"Could not read measurements from (?P<file>.+?)\.$", (text or {}).get("text") or "")
    if found:
        out = say("have.measurement_unreadable", file=found.group("file"))
        out["core"] = text
        return out
    return text


def condition_lines(session):
    """What acts on it, as the core holds it (each load with its value), in
    the card's own number rule; the load named by the effect kind's own
    words (the core's load label only for a load no effect states)."""
    out = []
    for applied in session.study.loads:
        entry = applied.spec()
        kind = LOAD_EFFECT.get(applied.load)
        if applied.load == "ambient_pressure":
            value = float(applied.amount() or 0.0)
            out.append(say("effects.assume.pressure", pressure=Num(1, "atm") if abs(value - 101325.0) < 1e-6
                           else Num(value, entry.unit if entry else "Pa")))
            continue
        out.append(say("model.contract.condition",
                       load=(Word(app(f"effect.kind.{kind}")["text"], key=f"effect.kind.{kind}", id=applied.load)
                             if kind else Word(entry.label if entry else applied.load, id=applied.load)),
                       value=Num(applied.amount(), entry.unit if entry else ""),
                       where=list(applied.where) if applied.where else word(app("model.contract.where.every"))))
    return out


# an absence said only where it bears on what is asked: a "nothing does X"
# sentence about one of these quantities needs a part, effect, goal or
# phenomenon of the same family
FAMILIES = {
    "radiation": {"ports": {"dose_rate", "neutron_flux", "niel_rate", "dpa", "fission_power", "radiation_dose"},
                  "kinds": {"dose", "neutron_flux", "lattice_damage"},
                  "capabilities": {"radiation_field", "neutronics", "lattice_damage", "shielding_dose", "radiolysis",
                                   "depletion", "decay_heat", "defect_kinetics", "gas_release",
                                   "semiconductor_damage", "biological_response", "dose_schedule", "flux_schedule"}},
    "electric": {"ports": {"current", "electric_current", "voltage"},
                 "kinds": {"current"},
                 "capabilities": {"joule_heating", "electrical_load", "battery_ageing", "electrophysiology"}},
}


def _relevant(session, port):
    for family in FAMILIES.values():
        if port not in family["ports"]:
            continue
        if any(e.get("kind") in family["kinds"] for e in session.effects or [] if not e.get("assumed")):
            return True
        if any(g.quantity in family["ports"] for g in session.study.goals):
            return True
        if any(d.capability in family["capabilities"] and d.why == ASKED for d in session.study.domains):
            return True
        return False
    return True


def effect_lines(session):
    """Each effect the cards hold, in the Effects card's own words: its kind,
    its amounts, how in time and where ("rests on" is built
    from the effects, not from the core's loads alone). The ambient pressure
    is said by `condition_lines`; an effect still waiting for a number is
    not written to the core and is not said."""
    from .thought import effect_line, time_pill, where_pill
    out = []
    for e in fx.sync(session) or []:
        if e.get("assumed") or e["kind"] == "pressure" or fx.missing(e) is not None:
            continue
        kind = word(app(f"effect.kind.{e['kind']}"))
        if e.get("read_only"):
            out.append(e["read_only"])
            continue
        what = effect_line(session, e)
        where = where_pill(session, e)["text"]
        if fx.KINDS.get(e["kind"], {}).get("time"):
            line = say("model.rests.effect", effect=kind, what=what, when=time_pill(e)["text"], where=where)
        else:
            line = say("model.rests.effect.no_time", effect=kind, what=what, where=where)
        # the amounts are the row's own line, a Text with raw numbers in its args (never "100 W" as a string)
        line["args"]["what"] = what
        line["args"]["effect_id"] = e["id"]
        line["args"]["effect_kind"] = e["kind"]
        out.append(line)
    return out


HEAT_PORTS = ("heat_source",)


def _solver_heated(session):
    """Heat a solver of the model gives a part: each domain
    the cards do not own (not an effect's carrier, not the resolver's zero
    source) and each engine use that gives `heat_source`, with its parts and
    its name as the Model card says it. [{solver, name, parts}]"""
    out = []
    filled = _filled(session)
    for _i, d in shown_domains(session):
        if d.capability == "heat":
            continue
        method, cap = d.spec(), d.cap()
        provides = list((method.provides if method else None) or (cap.provides if cap else []))
        if not any(p in provides for p in HEAT_PORTS):
            continue
        name = _key_or(f"model.plain.{d.capability}", ctext(cap.label if cap else d.capability,
                                                              "g4catalog.Capability.label"))
        out.append({"solver": f"{d.capability}.{d.method}", "name": name,
                    "parts": [p for p in (list(d.where) or filled) if p in filled]})
    bodies = session.body_names()
    for use in session.study.engine_uses:
        if not any(p in (use.produces or []) for p in HEAT_PORTS):
            continue
        out.append({"solver": use.id, "name": engine_name(use.engine),
                    "parts": [p for p in use.regions(bodies) if p in filled]})
    return [h for h in out if h["parts"]]


def solver_heat_lines(session):
    return [say("effects.heated_by_solver", solver=word(h["name"]) if h["name"].get("key")
                else Word(h["name"]["text"], id=h["solver"]), parts=h["parts"])
            for h in _solver_heated(session)]


def rests_on(session, contract):
    """What the answer rests on: the ambient pressure, every effect the
    cards hold (its amounts, where and when), then the assumptions that bear
    on what is asked. An absence ("nothing heats X") reaches here only where
    nothing in the study feeds it (model.zero_lines), so an effect and its
    absence are never both said."""
    out = [line for line in condition_lines(session) if line.get("key") == "effects.assume.pressure"]
    out += effect_lines(session)
    out += solver_heat_lines(session)
    for group in contract["assumptions"]:
        for line in group["assumptions"]:
            key = line.get("key") or ""
            port = (line.get("args") or {}).get("quantity_id")
            if key.startswith("assumption.zero") and port and not _relevant(session, port):
                continue
            if key == "assumption.zero.dose_rate":
                text = say("model.assume.zero.dose_rate", body=(line.get("args") or {}).get("body"))
                text["core"] = line
                line = text
            if line not in out:
                out.append(line)
    return out


def answer_line(session, goal):
    """A goal as the contract says it: its quantity, its parts, how one
    number is taken (keyed, `model.reduce.*`) and its forms
    (`model.contract.form.*`)."""
    import g4reduce
    from . import forms
    ref = session.goal_ref(goal)
    named = catalog_api.quantity_name(goal.quantity)
    show = forms.forms_of(session.study, ref)
    form_texts = [app(f"model.contract.form.{f}") for f in show]
    forms_word = Word(", ".join(t["text"] for t in form_texts), id=",".join(show))
    where = list(goal.where) if goal.where else word(app("model.contract.where.every"))
    how = None
    if goal.reduce:
        try:
            r = g4reduce.parse(goal.reduce)
        except g4reduce.ReductionError:
            r = None
        if r is not None:
            if r.operator == "probe":
                x, y, z = (list(r.point) + [0, 0, 0])[:3]
                how = say("model.reduce.probe", x=Num(x, "m"), y=Num(y, "m"), z=Num(z, "m"))
                how["args"]["method_id"] = r.method
            elif r.operator in ("fraction_above", "volume_above"):
                how = (app(f"model.reduce.{r.operator}.criterion") if r.limit is None else
                       say(f"model.reduce.{r.operator}", limit=Num(r.limit, r.unit or "")))
            elif r.face is not None and f"model.reduce.{r.operator}.face" in TEXTS:
                how = say(f"model.reduce.{r.operator}.face", face=r.face)
            elif f"model.reduce.{r.operator}" in TEXTS:
                how = app(f"model.reduce.{r.operator}")
            else:
                how = ctext(r.describe(), "g4reduce.Reduction.describe")
    common = dict(quantity=Word(named["name"], id=goal.quantity), where=where, forms=forms_word, goal=ref)
    line = say("model.contract.answer", how=how, **common) if how else say("model.contract.answer.plain", **common)
    line["args"]["forms_keys"] = [t["key"] for t in form_texts]
    return line


def will_not_say(session, contract, rows):
    """What it will not tell you: each solver's own limit in the card's
    words (heat's levels, point kinetics, the global reaction rate), the
    catalogue's `limits` for any other method, and the study type's note."""
    out, said = [], set()

    def add(text):
        mark = text.get("key") or text["text"]
        if mark not in said:
            out.append(text)
            said.add(mark)
    for r in rows:
        if r.get("limits"):
            add(r["limits"])
    if len(rows) == 1 and rows[0].get("limits"):
        # one solver: its row says its limit (and points to the level that
        # shows more); "will not say" lists the other limits
        said_once = rows[0]["limits"]
        out.remove(said_once)
    # the limits of what is used, in the mode it is used:
    # each domain the study holds (an effect's carrier too), never the
    # resolver's plumbing; a method's catalogue limit is replaced by the
    # card's sentence for the way it is used here
    used = set()
    for d in session.study.domains:
        method = d.spec()
        if method is not None and method.limits:
            used.add(method.limits)
        if _plumbing(d):
            continue
        limit = domain_limit(d)
        if limit is not None:
            add(limit)
    # what is left of the contract's list: the study type's own note
    for m in contract["will_not_tell"]["method_limits"]:
        if m["limit"]["text"] not in used:
            add(m["limit"])
    return out


def domain_limit(d):
    """What one domain does not show, as it is used: a heat loss in its
    convection mode is no radiation (the view-factor limit is not its); a
    film coefficient you gave is no correlation (its Reynolds and Prandtl
    range is not its)."""
    method = d.spec()
    params = d.params or {}
    if (d.capability, d.method) == ("radiative_exchange", "gray_ambient") \
            and str(params.get("mode", "radiation")) == "convection":
        return app("model.limits.heat_loss.convection")
    if d.capability == "convection" and float(params.get("h", 0.0) or 0.0) > 0:
        if d.method == "wall_film":
            return app("model.limits.convection.wall_film.h_stated")
        if d.method == "correlation":
            return app("model.limits.convection.h_stated")
    return limits_of(d.capability, d.method, method.limits if method else None)


def card_note(rows, loops):
    """What is on the card, by count."""
    if not rows:
        return app("thought.model.note")
    if loops:
        members = len(loops[0]["members"])
        if len(rows) > members:
            # count what is true: three rows, two of them in the loop
            return app("model.note.loop.of", count=len(rows), loop=members)
        return app("model.note.loop", count=members)
    if len(rows) == 1:
        return app("model.note.one")
    return app("model.note.together", count=len(rows))


def run_folder(session):
    """The run folder chip: its name and the free space where runs are
    written (runs.free_disk, as the launch card reads it): the service's own
    runs_root setting (the folder the launch card lists too), measured on
    its drive at the moment the card is built, never cached."""
    from . import runs
    root = core.SETTINGS.get("runs_root") or core.default_runs_root()
    disk = runs.free_disk(root)
    out = {"folder": say("run.folder.chip", name=word(app("run.folder.local"))), "disk": None, "free": None}
    if disk:
        out["disk"] = {"free_bytes": disk["free_bytes"], "total_bytes": disk["total_bytes"], "drive": disk["drive"]}
        out["free"] = say("run.folder.free", free=Num(round(disk["free_bytes"] / 1e9, 1), "GB"),
                          total=Num(round(disk["total_bytes"] / 1e9), "GB"), drive=disk["drive"])
    return out


def looked_at_only(session):
    """A study opened from a file or a reopened draft whose model is not
    worked out yet: reading its model card works the model out on the side
    and puts the study back, so opening and looking writes nothing but where
    the person stood. An edit on the card works it out for real."""
    return not session.resolved and bool(session.from_file or session.reopened_draft)


def build(session, open_):
    if looked_at_only(session) and session.study.goals and _filled(session):
        from .thoughtedit import _restore, _snapshot
        snap = _snapshot(session)
        try:
            return _build(session, open_)
        finally:
            _restore(session, snap)
    return _build(session, open_)


def _build(session, open_):
    from .thought import _card, _is_open, row
    study = session.study
    fx.sync(session)
    filled = _filled(session)
    if not session.resolved and study.goals and filled:
        with core.core_call():
            model.resolve(session)
    pending = []
    for hole in study.open:
        if hole.blocking and not hole.answered():
            from . import flow as flow_
            c = flow_.hole_card(session, hole)
            pending.append(row(f"question:{model.hole_key(hole)}", "question", c["prompt"], c["why"],
                               status="needs", refusal=c["prompt"], parts=[hole.where] if hole.where else [],
                               can_remove=False, form={"sections": [{"id": "question", "label": None, "fields": [],
                                                                     "card": c}], "focus": "question"}))
    contract, plan, summary = None, None, {"couplings": []}
    if session.resolved:
        with core.core_call():
            summary = model.summary(session)
            if study.goals:
                contract = model.contract(session)
            try:
                plan = model.compile_plan(session)
            except Exception:
                plan = None
    blocked = (contract or {}).get("can_run", {}).get("blocked_here") or []
    rows = solver_rows(session, blocked) if session.resolved else []
    if len(rows) == 1:
        rows[0]["points_to"] = points_to(session, rows[0])
        target = rows[0]["points_to"]
        rows[0]["points_to_text"] = (None if target is None else
                                     app("model.points_to.mesh") if target == "engine/meshfem" else
                                     app("model.points_to.stack") if target == "heat/stack_1d" else
                                     app("model.points_to.other"))
    if open_ and open_.get("row"):
        open_ = dict(open_, row=row_alias(session, open_["row"], rows))
    for r in rows:
        if _is_open(open_, r["id"]):
            r["form"] = solver_form(session, r, (open_ or {}).get("section"))
    edges = links(session, rows, summary, plan) if len(rows) >= 2 else []
    loops, chain = loops_and_chain(session, rows, edges) if edges else ([], None)
    extra = links_row(session, rows, edges, loops, open_)
    all_rows = rows + ([extra] if extra else [])
    needs = None
    if not session.resolved:
        needs = app("model.needs.resolve")
    elif pending:
        needs = app("model.needs.question")
    rigor_words = ("sizing", "design", "publication", "safety")
    rigor = {"id": "rigor", "value": study.rigor,
             "text": say("model.rigor.pill", rigor=word(app(f"model.rigor.{study.rigor}"))
                         if study.rigor in rigor_words else Word(study.rigor)),
             "choices": [{"id": k, "label": app(f"model.rigor.{k}")} for k in rigor_words],
             "writes": "study.rigor, then the resolver"}
    out_contract = None
    run = None
    the_verdict = None
    if contract is not None:
        the_verdict = verdict(session, contract, rows)
        if pending:
            # a question the model leaves open stops it too, said first
            the_verdict["reasons"].insert(0, {"solver": None, "text": app("model.needs.question")})
        from . import assistant
        marks = assistant.pending(session)
        if marks["waiting"]:
            # a value the person was asked for and has not given blocks the run
            waits = sorted(p for p, s in session.sources.items() if s == "waiting")
            the_verdict["reasons"].insert(0, {"solver": None, "kind": "waiting", "fields": waits,
                                              "text": app("assistant.verdict.waiting", count=len(waits))})
            the_verdict["can_run"] = False
            the_verdict["state"] = "waiting"
        the_verdict["proposals"] = {"count": marks["confirm"], "fields": marks["confirm_fields"],
                                    "groups": marks["groups"],
                                    "text": app("assistant.verdict.proposals", count=marks["confirm"])
                                    if marks["confirm"] else None}
        out_contract = {"answers": [answer_line(session, g) for g in study.goals],
                        "rests_on": rests_on(session, contract),
                        "will_not_say": will_not_say(session, contract, rows),
                        "missing": [m["text"] for m in contract["will_not_tell"]["missing"]],
                        "cost": contract["cost"]["line"],
                        "labels": {k: app(f"model.contract.{k}") for k in ("answers", "rests_on", "will_not_say",
                                                                          "cost")}}
        run = {"can_run": the_verdict["can_run"], "state": the_verdict["state"], **run_folder(session),
               "proposals": the_verdict["proposals"]["count"], "waiting": marks["waiting"]}
    return _card("model", all_rows, add=[
        {"id": "phenomenon", "label": app("model.add"), "asks": app("model.add.which_parts"), "available": True,
         "offered": phenomena_offered(session) if session.resolved else []},
        {"id": "solver", "label": app("model.connect"), "available": True, "offered": solvers_offered(session)}],
        complete=needs is None, needs=needs, open_=open_, rigor=rigor, pending=pending,
        solvers=[r["id"] for r in rows], links=edges, loops=loops, chain=chain, contract=out_contract,
        verdict=the_verdict, run=run, one_solver=len(rows) == 1, note=card_note(rows, loops))

