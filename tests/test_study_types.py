"""A study is a tree of runs, not one run.

Each kind asks a different question of the same model. This exercises the ones
whose answer can be checked by eye: a map should span a range, a sensitivity
should rank the input that matters first, an uncertainty should produce a
spread, a design point should land on its limit, and a screen should notice
which phenomenon is carrying the answer.
"""
import g4gen, g4regions, g4molecule, g4study, g4studytypes, g4catalog


def base_study(t_end=600.0):
    cfg = g4gen.default_config()
    cfg["volumes"] = [{"name": "Core", "shape": "box",
                       "params": {"half_x": 5.0, "half_y": 5.0, "half_z": 5.0},
                       "unit": "cm", "material": "G4_WATER", "mother": "World",
                       "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "cm",
                       "color": "0.2 0.5 1 0.5", "sensitive": True}]
    spec = g4regions.SystemSpec.from_config(cfg)
    spec.regions["Core"].mixture = g4molecule.material("Light water").mixture()

    study = g4study.Study("Study types")
    study.schedule.update({"t_end": t_end, "dt": 60.0, "integrator": "ros2"})
    study.goals.append(g4study.Goal(ask="How hot does the core get?",
                                    quantity="temperature", where=["Core"],
                                    id="g1"))
    study.domains.append(g4study.Domain(capability="heat", method="lumped",
                                        where=["Core"], why="goal g1"))
    study.loads.append(g4study.Applied(load="heat_load", value=2000.0))
    return study, spec


def show(name, result):
    print("== %s ==" % name)
    for line in result.describe():
        print("   " + line)
    print("   %d runs\n" % len(result.runs))


# ---------------------------------------------------------------------------
study, spec = base_study()
study.study_type = "map"
study.vary.append(g4study.Vary(target="loads.heat_load", kind="range",
                               low=500.0, high=4000.0, steps=5))
show("map, five heating powers", g4studytypes.run_study(study, spec))

# ---------------------------------------------------------------------------
study, spec = base_study()
study.study_type = "sensitivity"
study.vary.append(g4study.Vary(target="loads.heat_load", kind="range",
                               low=1000.0, high=4000.0))
study.vary.append(g4study.Vary(target="schedule.t_end", kind="range",
                               low=600.0, high=700.0))
show("sensitivity, which input moves the answer",
     g4studytypes.run_study(study, spec))

# ---------------------------------------------------------------------------
study, spec = base_study()
study.study_type = "uncertainty"
study.samples = 24
study.vary.append(g4study.Vary(target="loads.heat_load", kind="normal",
                               mean=2000.0, sd=300.0))
show("uncertainty, 24 samples of an uncertain heater",
     g4studytypes.run_study(study, spec))

# ---------------------------------------------------------------------------
study, spec = base_study()
study.study_type = "design_point"
study.goals[0].against = "melt_generic"       # temperature must stay below
study.vary.append(g4study.Vary(target="loads.heat_load", kind="range",
                               low=500.0, high=20000.0))
show("design point, what power reaches the limit",
     g4studytypes.run_study(study, spec))

# ---------------------------------------------------------------------------
study, spec = base_study()
study.study_type = "event"
study.goals[0].against = "melt_generic"
show("event, when does it cross", g4studytypes.run_study(study, spec))

# ---------------------------------------------------------------------------
study, spec = base_study()
study.study_type = "bound"
study.vary.append(g4study.Vary(target="loads.heat_load", kind="range",
                               low=500.0, high=4000.0))
show("bound, the corners", g4studytypes.run_study(study, spec))

# ---------------------------------------------------------------------------
study, spec = base_study()
study.study_type = "compare"
study.vary.append(g4study.Vary(target="loads.heat_load", kind="range",
                               low=1000.0, high=3000.0))
show("compare, A against B", g4studytypes.run_study(study, spec))

# ---------------------------------------------------------------------------
study, spec = base_study()
study.study_type = "steady_state"
show("steady state, where it settles", g4studytypes.run_study(study, spec))

print("study types with an executor: %d of %d"
      % (len([s for s in g4catalog.STUDY_TYPES if s.implemented]),
         len(g4catalog.STUDY_TYPES)))
