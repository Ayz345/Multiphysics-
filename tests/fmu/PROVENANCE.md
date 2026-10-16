# FMUs made for one refusal each (stage 7b, M3; tests/test_fmu.py)

All exported by OpenModelica v1.27.1 (64-bit) with the Modelica Standard Library 4.1.0, FMI 2.0, `platforms =
{"static"}`, on Windows, 15-16 October 2026. A re-export is not byte-identical; each FMU's identity is its sha256.

| file | source | kind | bytes | sha256 | refused because |
|---|---|---|---|---|---|
| trip_heater_me.fmu | TripHeater.mo (`TripHeater`) | Model Exchange | 1,089,981 | fd01623a001fddbfc4d15849377ecc3dadea333c9d8ec068b20f2555a9f803b0 | 1 event indicator and 2 discrete variables (the library's Hysteresis): it has events, which the block does not handle. The test also makes a copy declaring `canGetAndSetFMUstate="true"`, nothing else changed (review 29, AG1), refused in the same words |
| time_step_heater_me.fmu | TimeStepHeater.mo (`TimeStepHeater`, the Reviewer's model from review 29, byte-identical; exported here 16 October) | Model Exchange | 1,085,548 | b8f32ef35d60918f9e40c9177b30c2204d6d9bb8447b70b59f338032ea410616 | 1 event indicator and 0 discrete variables: OpenModelica makes the library's Step at 100 s an event indicator |
| trip_heater_cs.fmu | TripHeater.mo (`TripHeater`) | Co-Simulation | 1,091,306 | 25d634426899c9fb86c8d35915b6a5516a45b39b58fc818226ed1afddf9d762d | a co-simulation FMU without get/set FMU state |
| history_me.fmu | NaturalLoopHistory.mo (`NaturalLoop.Loop`, the loop's first version: default mass dynamics, its heater a parameter) | Model Exchange | 2,549,777 | 40566cd828bcef95eca6990f1cacf033725608fa62bce8531bf651a719260dcd | its derivative depends on its history (5.9e-2 of its largest after the admission detour) |

TripHeater.mo only connects library components (a HeatCapacitor, a ThermalConductor, a FixedTemperature, a
PrescribedHeatFlow driven by the library's Hysteresis on a TemperatureSensor). FMPy's own event iteration lands its
switches within 6.3e-6 s of their closed form (stage7b_measurements/m3/P5), which is not what is refused: the
block handles no events, whatever the FMU declares - nothing in it locates a crossing, iterates discrete states after
initialisation or sets them back after a rejected step, so the heater would never trip (review 29: 342.2 K at 400 s
where the model holds 303-313 K). Event handling is a build of its own with its own sealed check, not in 7b.

A time event scheduled at initialisation (nextEventTime) is refused too. No export here reaches that branch alone -
OpenModelica 1.27.1 makes TimeStepHeater's Step an event indicator - so test_fmu tests it with FMPy's event iteration
answered in its place. FMI 2.0's model description declares no time events of its own.
