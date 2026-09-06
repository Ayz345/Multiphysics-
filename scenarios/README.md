# Twenty systems

Each file here is one real system posed to the app end to end: a geometry
filled with matter, a question worth asking about it, the domains that answer
it, and the scenario's own opinion of whether the answer is believable.

```
python scenarios/run_all.py            all twenty
python scenarios/run_all.py 1 9 17     just those
python scenarios/s11_heart.py          one, with its full output
```

Twenty scenarios, 131 checks, about twenty minutes for the set.

They are not tests. A test says pass or fail; these print numbers a person has
to look at. What is checked automatically is weaker and more useful — that the
model ran, that the answer moved the way physics says it should, and that
nothing came back as a silent zero or a NaN.

Every one of them ends by saying what it cannot tell you.

| | System | What makes it a system problem |
|---|---|---|
| 1 | Molten salt reactor on load-follow | the load is driven, the power follows by feedback alone |
| 2 | Fusion divertor and blanket | heat flux, dpa, helium and tritium in one stack |
| 3 | Repository, 100 000 years | the canister corrodes fastest when the decay heat is highest |
| 4 | Proton therapy, two fractionations | the same 60 Gy is a different dose to different tissue |
| 5 | Dry cask, 100 years | nobody is doing anything to it, and it is hottest on day one |
| 6 | Battery pack runaway | whether it propagates is a property of the pack, not the cell |
| 7 | Solid-state cell | which branch controls the deposit decides whether it dendrites |
| 8 | Electrolyser, ten years | hydrogen per stack against how long the stack lasts |
| 9 | Offshore wind farm | the wake costs energy and adds load, and the worst machine is the second |
| 10 | Gas turbine hot section | four mechanisms, one firing temperature |
| 11 | Heart with a drug in it | binding constant → channel → cell → wave, four scales deep |
| 12 | Hip implant, fifteen years | which mechanism is in charge depends on the boundary condition |
| 13 | Fed-batch bioreactor | the cooling peak lasts an hour in a run that lasts a day |
| 14 | Laser powder bed fusion | powder to fatigue life without a handoff |
| 15 | Advanced-node chip | wear-out and soft errors pull opposite ways |
| 16 | Quantum processor | a cosmic ray, and why the errors are correlated |
| 17 | Pressure vessel | the flaw barely grows; the steel is what changes |
| 18 | Reentry heat shield | it survives by leaving, and the leaving blocks the heating |
| 19 | Satellite, eight years | three mechanisms, three clocks, one ends the mission |
| 20 | Electric vehicle after a crash | the impact is not the problem; the next hour is |

## What they are also for

They are the working documentation of how to drive the app from Python.
`common.py` holds the scaffolding — geometry helpers, a study builder and a
`Check` class — so each file reads as the system it describes rather than as
configuration.

And they are where new physics gets caught. Nearly every defect fixed while the
mechanics, matter, fluids, electrical and biology modules were being written
was found by one of these refusing to produce a sensible number: a port that
came back NaN, a reactant read from the wrong body, an ablator reading back its
own heat sink, a wrapped block reporting percent into a fraction, a pulse
narrower than the solver's step.

The checks are worth reading with that in mind. A good number of them started
out asserting something the model then disagreed with — and in most of those
cases the model was right and the assumption was not. Where that happened the
check now states what actually holds, and the file says so:

- a well-fixed hip stem is not fatigue-limited at any sensible section (12)
- residual stress in a printed part does not depend on laser power (14)
- printed titanium forms no equilibrium phase, because there is no time (14)
- forty years of pressure cycling moves a vessel flaw by 0.02 mm (17)
- a quasiparticle burst forgets how big it was within ten milliseconds (16)
- the second turbine in a row is the worst-loaded, not the last (9)
