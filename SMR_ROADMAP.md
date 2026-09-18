# Roadmap for Specialization in SMR Analysis

**Date:** 17 September 2026. **Status:** Future development plan; no stage is complete.

This plan starts after Stage 0–10 of the [current ROADMAP.md](ROADMAP.md). It extends the multiphysics infrastructure into an analysis environment for specific engineering questions about a selected small modular reactor (SMR) concept, with explicit applicability limits and supporting evidence. It does not promise coverage of every SMR technology or regulatory acceptance.

The reactor technology, jurisdiction, analysis question and significance of the decision have not yet been selected. No particular reactor technology or binding national framework is assumed. These choices are deliverables of Stage 11. The initial product target is a limited assessment of coupled thermal/mechanical behaviour of a component or subsystem during normal operation; update the capability matrix if the selected question requires other physics.

The main roadmap now includes Stage 10, blast-induced structural fragmentation. Its completion is part of the requested project sequence, but its physics and validation evidence are not automatically prerequisites or evidence for every SMR analysis. Reuse depends on the selected application.

**Success measure:** A traceable, reproducible result supported by experimental evidence, with uncertainty small enough to inform its intended decision. The number of physics labels or size of the state vector is not the acceptance measure.

## 1. Keep the claims separate

| Claim | Required evidence | What it does not establish on its own |
|---|---|---|
| Code verification | Analytical/manufactured solutions, mathematical properties and independent tests | That the physical model represents reality |
| Solution verification | Mesh, time-step, iteration, coupling and sampling assessment for this calculation | Experimental validity |
| Experimental validation | Comparisons with relevant experiments, accounting for measurement and input uncertainties | Accuracy outside the assessed experimental range |
| Fitness for the intended use | Review of the evidence for the selected question, quantities of interest and applicability range | Automatic licensing or regulatory approval |
| Software quality assurance | Control of requirements, design, reviews, versions, changes and records | Physical correctness of the equations |

These distinctions follow ASME VVUQ terminology; the stages below are this project's implementation proposal. [ASME VVUQ resources](https://www.asme.org/codes-standards/publications-information/verification-validation-uncertainty)

## 2. Applicability of standards and guidance

Official publication pages were checked on 17 September 2026. This is neither a compliance certificate nor an exhaustive regulatory inventory. A clause-by-clause assessment of the full standards has not been performed; Stage 12 must complete that work, particularly for the paid ASME texts. The publisher's latest edition may differ from the edition accepted by a regulator.

| Reference | Role in this plan | Applicability limit |
|---|---|---|
| IAEA GSR Part 4 (Rev. 1) | Overall safety-assessment scope and graded approach | Not a software test standard; the application supports only part of a facility assessment |
| IAEA SSG-2 (Rev. 1) | Code selection, verification, validation and input qualification in deterministic analysis | Assess applicability to the selected technology and analysis |
| IAEA GSR Part 2 | Responsibilities, competence, records and management systems | Requires organizational processes; automation alone is insufficient |
| NRC RG 1.203, Rev. 0 | Development and assessment of transient/accident evaluation models | US guidance; not automatically binding in other jurisdictions |
| ASME V&V 10–2019 | Computational solid mechanics verification and validation | Distinct from compliance with structural design codes |
| ASME V&V 20–2009 | Fluid dynamics and heat-transfer verification and validation | Does not cover all neutronics or reactor physics |
| ASME VVUQ 30.1–2024 | Scaling from experiments to nuclear system responses | Does not automatically justify full-scale extrapolation |
| ASME NQA-1; publisher lists the 2024 edition | A nuclear quality-assurance framework to evaluate, including software | Select applicable edition and requirements; no NQA-1 compliance claim is made here |

Official references: [GSR Part 4 (Rev. 1)](https://nucleus-apps.iaea.org/nss-oui/Content/Index?CollectionId=m_0d27280c-1967-4e9c-aa22-4394ea3acb5b&type=PublishedCollection), [SSG-2 (Rev. 1)](https://nucleus-apps.iaea.org/nss-oui/Content/Index?CollectionId=m_92ded87f-a856-4f3b-a20c-badd479adff8&type=PublishedCollection), [GSR Part 2](https://gnssn.iaea.org/main/SLS/References/GSR-Part%202%20Leadership%20and%20Management%20for%20Safety.pdf), [NRC RG 1.203 publication record](https://www.nrc.gov/reading-rm/doc-collections/reg-guides/power-reactors/rg/division-1/division-1-201), [ASME VVUQ publications](https://www.asme.org/codes-standards/publications-information/verification-validation-uncertainty), [ASME NQA-1 publication page](https://www.asme.org/codes-standards/find-codes-standards/quality-assurance-requirements-for-nuclear-facility-applications/2017/pdf).

Although the NQA-1 URL contains 2017, the inspected product page displayed the 2024 edition. Record the edition actually obtained and adopted at project initiation. ASME's certification programme concerns an organization's quality-assurance programme; it is not a certificate of accuracy for a simulation result. [ASME certification scope](https://www.asme.org/certification-accreditation/nuclear-quality-assurance-nqa1-certification)

Once a jurisdiction is selected, review its competent authority, regulations and accepted editions separately. If Türkiye is selected, make that assessment against the NDK framework; language or local time zone does not select a jurisdiction. Add pressure-equipment, structural acceptance and material design rules where the intended use requires them. Calculating a stress field does not establish compliance with those rules.

## 3. Development rules that remain in force

1. PDE solutions remain with established or adopted specialist solvers. Add an integration only for an identified need with a verification and validation route.
2. Every result carries its intended use, applicability range, software/data versions and evidence identifiers. There is no global “SMR validated” label.
3. Existing `Estimate.qualified()` or regression success does not become SMR fitness-for-use approval. Keep the new assessment separate.
4. If a required solver or experimental dataset is unavailable, the assessment is `blocked/not-assessed`. A missing test is not a release pass.
5. Do not change tolerances after seeing results merely to achieve a pass. Record the justification, impact and reassessment for any change.
6. Separate calibration data from independent evaluation data. If limited data must be reused, reduce the claim of independent validation accordingly.
7. A solver's reputation does not verify its integration. Test file conversion, units, material transfer, restart and coupling separately.
8. Use explicit contracts for conflicting constraints at shared nodes, field reductions and field-transfer paths.
9. Do not silently extrapolate outside model or correlation validity ranges. Mark exploratory calculations where allowed; do not grant fitness for use.
10. A test runner or language model cannot close a gate requiring human review. Independent review is not a second automated execution of the same implementation.

## 4. Stages and dependencies

Every stage is **planned**. Estimate effort once technology, data access and staffing are known. Numbering continues from Stage 10 of the main roadmap.

| Stage | Deliverable | Prerequisite |
|---|---|---|
| 11 | Intended use, technology and physics capability matrix | Entry review of main Stage 0–10 |
| 12 | Quality plan and standards applicability register | 11 |
| 13 | Data, model and run traceability | 12 |
| 14 | Code and solution verification infrastructure | 13 |
| 15 | Experimental assessment of selected individual physics models | 14 |
| 16 | Coupled component/subsystem reference study | All required Stage 15 model gates |
| 17 | Selected system behaviour and transient scope | 16 |
| 18 | Combined uncertainty and applicability assessment | Targeted Stage 16/17 scope |
| 19 | Independent reproduction and scoped release | 18 |

Uncertainty assessment and experimental planning start in Stage 11, not Stage 18. Stage 18 combines the accumulated evidence at the decision level. Any stage introducing new physics returns to the Stage 14–15 verification and validation cycle.

### Stage 11 — Define the intended use and evidence needs

**Work:** Select one technology, one initial engineering question, quantities of interest and an application range. Normal-operation/component scope is the starting recommendation; record the selection rationale. With domain specialists, prepare a PIRT-style table identifying and ranking important phenomena and knowledge gaps. Evaluate model coverage and experimental access together.

**Entry review:** Inspect execution records rather than completion labels for main Stage 0–10. Require the relevant CAD-to-study 3-D workflow, explicit field transfers, flagship coupling and experimental comparison. Reassess open correctness defects, including findings from the Stage 5 review; do not assume historical reports remain current. A defect affecting the intended workflow prevents entry approval. Stage 10 fragmentation evidence transfers only when its conditions and outputs match the SMR question.

**Deliverables:** Intended-use statement; physics–output–model–evidence matrix; excluded phenomena; data-access register; specialist review record.

**Done when:** Every critical output has an identified model, required physics, an acceptance-criteria owner and a suitable experimental candidate. A critical model/data gap results in narrowed scope or an explicitly blocked gate. The assessment plan is versioned before results are examined.

### Stage 12 — Integrate quality assurance into development

**Work:** Establish the chain from requirement to design, implementation, test, evidence and review. Obtain the full standards and identify applicable editions and clauses. Define developer, physics owner, independent reviewer and release authority roles. Where legacy code lacks adequate historical evidence, record gaps and perform retrospective assessment.

**Deliverables:** Software quality plan; standards applicability matrix; defect/corrective-action process; change-impact analysis; third-party software acceptance and version control; records-retention plan.

**Done when:** Each applicable requirement has assigned evidence and an owner. A clause whose full text has not been reviewed is not marked compliant. Demonstrate impact analysis, independent review and record retrieval on a representative change. If the required specialist is unavailable, the human-review gate waits; unrelated infrastructure work can continue.

### Stage 13 — Establish reliable material, model and run identity

**Work:** Record source, edition, units, applicable conditions, uncertainty and correlations for each material/data entry. Where used, pin the nuclear data library and processing version. Make defaults and user overrides visible in reports.

**Deliverables:** A run manifest containing the study, geometry/mesh identities, boundary conditions, physics options, solver/adapter versions, dependencies, data hashes, tolerances, random seeds, environment and raw-output locations. Track checkpoints and accepted time steps.

**Done when:** A saved study can be reconstructed in a clean environment. Deliberate unit errors, missing data, out-of-range properties and stale caches are detected. Changes to data or solvers mark affected evidence as requiring reassessment. Hashes establish identity, not correctness.

### Stage 14 — Establish numerical verification gates

**Work:** Extend existing `g4qualify`, regression and real-solver tiers. Test analytical/manufactured solutions, flux/reaction recovery, constant and varying field transfers, restart/rollback, units and coordinate transformations. Check local fluxes and spatial distributions alongside global balances.

**Solution verification:** Start with at least three resolution levels for suitable deterministic problems; this is a project starting rule, not a universal standards requirement. Separate spatial, temporal, coupling and solver-tolerance effects before examining their combined influence. Richardson/GCI results are not qualification evidence without demonstrated asymptotic behaviour. Document suitable alternatives for singularities, oscillatory convergence or noise.

**Stochastic solutions:** Where relevant, report Monte Carlo sampling error, correlations and convergence diagnostics separately. One seed or a small difference is insufficient evidence; do not fit a deterministic convergence order to sampling noise.

**Done when:** Numerical error budgets for critical outputs are defined and met. Negative tests for incorrect units/normals, failed restart, non-convergent coupling and missing required solvers fail the release assessment. Measurements, assumptions and unassessed contributions remain distinguishable.

### Stage 15 — Assess each required specialist model

**Work:** Evaluate existing integrations against the Stage 11 matrix; add specialist models/solvers where gaps require them. Do not preselect an entire solver stack. Compare licensing, access, maintenance, data requirements, restart and field-transfer capabilities in the selection record.

| Model group | Scope question to resolve |
|---|---|
| Neutronics, where needed | Do experiments and data cover the chosen outputs/conditions? Are transport, time dependence and isotopic evolution being incorrectly treated as evidence for one another? |
| Heat transfer/thermal-hydraulics | Is local-flow, channel or system resolution required? Are correlations used within their assessed ranges? |
| Thermomechanics/fuel behaviour | What lies beyond a general stress solution? Do fuel-performance claims require separate models and evidence? |
| Chemistry/material evolution, where needed | Does the effect matter to the target output, and can it be assessed experimentally? |

**Deliverables:** For each required model, document theory, assumptions, integration verification, experimental comparisons, discrepancies/uncertainty and applicability limits. Begin with separate-effects experiments; do not infer whole-reactor qualification.

**Done when:** Critical models meet predefined criteria within the selected scope and have review records. Agreement between codes is supporting evidence only. Without experiments, a model remains experimentally unvalidated and the supported scope is restricted accordingly.

### Stage 16 — Demonstrate a coupled component or subsystem end to end

**Work:** Apply the main Stage 8 architecture to the selected intended use. Keep the first reference study's scope fixed. Implement two-way feedback where the question requires it; justify the neglected feedback if selecting a one-way approximation.

**Deliverables:** A study that runs through save/open/run; fields; local and global conservation accounting; coupling residual histories; accepted/rejected step records; solution-verification and experimental-assessment reports.

**Done when:** Assess the coupled solution itself in addition to its individual models. Mesh-transfer, time-step and coupling-tolerance changes remain within accepted budgets. Measure the effect of freezing feedback; do not imply absent feedback is implemented. Insufficient coupled experimental data remains an explicit evidence gap.

### Stage 17 — Extend deliberately to systems and selected transients

**Work:** Connect subsystems only where the intended use requires them, adding control/boundary-condition logic and an appropriate system-scale solver where necessary. Establish steady behaviour before selected normal operating changes. Success in local CFD is not evidence for system response.

**Deliverables:** Scenario coverage matrix; Stage 14–15 evidence for new physics; integral-effects experimental comparisons; similarity, scaling and missing-phenomena assessment between the experiment and intended application.

**Done when:** Assess critical transient outputs and time histories, not only final values. Record missing phenomena and scaling distortions as applicability limits. This stage does not automatically open accident or severe-accident scope; that requires a separate scope decision beginning at Stage 11.

### Stage 18 — Combine uncertainty and applicability at the decision level

**Work:** Assess discretization, iteration/coupling, sampling, input, experimental, model-form and scaling contributions accumulated in earlier stages. Avoid double counting; do not combine contributions by root-sum-square without justifying independence. Unknown contributions are not zero.

**Deliverables:** Output-specific uncertainty budgets, sensitivities, correlation assumptions, calibration/independent-evaluation separation, applicability ranges and decision implications. Select statistical confidence/coverage targets for the intended use; do not impose an automatic universal “95/95” rule.

**Done when:** Demonstrate decision stability as sampling effort and numerical settings are tightened. If uncertainty prevents the required distinction, the assessment is insufficient for the decision. Obtain more data, narrow the application range or improve the model. Falling inside a broad experimental uncertainty interval is not sufficient on its own.

### Stage 19 — Independently reproduce and release a defined scope

**Work:** A competent reviewer who did not set up the calculation reproduces it from the delivery package in a clean environment. Review requirement–evidence traceability, data-use rights, open defects and user-facing claims.

**Deliverables:** Release manifest; installation/user guidance; verification/validation reports; applicability limits; review records; known issues; update and reassessment rules.

**Done when:** No required test is skipped, no unresolved critical correctness defect affects the scope, and independent reproduction criteria are met. Use platform-appropriate tolerances for deterministic results and predefined statistical criteria for stochastic results. Release only the documented applicability range.

**Outcome:** An engineering release assessed for specific SMR analyses. If licensing use is intended, establish a separate programme for regulator engagement, accepted methods/editions and additional processes. Stage 19 is not regulatory approval.

## 5. Experimental and benchmark selection strategy

Select evidence by its relevance to target outputs and important phenomena, not simply availability. Record experiment identifier, edition, measured quantity, measurement location/time, inputs, uncertainty, correlations, scale and data-use rights.

| Evidence need | Source family to investigate | Limitation |
|---|---|---|
| Reactor physics | NEA IRPhE; ICSBEP for appropriate questions | A single critical experiment does not validate coupled thermal or transient behaviour |
| Fuel behaviour | NEA IFPE or suitable IAEA fuel-performance programmes | Demonstrate relevance of fuel/material and conditions |
| Thermal-hydraulics | NEA TIETHYS and relevant separate/integral-effects experiments | Assess access and full-scale applicability separately |
| Irradiation/shielding, if in scope | NEA SINBAD | Does not replace evidence for other physics |
| Material properties | Property data with known provenance and measurement uncertainty | Property assessment is not whole-system validation |

NEA identifies these data families in its resources. [NEA benchmarks and databases](https://cms.oecd-nea.org/jcms/pl_25490/benchmarks-and-databases-for-data-and-code-validation), [NEA 2024 annual report](https://www.oecd-nea.org/upload/docs/application/pdf/2025-12/nea_annual_report_2024.pdf)

Do not assume all data are openly accessible. For example, IRPhE uses an authorized request process renewed by edition. An inaccessible dataset is planned evidence, not obtained evidence; do not place data in the repository without redistribution permission. [IRPhE access](https://www.oecd-nea.org/jcms/pl_20279/irphe-handbook), [IRPhE restrictions](https://oecd-nea.org/jcms/pl_48721/irphe-handbook-restrictions-and-disclaimer)

## 6. Acceptance criteria and result states

Create an acceptance record for each critical output before examining results:

| Field | Required content |
|---|---|
| Identity | Requirement, intended use, quantity of interest and model version |
| Comparison | Reference data, units, spatial/temporal sampling and observation operator |
| Numerical budget | Mesh, time, iteration, transfer and applicable sampling targets |
| Validation | Discrepancy metric, uncertainty method and decision rule |
| Applicability | Condition range, physical regime and scaling rationale |
| Traceability | Source/edition/clause or project rationale, owner, reviewer and date |

There is no universal “less than 1% error means pass” threshold. Do not attribute a value to a standard or regulator without a source. Identify project-defined thresholds as such. Use justified absolute tolerances/scales near zero; relative error alone is insufficient.

Keep at least these separate result fields: `execution`, `code_verification`, `solution_verification`, `validation`, `applicability`, `independent_review`. Each can be `pass`, `fail`, `not-assessed`, `blocked` or justified `not-applicable`. This is a proposed schema, not an existing API.

Reports explain whether execution completed, numerical convergence was demonstrated, experimental assessment covers the result, the calculation lies inside its applicability range, and review is complete. A successful process exit answers only the first question.

## 7. Repository structure and execution strategy

Reuse `g4qualify.py`, `g4studytypes.py`, `g4engine.py`, `g4mapping.py`, `g4props.py` and `tests/run_all.py`/`tests/run_engines.py`. Keep SMR-specific assumptions in study definitions, model/data records and adapters rather than distributing them throughout the common core.

Proposed structure to establish in Stage 12–13:

```text
smr/
  scope/                 intended use and physics capability matrix
  requirements/          requirements and standards applicability
  models/                model contracts and applicability ranges
  data/                  data manifests; permitted data only
  studies/               versioned study definitions
  evidence/              benchmark definitions and evidence indexes
  reviews/               reviews and change-impact records
tests/smr/               automated verification and negative tests
tools/run_smr_assurance.py  proposed evidence runner
```

These paths and commands are **planned, unimplemented deliverables**. They must not be presented as current features.

```text
python tools/run_smr_assurance.py --scope <id> --tier quick
python tools/run_smr_assurance.py --scope <id> --tier solvers
python tools/run_smr_assurance.py --scope <id> --tier validation
python tools/run_smr_assurance.py --scope <id> --tier release
```

The quick tier supports development feedback. The solver tier exercises real adapters in versioned environments. The validation tier produces experimental comparisons and metrics. The release tier checks evidence currency, mandatory test execution and human review records; it cannot independently grant physical or regulatory approval.

Use immutable archives and content identifiers for raw runs and large datasets; keep manifests/indexes in Git where appropriate. Respect licensed data and solver distribution terms.

## 8. Reassessment and expansion

When a solver, adapter, data library, material correlation, mesh/mapping method, integrator, coupling or report calculation changes, impact analysis identifies affected evidence. Repeat the relevant numerical and experimental assessments. A text-only change need not rerun every physics calculation; retain the classification rationale.

A new reactor technology, physical regime or decision purpose does not inherit all earlier evidence automatically. Reopen the Stage 11 matrix and justify what transfers. A correctness defect discovered after release must be traced to affected studies; their qualification status can be withdrawn.

The first release is complete when every critical output in the selected scope has current evidence, adequate uncertainty assessment, explicit applicability limits and independent reproduction. Catalogue size or the count of supported reactor types does not replace these gates.
