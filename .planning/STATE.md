# Project State: P-Senti

## Current Status
- **Active Milestone:** v1.0 — Full-Stack Maritime Surveillance & Ocean Intelligence System
- **Completed Phases:** 4 / 8
- **Active Phase:** Phase 4: AIS Correlation Engine (Completed -> Ready for Phase 5)
- **Phase Status:** Plan 04-03 Executed and Verified (27 unit tests + 6 e2e integration tests, 218 total unit tests, 12 integration tests, 230 total test suite passing)
- **Remaining Development Budget:** ~4.8 hours preserved
- **Last Updated:** 2026-11-04

## Phase 4 Execution Summary
- [x] 04-01: AIS Ingestion Validation, Temporal Mismatch Gate & Track Interpolator (Wave 1, Completed)
- [x] 04-02: Spatial-Kinematic Association & Dark Vessel Identification (Wave 2, Completed)
- [x] 04-03: Multi-Factor Suspicion Scoring, Polluter Ranking & Export Pipeline (Wave 3, Completed)

## Phase 3 Execution Summary
- [x] 03-01: Oil Slick Detection, Segmentation & Physical Characterization (Wave 1, Completed)
- [x] 03-02: SAR Vessel Target Detection, Localization & Dimension Extraction (Wave 1, Completed)
- [x] 03-03: Visual Overlays, Ground-Truth Evaluation & Phase 4 Export Pipeline (Wave 2, Completed)

## Completed Phases
- [x] Phase 1: Project Scaffolding, Environment & Ingestion Foundation (119 automated baseline tests)
- [x] Phase 2: Sentinel-1 SAR Preprocessing Engine (Plans 02-01, 02-02, 02-03, 02-04 complete, 2 canonical scenarios materialized)
- [x] Phase 3: ML Detection Engine: Vessel Detection & Oil Spill Segmentation (Plans 03-01, 03-02, 03-03 complete, 149 unit tests + 4 integration tests)
- [x] Phase 4: AIS Correlation Engine & Dark Vessel Identification (Plans 04-01, 04-02, 04-03 complete, 69 unit tests + 6 integration tests)

## Milestone Overview: v1.0
- **Total Phases:** 8
- **Completed Phases:** 4 / 8
- **Phase Roadmap:**
  - [x] Phase 1: Project Scaffolding, Environment & Ingestion Foundation
  - [x] Phase 2: Sentinel-1 SAR Preprocessing Engine
  - [x] Phase 3: ML Detection Engine: Vessel Detection & Oil Spill Segmentation
  - [x] Phase 4: AIS Correlation & Dark Vessel Identification
  - [ ] Phase 5: Ocean Drift Trajectory Simulation (CMEMS Integration)
  - [ ] Phase 6: FastAPI Backend Services & Geospatial Persistence
  - [ ] Phase 7: Interactive Surveillance Web Dashboard
  - [ ] Phase 8: End-to-End System Integration, Verification & Documentation

## Key Architectural Achievements for Phase 4 (Plan 04-03)
- **Multi-Factor Suspicion Scoring (`VesselSuspicionScorer`):** Implements an explainable, multi-factor priority scoring engine ($0 - 100$ pts) balancing:
  1. Proximity score ($S_{\text{prox}} \in [0, 40]$): Distance to nearest spill centroid, linear decay $0.5 - 8.0\text{ km}$, with 50% attenuation for biogenic/calm look-alike slicks.
  2. Alignment score ($S_{\text{align}} \in [0, 25]$): Trajectory & heading alignment against elongated discharge axis with 180° bidirectional symmetry ($|\Delta \theta| \le 30^\circ \implies 25.0\text{ pts}$, $\ge 60^\circ \implies 5.0\text{ pts}$).
  3. Transponder reporting status ($S_{\text{transponder}} \in [0, 25]$): Suspected dark in verified coverage ($25.0\text{ pts}$), potential dark in unconfirmed coverage ($15.0\text{ pts}$), intermittent/dead-reckoning cooperative ($8.0\text{ pts}$), and compliant cooperative ($0.0\text{ pts}$). Non-reporting is explicitly classified as an operational reporting anomaly, not evidence of deliberate transponder shutdown.
  4. Capability profile ($S_{\text{cap}} \in [0, 10]$): Verified crude/product tanker ($10.0\text{ pts}$), large commercial cargo $L \ge 150\text{m}$ ($7.0\text{ pts}$), coastal/fishing ($4.0\text{ pts}$), small craft ($1.0\text{ pts}$), and strict unknown capability neutrality ($0.0\text{ pts}$, tagged UNKNOWN; unknown targets are never assumed to be tankers).
- **Presumption of Innocence Safeguards:**
  - Suspicion scores represent operational investigative priority for coast guard reconnaissance, NOT mathematical probability of guilt or proof of illegal discharge.
  - Radar detections with confidence $< 0.55$ and unverified radar targets are strictly overridden to `INSUFFICIENT_EVIDENCE`.
  - Mandatory preliminary attribution disclaimer requiring Phase 5 Lagrangian hydrodynamic drift modeling is embedded in all contracts and exports.
- **Deterministic Candidate Ranking:** Sorts candidate vessels by score descending, distance to spill ascending, and vessel ID ascending for 100% reproducible priority ranking.
- **Unified Correlation Engine (`AISCorrelationEngine`):** Coordinates detection normalization, AIS parsing, temporal mismatch gating, track interpolation with dynamic uncertainty, Kuhn-Munkres bipartite association, dark vessel classification, and polluter candidate ranking in a single unified API.
- **Downstream Serialization Pipeline:** Exports `correlation.json` (full Pydantic state), `correlated_vessels.geojson` (RFC 7946 GeoJSON FeatureCollection with scores, classifications, and explainability factors), and `dark_vessels.geojson` (standalone FeatureCollection of potential/suspected dark vessels).
- **Latency & Benchmark Verification:** Entire pipeline executes in $< 150\text{ ms}$ on CPU (< 30ms typical), thoroughly beating NFR-1 latency requirements.

## Next Action
Phase 4 complete. Await review and authorization for Phase 5 (Ocean Drift Trajectory Simulation / CMEMS Integration).

## Key Architectural Achievements for Phase 3
- **Unified Pipeline Orchestration:** `SARDetectorPipeline` coordinates oil slick segmentation and vessel detection in < 100 ms on CPU, computing great-circle distances and spatial proximity between detected vessels and oil slicks.
- **Strict Ground-Truth Decoupling:** Algorithmic detectors operate completely blind on radar rasters with `is_simulated_ground_truth = False`. Ground truth is strictly restricted to `DetectionEvaluator` for independent benchmark scoring.
- **High-Visibility Detection Overlays:** `DetectionOverlayGenerator` renders false-color inspection PNGs with distinct color coding for confirmed spills (Magenta), look-alike suspects (Amber), and vessels (Yellow with center crosshairs and bounding boxes), accompanied by operator header banners and color legends.
- **Quantitative Benchmark Verification:**
  - Canonical Scenario 1 (Strait of Malacca): Confirmed slick IoU = 0.843 (>= 0.70 threshold), Vessel F1 = 1.00 (6/6 matched), Mean localization error = 0.11 m (< 20 m threshold).
  - Canonical Scenario 2 (Coastal Patrol): Zero land false alarms, Nearshore slick IoU = 0.879, Vessel F1 = 1.00 (4/4 matched).
- **Phase 4 Handoff Interface:** Standardized `SARSceneDetections` contract directly exports clean vessel candidate records (`to_vessel_candidate_records()`), proximity correlation rankings (`calculate_vessel_spill_distances()`), and standard RFC 7946 GeoJSON collections.

## Key Architectural Achievements for Phase 4 (Plan 04-01)
- **Temporal Mismatch Protection:** `TemporalMismatchDetector` calculates dataset time coverage and enforces strict guardrails against disjoint horizons (e.g. Jan 2025 real AIS vs. Sept 2026 Sentinel-1 SAR with ~614 days gap), completely blocking false attribution.
- **Dynamic Uncertainty & Extrapolation Bounds:** `AISTrackInterpolator` distinguishes bounded spherical interpolation from dead reckoning, dynamically scales positional uncertainty with duration and vessel speed ($\sigma_{\text{pos}} = f(\Delta t, v)$), strictly enforces a 15-minute extrapolation cutoff, flags stale tracks ($> 60\text{ min}$), and correctly wraps angles across $0^\circ/360^\circ$.
- **Independent Synthetic Demonstration Fixtures:** `SyntheticAISFixtureGenerator` produces decoupled test fixtures with matched, unmatched, missing-record (intermittent gap), and non-reporting vessel cases—without accessing detector inference or SAR ground truth. All records carry explicit `is_synthetic = True` provenance.
- **Comprehensive Verification:** 19 dedicated automated unit tests covering mismatch detection, angular wrapping, dead-reckoning cutoff, dynamic uncertainty, and synthetic independence.

## Key Architectural Achievements for Phase 4 (Plan 04-02)
- **Truthful Optimal Bipartite Association:** `AISCorrelator` uses the Kuhn-Munkres (Hungarian) algorithm via `scipy.optimize.linear_sum_assignment` on the thresholded distance cost matrix. Enforces strict 1-to-1 matching to globally minimize total assignment distance, raising explicit dependency errors rather than silently degrading to greedy heuristics.
- **Dynamic Uncertainty Gating:** Association distance gates dynamically scale with track uncertainty ($D_{\text{gate}} = D_{\text{max}} + \sigma_{\text{pos}}$), accommodating dead-reckoning extrapolation while rejecting distant targets.
- **180° Radar Heading Ambiguity Resolution:** `compute_heading_ambiguity_delta` resolves bidirectional radar axis ambiguity against AIS COG/heading, correctly matching reciprocal orientations (e.g. 65° SAR vs 245° AIS with 0° delta).
- **Static Dimension Compatibility:** Evaluates dimension match ratios ($L_{\text{SAR}} / L_{\text{AIS}}$) where telemetry is available, distinguishing compatible vessels from severe physical discrepancies.
- **Decoupled Legal Carriage Determination & Evidence-Calibrated Taxonomy:**
  - `AISCarriageRequirementStatusEnum`: Explicitly distinguishes `MANDATORY`, `EXEMPT`, and `UNDETERMINED` carriage obligations.
  - Radar measurements (dimensions and RCS contrast) reflect physical scattering and are NEVER conflated with statutory legal carriage mandates under SOLAS Reg V/19.
  - 20-metre threshold is NOT presented as a universal SOLAS mandate.
  - Unassociated radar targets with undetermined carriage remain `POTENTIAL_DARK_VESSEL` even with verified coverage, preventing unsupported legal accusations of transponder shutdown.
  - `SUSPECTED_DARK_VESSEL` requires both verified adequate receiver coverage AND confirmed mandatory carriage obligations.
  - `UNVERIFIED_RADAR_TARGET`: Protects low-confidence radar detections (conf < 0.50) from false accusations against sea clutter.
  - `UNMATCHED_AIS_GHOST`: Flags AIS transponders within scene boundaries lacking radar detections (sub-threshold craft, clutter masking, or spoofing).
- **Comprehensive Verification:** 23 dedicated unit tests covering Kuhn-Munkres Hungarian optimality vs greedy heuristics, heading ambiguity, dimension compatibility, dynamic uncertainty gating, undetermined carriage handling, RCS carriage independence, verified coverage safeguards, and processing latency (< 15ms for 20 SAR vs 50 AIS).

## Next Action
Plan 04-02 completed, reviewed, and corrected. Awaiting user authorization to proceed with Plan 04-03 (Multi-Factor Suspicion Scoring, Polluter Ranking & Export Pipeline).
