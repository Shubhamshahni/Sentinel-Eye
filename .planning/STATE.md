# Project State: P-Senti

## Current Status
- **Active Milestone:** v1.0 — Full-Stack Maritime Surveillance & Ocean Intelligence System
- **Active Phase:** Phase 2 — Sentinel-1 SAR Preprocessing Engine
- **Phase Status:** Phase 2 In Progress (Plans 02-01, 02-02 & 02-03 Complete; Plan 02-04 Next)
- **Last Updated:** 2026-11-03

## Phase 2 Streamlined Plan Breakdown (Budget: ~2.8 hrs)
- [x] 02-01: Realistic Synthetic SAR Scene & Feature Generation System (Wave 1, Completed)
- [x] 02-02: Practical Radar Preprocessing & Noise Reduction Engine (Wave 2, Completed)
- [x] 02-03: Analysis-Ready Data (ARD), Georeferencing & Visual Previews (Wave 2, Completed)
- [ ] 02-04: Phase 3 Readiness Verification & Essential Test Suite (Wave 3, ~30 min)

## Phase 1 Execution Progress
- [x] 01-01: Project Scaffolding, Backend Foundation, Frontend Shell & Environment Config (Commit `5a95627`)
- [x] 01-02: Common Data Contracts & Independent Ingestion Modules (SAR, AIS, CMEMS) (Commit `9a32f1c`)
- [x] 01-03: Test Suite, Sample Fixtures & Baseline Verification

## Milestone Overview: v1.0
- **Total Phases:** 8
- **Completed Phases:** 1 / 8
- **Phase Roadmap:**
  - [x] Phase 1: Project Scaffolding, Environment & Ingestion Foundation
  - [ ] Phase 2: Sentinel-1 SAR Preprocessing Engine
  - [ ] Phase 3: ML Detection Engine: Vessel Detection & Oil Spill Segmentation
  - [ ] Phase 4: AIS Correlation & Dark Vessel Identification
  - [ ] Phase 5: Ocean Drift Trajectory Simulation (CMEMS Integration)
  - [ ] Phase 6: FastAPI Backend Services & Geospatial Persistence
  - [ ] Phase 7: Interactive Surveillance Web Dashboard
  - [ ] Phase 8: End-to-End System Integration, Verification & Documentation

## Key Architectural Decisions
- **Backend:** Python FastAPI for async REST and WebSocket streaming.
- **Geospatial & SAR:** GDAL, Rasterio, NumPy, SciPy for adaptive speckle filtering (Lee filter) and calibration ($\sigma^0$).
- **Machine Learning:** PyTorch for vessel detection (bounding box) and oil spill segmentation (mask polygons).
- **Correlation:** Spatio-temporal join between SAR pixel coordinates and interpolated AIS records to isolate non-broadcasting "Dark Vessels".
- **Drift Simulation:** 2D Lagrangian particle tracking driven by CMEMS eastward ($u$) and northward ($v$) current vectors.
- **Persistence:** SQLite with spatial metadata indexing + local filesystem for raster products.
- **Frontend:** React + Tailwind CSS with MapLibre GL / Leaflet for operator dashboard.

## Next Action
Phase 1 verification complete. Await user authorization before proceeding to Phase 2 (Sentinel-1 SAR Preprocessing Engine).
