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

### Phase 5: Ocean Drift Trajectory Simulation (CMEMS Integration)
- **Goal:** Predict movement of detected oil slicks and drifting vessels using ocean current velocity vector fields.
- **Deliverables:**
  - CMEMS NetCDF current reader extracting $u$ (eastward) and $v$ (northward) water velocity components.
  - 2D Lagrangian particle tracking engine with Runge-Kutta / Euler integration.
  - Trajectory forecaster (6h, 12h, 24h, 48h projections) with uncertainty spread.
  - GeoJSON trajectory exporter.
- **Success Criteria:** Simulated oil spill drift accurately moves along current vectors over simulated time steps.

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
- **Goal:** Complete end-to-end integration testing, performance benchmarking, and comprehensive project reporting for major project evaluation.
- **Deliverables:**
  - E2E automated test pipeline verifying the full pipeline: Raw SAR $\rightarrow$ Preprocess $\rightarrow$ Detect $\rightarrow$ AIS Correlate $\rightarrow$ Drift Simulate $\rightarrow$ API $\rightarrow$ UI.
  - Performance benchmarks (CPU/GPU latency and memory profile).
  - System documentation, API OpenAPI spec, installation guide, and Final Year Project Report summary.
- **Success Criteria:** All automated integration tests pass, system runs locally with a single startup script, and documentation is complete.
