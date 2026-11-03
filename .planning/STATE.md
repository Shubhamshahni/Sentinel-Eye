# Project State: P-Senti

## Current Status
- **Active Milestone:** v1.0 — Full-Stack Maritime Surveillance & Ocean Intelligence System
- **Completed Phases:** 3 / 8
- **Active Phase:** Phase 4: AIS Correlation & Dark Vessel Identification (Plan 04-02 Complete -> Ready for Plan 04-03)
- **Phase Status:** Plan 04-02 Executed and Verified (39 automated Phase 4 unit tests passing, 194 total tests green)
- **Remaining Development Budget:** ~5.4 hours preserved (~0.55 hours remaining for Phase 4)
- **Last Updated:** 2026-11-04

## Phase 4 Execution Summary
- [x] 04-01: AIS Ingestion Validation, Temporal Mismatch Gate & Track Interpolator (Wave 1, Completed)
- [x] 04-02: Spatial-Kinematic Association & Dark Vessel Identification (Wave 2, Completed)
- [ ] 04-03: Multi-Factor Suspicion Scoring, Polluter Ranking & Export Pipeline (Wave 3, Planned ~35 min)

## Phase 3 Execution Summary
- [x] 03-01: Oil Slick Detection, Segmentation & Physical Characterization (Wave 1, Completed)
- [x] 03-02: SAR Vessel Target Detection, Localization & Dimension Extraction (Wave 1, Completed)
- [x] 03-03: Visual Overlays, Ground-Truth Evaluation & Phase 4 Export Pipeline (Wave 2, Completed)

## Completed Phases
- [x] Phase 1: Project Scaffolding, Environment & Ingestion Foundation (119 automated baseline tests)
- [x] Phase 2: Sentinel-1 SAR Preprocessing Engine (Plans 02-01, 02-02, 02-03, 02-04 complete, 2 canonical scenarios materialized)
- [x] Phase 3: ML Detection Engine: Vessel Detection & Oil Spill Segmentation (Plans 03-01, 03-02, 03-03 complete, 149 unit tests + 4 integration tests)

## Milestone Overview: v1.0
- **Total Phases:** 8
- **Completed Phases:** 3 / 8
- **Phase Roadmap:**
  - [x] Phase 1: Project Scaffolding, Environment & Ingestion Foundation
  - [x] Phase 2: Sentinel-1 SAR Preprocessing Engine
  - [x] Phase 3: ML Detection Engine: Vessel Detection & Oil Spill Segmentation
  - [ ] Phase 4: AIS Correlation & Dark Vessel Identification
  - [ ] Phase 5: Ocean Drift Trajectory Simulation (CMEMS Integration)
  - [ ] Phase 6: FastAPI Backend Services & Geospatial Persistence
  - [ ] Phase 7: Interactive Surveillance Web Dashboard
  - [ ] Phase 8: End-to-End System Integration, Verification & Documentation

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
- **Spatial-Kinematic Bipartite Association:** `AISCorrelator` computes pairwise Haversine distance matrices and applies SciPy `linear_sum_assignment` (with greedy fallback) to enforce strict 1-to-1 matching, completely avoiding assigning one AIS track to multiple radar targets.
- **Dynamic Uncertainty Gating:** Association distance gates dynamically scale with track uncertainty ($D_{\text{gate}} = D_{\text{max}} + \sigma_{\text{pos}}$), allowing legitimate dead-reckoning matches while rejecting distant targets.
- **180° Radar Heading Ambiguity Resolution:** `compute_heading_ambiguity_delta` resolves the bidirectional bow-stern radar ambiguity against AIS COG/heading, correctly matching reciprocal orientations (e.g. 65° SAR vs 245° AIS with 0° delta) and providing confidence adjustments.
- **Static Dimension Compatibility:** Evaluates dimension match ratios ($L_{\text{SAR}} / L_{\text{AIS}}$) where telemetry is available, distinguishing compatible vessels from severe physical discrepancies.
- **Evidence-Calibrated 5-Tier Classification Hierarchy:**
  - `COOPERATIVE_VESSEL`: Valid radar-AIS association meeting spatial and kinematic tolerances.
  - `POTENTIAL_DARK_VESSEL`: Unassociated radar target with unconfirmed receiver coverage (`COVERAGE_UNAVAILABLE` or `KNOWN_DEAD_ZONE`) or non-SOLAS vessel size (< 20m).
  - `SUSPECTED_DARK_VESSEL`: Unassociated radar target elevated ONLY when independent receiver coverage is verified adequate AND target meets statutory SOLAS AIS carriage thresholds (length >= 20m) or high RCS contrast (>= 10 dB).
  - `UNVERIFIED_RADAR_TARGET`: Low-confidence radar detection (conf < 0.50) protected from false dark-vessel accusations against sea clutter.
  - `UNMATCHED_AIS_GHOST`: AIS transponder localized within scene extent lacking radar detection (sub-threshold vessel, sea clutter masking, or AIS spoofing).
- **Comprehensive Verification:** 20 dedicated unit tests covering 1-to-1 matching, heading ambiguity, dimension compatibility, dynamic uncertainty gating, evidence-calibrated classification, ghost identification, temporal mismatch protection, and latency (< 15ms for 20 SAR vs 50 AIS).

## Next Action
Plan 04-02 completed and verified. Awaiting user review and authorization to proceed with Plan 04-03 (Multi-Factor Suspicion Scoring, Polluter Ranking & Export Pipeline).
