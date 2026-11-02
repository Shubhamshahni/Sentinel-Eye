# Project State: P-Senti

## Current Status
- **Active Milestone:** v1.0 — Full-Stack Maritime Surveillance & Ocean Intelligence System
- **Active Phase:** Phase 1 — Project Scaffolding, Environment & Ingestion Foundation
- **Phase Status:** Ready for planning (`/gsd-plan-phase 1`)
- **Last Updated:** 2026-11-03

## Milestone Overview: v1.0
- **Total Phases:** 8
- **Completed Phases:** 0 / 8
- **Phase Roadmap:**
  - [ ] Phase 1: Project Scaffolding, Environment & Ingestion Foundation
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
Run `/gsd-plan-phase 1` to create the detailed task execution plan for Phase 1.
