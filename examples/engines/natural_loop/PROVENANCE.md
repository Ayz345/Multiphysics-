# The natural-circulation loop's FMUs - where they come from (stage 7b, M3)

The loop is a Modelica.Fluid model: `NaturalLoop.mo` in this folder **only connects library components** - four
`Modelica.Fluid.Pipes.DynamicPipe`, the library's own `WallFriction.Laminar` chosen through its
`PartialGenericPipeFlow`, a `Modelica.Media.Incompressible.TableBased` liquid whose density is exactly linear in
temperature (`LinearWater`: a linear fit, **not water**), `Modelica.Thermal` heat flows and conductors, a
`Boundary_pT` as the pressure reference. Every equation is the library's (Gate's condition C7). Ours: the
connections, the parameters, the heater's power as an input (`Q_heat`, W) and seven outputs with their units
(`m_flow` kg/s, `T_hot` K, `T_cold` K, `Q_in` W, `Q_out` W, `U` J, `H_ref` W).

| file | model | exported by | options | bytes | sha256 |
|---|---|---|---|---|---|
| natural_loop.fmu | NaturalLoop.Loop | OpenModelica v1.27.1 (64-bit), Modelica Standard Library 4.1.0 | `buildModelFMU(NaturalLoop.Loop, version = "2.0", fmuType = "me", fileNamePrefix = "natural_loop", platforms = {"static"})` | 2,532,190 | 0968f86efa4986827d3c75a4e5aa1b3decb900dff036c05f14d128c5fcb6bf5d |
| natural_loop_water.fmu | NaturalLoop.LoopWater | the same | the same, `fileNamePrefix = "natural_loop_water"` | 3,013,849 | f2cd9c2774ae04044d6a11a4426b38df8ddbd1e0c9821bf84e5df049a64ae8cf |

Exported on Windows, 16 October 2026, FMI 2.0 Model Exchange, binaries for 64-bit Windows linked statically.
**A re-export is not byte-identical** (the tool stamps a date and a GUID), so an FMU's identity is its sha256 above;
`make_studies.py` re-makes the study JSON byte-identically, not the FMU.

**Steady mass dynamics** (`system.massDynamics = SteadyState`, declared in the .mo). Chosen by measurement: with the
library's default mass dynamics, the FMU's derivative solved a torn nonlinear system of 120 unknowns in der(T) - the
density's dependence on temperature coupling mass and energy - from its last solution, and after a detour it missed
the flow by 1e-3 relative (stage7b_measurements/m3/P4; that first export is kept as tests/fmu/history_me.fmu, where it
is the FMU the history refusal is tested on). Steady mass removes the mass-storage transient of thermal expansion; the
steady state is the same. It is the model's choice, never set by the app for a person's FMU.

**The IF97 water case** (`LoopWater`, Gate's ruling 19): the same loop with `Modelica.Media.Water.StandardWater`. The
library refuses steady mass with dynamic energy for a medium that is not single-state ("Bad combination of dynamics
options and Medium not conserving mass if fluidVolumes are fixed", Modelica.Fluid.Interfaces, at translation), so it
keeps its mass dynamics - and exported so it has 41 event indicators and 218 discrete variables (the medium's phase
variables). **The app refuses it by name** ("has events this importer does not handle"; the block handles no events,
whatever an FMU declares - review 29); it is kept here as that
refusal's evidence, and its comparison against CoolProp does not run.

What the loop is checked against: tests/check_natural_loop.py (closed form (B) of the library's own laws at the
model's own discretization, stage7b_measurements/m3/P6_closed_form.md).
