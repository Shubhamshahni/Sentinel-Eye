# Project State: P-Senti

## Current Status
- **Active Milestone:** v1.0 — Full-Stack Maritime Surveillance & Ocean Intelligence System
- **Completed Phases:** 3 / 8
- **Active Phase:** Phase 3 Complete (ML Detection Engine) -> Ready for Phase 4 (AIS Correlation & Dark Vessel Identification)
- **Phase Status:** Phase 3 Fully Executed and Verified (Plans 03-01, 03-02, 03-03 Complete)
- **Remaining Development Budget:** ~6.5 hours preserved for Phases 4–8
- **Last Updated:** 2026-11-04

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

## Next Action
Phase 3 complete and fully verified. Ready for review before proceeding to Phase 4 (AIS Correlation & Dark Vessel Identification).
