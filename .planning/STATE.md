# Project State: P-Senti

## Current Status
- **Active Milestone:** v1.0 — Full-Stack Maritime Surveillance & Ocean Intelligence System
- **Active Phase:** Phase 3 Planned (Ready for Execution — ML Detection Engine)
- **Phase Status:** Phase 3 Plans Designed (Plans 03-01, 03-02, 03-03 Prepared)
- **Remaining Development Budget:** ~7.0 hours (~1.75 hrs allocated to Phase 3; ~5.25 hrs preserved for Phases 4–8)
- **Last Updated:** 2026-11-03

## Phase 3 Streamlined Plan Breakdown (Budget: ~1.75 hrs)
- [x] 03-01: Oil Slick Detection, Segmentation & Physical Characterization (Wave 1, Completed)
- [ ] 03-02: SAR Vessel Target Detection, Localization & Dimension Extraction (Wave 1, Est: ~35 min)
- [ ] 03-03: Visual Overlays, Ground-Truth Evaluation & Phase 4 Export Pipeline (Wave 2, Est: ~30 min)

## Completed Phases
- [x] Phase 1: Project Scaffolding, Environment & Ingestion Foundation (119 automated baseline tests)
- [x] Phase 2: Sentinel-1 SAR Preprocessing Engine (Plans 02-01, 02-02, 02-03, 02-04 complete, 2 canonical scenarios materialized)

## Milestone Overview: v1.0
- **Total Phases:** 8
- **Completed Phases:** 2 / 8
- **Phase Roadmap:**
  - [x] Phase 1: Project Scaffolding, Environment & Ingestion Foundation
  - [x] Phase 2: Sentinel-1 SAR Preprocessing Engine
  - [ ] Phase 3: ML Detection Engine: Vessel Detection & Oil Spill Segmentation
  - [ ] Phase 4: AIS Correlation & Dark Vessel Identification
  - [ ] Phase 5: Ocean Drift Trajectory Simulation (CMEMS Integration)
  - [ ] Phase 6: FastAPI Backend Services & Geospatial Persistence
  - [ ] Phase 7: Interactive Surveillance Web Dashboard
  - [ ] Phase 8: End-to-End System Integration, Verification & Documentation

## Key Architectural Decisions for Phase 3
- **Practical Computer Vision:** Rely on vectorized NumPy/SciPy algorithms (adaptive statistical thresholding, polarimetric contrast, morphological operations, connected-component labeling, spatial covariance for dimensions) instead of heavy deep-learning models.
- **Strict Ground-Truth Decoupling:** Ground truth is strictly used for automated evaluation and benchmarking; algorithmic detectors operate blind on radar arrays. Algorithmic outputs are explicitly marked `is_simulated_ground_truth = False`.
- **Phase 4 Handoff Contracts:** Direct export of georeferenced `VesselDetection` and `OilSpillPolygon` models, with built-in distance helpers to support Phase 4 vessel-to-spill polluter ranking.
- **Visual Overlays:** Render high-visibility detection contours and bounding boxes atop false-color RGB SAR previews using Pillow.

## Next Action
Plan 03-01 complete and verified (9 new tests, 124 passing unit tests). Await review before proceeding to Plan 03-02 (SAR Vessel Target Detection, Localization & Dimension Extraction).
