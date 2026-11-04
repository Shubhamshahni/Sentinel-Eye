# Project Roadmap: P-Senti

**Milestone:** v1.0 — Full-Stack Maritime Surveillance & Ocean Intelligence System  
**Timeline:** Structured into 8 sequential and dependency-aware phases.

```mermaid
flowchart TD
    P1["Phase 1: Project Scaffolding & Data Setup"] --> P2["Phase 2: SAR Preprocessing Engine"]
    P2 --> P3["Phase 3: ML Detection & Segmentation"]
    P1 --> P4["Phase 4: AIS Correlation Engine"]
    P1 --> P5["Phase 5: Ocean Drift Simulation"]
    P3 --> P6["Phase 6: Backend API & Storage"]
    P4 --> P6
    P5 --> P6
    P6 --> P7["Phase 7: Frontend Dashboard"]
    P7 --> P8["Phase 8: Integration & Documentation"]
```

---

## Phase Breakdown

### Phase 1: Project Scaffolding, Environment & Ingestion Foundation
- **Goal:** Set up modular project structure, Python packaging, environment dependencies (`requirements.txt`), sample data catalogs, and mock data generators.
- **Deliverables:**
  - Standardized repo layout (`backend/`, `core/`, `frontend/`, `tests/`, `data/`).
  - Python dependency definitions (`requirements.txt` with FastAPI, GDAL/Rasterio, PyTorch, GeoPandas, Xarray).
  - Sample dataset loading utilities (Sentinel-1 sample slice, AIS sample CSV, CMEMS NetCDF sample).
- **Success Criteria:** Clean automated test validating environment setup and sample data loaders.

### Phase 2: Sentinel-1 SAR Preprocessing Engine
- **Goal:** Build the radar processing pipeline to calibrate raw DN, apply speckle filtering, and generate analysis-ready raster tiles.
- **Deliverables:**
  - Radiometric calibration module ($\sigma^0$ backscatter calculation in dB).
  - Speckle noise filters (Adaptive Lee filter, Frost, Median).
  - Land masking via coastline shapefiles.
  - Tiling & geographic projection utility (producing normalized GeoTIFF / PNG tiles).
- **Success Criteria:** Input SAR scene produces noise-reduced, georeferenced output with backscatter histogram within valid marine radar bounds.

### Phase 3: ML Detection Engine: Vessel Detection & Oil Spill Segmentation
- **Goal:** Implement computer vision models for detecting vessels and segmenting oil spill footprints.
- **Deliverables:**
  - Vessel detector (deep learning bounding box inference with confidence filtering).
  - Oil spill segmentation network (binary mask generation with polygon conversion).
  - Model runner & inference orchestrator with CPU/GPU device auto-detection.
- **Success Criteria:** Test images processed with bounding boxes and polygon masks generated in GeoJSON format.

### Phase 4: AIS Correlation & Dark Vessel Identification
- **Goal:** Cross-reference SAR vessel detections with AIS telemetry to pinpoint non-reporting targets.
- **Deliverables:**
  - AIS parser for raw vessel tracks (MMSI, position, speed, heading, timestamp).
  - Spatio-temporal interpolator to match ship positions at exact SAR image acquisition times.
  - Correlation logic: Matched (Cooperative Vessel) vs. Unmatched (Dark Vessel).
  - Risk scoring and anomaly alert generation.
- **Success Criteria:** Automated test matches synthetic SAR detections with AIS dataset and flags dark vessels accurately.

### Phase 5: Ocean Drift Trajectory Simulation & Source Attribution (CMEMS Integration)
- **Goal:** Predict movement of detected oil slicks and reconstruct probable spill release origins using numerical Lagrangian ocean drift advection, incorporating wind-driven leeway, Stokes drift, backward trajectory analysis, and candidate vessel track compatibility scoring.
- **Deliverables:**
  - Hydrodynamic environmental provider with bilinear current interpolation ($u, v$), configurable wind leeway drift ($\approx 3\%$ with Coriolis deflection), and wave-induced Stokes drift ($\approx 1.2\%$).
  - 2D Lagrangian particle tracking engine with Runge-Kutta (RK2) and Euler numerical integration plus random-walk turbulent diffusion.
  - Forward trajectory forecaster (6h, 12h, 24h, 48h projections) with ensemble uncertainty spread.
  - Mathematically explicit backward trajectory simulator reconstructing probable release origin corridors with expanding backward uncertainty cones.
  - Historical vessel track compatibility scorer calculating Closest Point of Approach (CPA), normalized uncertainty ratios, and explainable compatibility tiers ($0-100$).
  - Downstream export pipeline generating `drift_simulation.json`, `drift_trajectories.geojson` (with time-scrubber metadata for Phase 7 UI), and `source_compatibility.geojson`.
- **Success Criteria:** Automated unit and end-to-end integration tests verify numerical convergence, loop closure ($< 20\text{ m}$), expanding origin cones, candidate vessel ranking, and GeoJSON exports in $< 500\text{ ms}$ on CPU.

### Phase 6: FastAPI Backend Services & Geospatial Persistence
- **Goal:** Expose core capabilities via high-performance REST APIs and WebSocket streams.
- **Deliverables:**
  - SQLite/SpatiaLite database schemas for missions, scenes, detections, and alerts.
  - REST endpoints for SAR scene management, detection query, and drift execution.
  - Raster tile server endpoint serving preprocessed SAR tiles to web maps.
  - WebSocket endpoint for live mission progress and alert broadcasts.
- **Success Criteria:** Full test suite verifying all API endpoints, request validation, and database CRUD operations.

### Phase 7: Interactive Surveillance Web Dashboard (React + MapLibre/Leaflet)
- **Goal:** Build an intuitive, high-tech operator dashboard for maritime domain awareness.
- **Deliverables:**
  - Vite + React + Tailwind CSS web application.
  - Interactive map canvas supporting basemap switching, SAR raster layer overlays, and vector layers.
  - Visual distinction: Cooperative vessels (green/blue), Dark vessels (red/highlighted), Oil slicks (polygons).
  - Vessel details inspector drawer, drift simulation time-scrubber, and detection stats widgets.
- **Success Criteria:** Dashboard loads cleanly, connects to FastAPI backend, renders map layers, and provides smooth interactive filtering.

### Phase 8: End-to-End System Integration, Verification & Final Project Documentation
- **Goal:** Complete end-to-end integration testing, publication-grade ReportLab PDF reporting, performance benchmarking, unified system startup automation, and comprehensive project documentation for university major project evaluation.
- **Deliverables:**
  - Automated ReportLab 5.1 PDF Evidence Dossier service (`pdf_report_service.py`) generating publication-grade multi-page reports with two-pass `NumberedCanvas`, synthetic data watermarks, radar imagery, and legal presumption of innocence notices.
  - Resolved Windows AnyIO/Starlette TestClient lifespan deadlock using non-blocking direct ASGI client (`DirectApiClient`).
  - Full end-to-end integration and edge-case verification test suite (`tests/integration/test_phase8_e2e_verification.py`) verifying both canonical scenarios, zero-spill clean sea handling, score separation, and security protections.
  - Complete automated test suite passing 327/327 tests in 24.3s with zero failures.
  - CPU performance benchmarks confirming all pipeline stages execute well within NFR-1 bounds (< 450 ms pipeline, < 670 ms cold PDF, < 1 ms cached PDF).
  - Single-command cross-platform demonstration launcher (`run_demo.py`) and Windows batch runner (`start_system.bat`) with dependency pre-flight checks, health monitoring, and graceful shutdown.
  - Comprehensive `README.md` containing architectural flowcharts, technology stack, REST API reference (19 endpoints), viva demonstration runbook, synthetic data methodology, legal caveats, and real-world Copernicus/AIS/CMEMS integration roadmap.
- **Success Criteria:** 100% of automated tests pass (327/327), single-command startup runs reliably, frontend production build passes cleanly with 0 errors, and documentation is fully comprehensive and aligned with all academic criteria. [STATUS: COMPLETED]
