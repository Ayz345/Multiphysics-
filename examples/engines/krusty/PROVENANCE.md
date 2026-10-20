# KRUSTY, platen closed: where the model comes from

Stage 8, M2. The model in this folder is built untuned from three open papers, all in Nuclear Technology 206:sup1 (2020):

- D. I. Poston, M. A. Gibson, T. Godfroy and P. R. McClure, "KRUSTY Reactor Design", S13-S30, doi 10.1080/00295450.2020.1725382 ("design" below).
- D. I. Poston, M. A. Gibson, P. R. McClure and R. G. Sanchez, "Results of the KRUSTY Warm Critical Experiments", doi 10.1080/00295450.2020.1727287 ("warm").
- T. Grove et al., "Kilowatt Reactor Using Stirling TechnologY (KRUSTY) Cold Critical Measurements", S68-S77, doi 10.1080/00295450.2020.1712950 ("Grove").

A line number after "design" or "warm" is a line of the text the project extracted from that paper. The text stays outside this tree, and the paper's page carries the same words.

The four files `krusty_volumes.json`, `krusty_regions.json`, `krusty_bodies.json` and `krusty_record.json` are the stage's frozen h14 model, byte for byte. `krusty_record.json` holds every number the model uses under `numbers`, each with its source, and every assumption under `assumptions`, each with its value.

## The assumptions, by number

Each is given by its first clause. The record holds it whole.

1. the configuration
2. the radial reflector
3. the ring clamps' ID is the pipes' reach (the interference fit, design 932-934)
4. the Cu foils between the pipes and the fuel not modelled (no thickness stated; design 964-965)
5. the MLI as one homogenised layer of its Mo foils at their stated count and thickness, the quartz weave not modelled
6. BeO puzzle-piece gaps and thermocouple grooves not modelled (see 2)
7. fuel impurities
8. the fuel's central hole empty
9. the heat pipes straight from 7.62 cm below the fuel to the top of the plug shields, the 45-degree bends and the rest above not modelled
10. every body at 294 K, the library's own point (cold criticals: room temperature)
11. BeO with S(alpha,beta) (c_Be_in_BeO, c_O_in_BeO, our NJOY processing) - free gas is S1's other run
12. vacuum beyond the radial shield
13. the heat-pipe slots
14. cuts
15. U-Mo's thermal expansion (S4 only)
16. the radial shield's top 6.35 cm (the ring shield, design 1271-1274) above the shim's full height
17. the axial reflectors fill the can's ID (no MLI on their perimeter, design 1161-1163) and sit on the fuel's 4 MLI layers
18. the plug shields stacked on the upper reflector at the can's ID (design 1275-1280), the B4C plug's step to a larger radius and the vacuum flange not modelled
19. Haynes 230 at H-3135F's nominal composition, its maxima (Fe 3, Co 5, Nb 0.5, Ti 0.1, B 0.015) taken as values and Ni as the balance

## What the stage found beside them

Each is a line of Grove (page and line of the extracted text) or of the stage's M2 record, against the model here. None changed this model; each says how far it reaches.

- The shim pan's place (assumption 1). No document places it. Against Grove's Table II rows 1, 2 and 40 the model was run with the pan at the twelve-inch mark and on the platen, neither chosen by its k. At the twelve-inch mark our model's bias against the three measurements is +27.4 +/- 3.6, +26.3 +/- 3.4 and -21.1 +/- 3.3 cents (+0.0019, +0.0018, -0.0014 in k), each beyond the sealed 2u band, with the measured reflector slope reproduced (0.26 u); on the platen the bias is +152, +174 and +12 cents and the slope is missed (4.7 u). The bias changes sign between the two-inch and one-inch shim rows, about 48 cents at the twelve-inch mark (M2 record, S2b).
- The clamps' bore (assumption 3) is the pipes' reach as written, rounded up at 1e-6 cm, so no clamp touches a pipe by rounding (M2 record, M2-6 (h)).
- The B4C rod is "enriched to 90% in 10B", in discs of 3.81 cm diameter (Grove S69, lines 116-118). The stage's bound of assumption 8 used 96 % at a 1.9 cm radius, after the design paper. The difference is said, not re-run.
- The fuel is "~17.4 g/cm3 at room temperature" (Grove S69, line 104) against the design's 17.34 here. At 17.40 with the mass kept the model moves -6.0 +/- 4.7 cents, below the sigma of that count (M2 record, S3b).
- The sodium "varied between 0.015 and 0.055 L" per pipe (Grove S70, lines 169-170) against the design's 15 g here. At 0.055 L as one pool the model moves +23.9 +/- 4.7 cents. That bounds the one-pool convention, not the experiment's sodium (M2 record, S3b).
- The radial rings: the inner set has a 25.37 cm OD and the outer a 25.4 cm ID (Grove S70, lines 159-161), a 0.015 cm radial gap. This model has one solid ring set from 14.5 to 38.1 cm and no gap.
- The axial BeO reflectors are 12.65 cm in diameter (Grove S70, line 153). Here they fill the can's ID, 12.69 cm (assumption 17).
- The AmBe source holder (Grove S70, lines 140-141) is not modelled.
- The heat pipes stay where they are when the fuel expands (S4's assumption). At 1093 K, moving them out with the fuel's radial growth changes the feedback by -14.0 +/- 4.4 cents, over the threshold sealed for it, so a rule that the pipes follow the fuel is a later piece (M2 record, S4).
- The feedback of the free run, route (C) (stage 8, M3-2): reactivity_feedback.json holds the four sensitivities OpenMC computed on h14 - per centimetre of the fuel's followed rmax, rmin and half_z and per kelvin of its temperature, each with its sigma - with the start state that is its zero and the range it was computed on, written by m3/m3_2/write_feedback.py from the verified M3-2 (C) record (Gate, 20 Oct 01:55), every source by path and sha256 inside it; reactivity_feedback_record.txt is that record's result, byte for byte (m3/m3_2c/m3_2c_result.txt, sha256 ee05ac5d30fbdff30a540f179e9aaa86ce0901cdcb50a6bc5a554b32a5aab8d1).
