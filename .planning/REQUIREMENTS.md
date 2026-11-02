# Project Requirements: P-Senti

## 1. Project Goal
Deliver a functional, production-ready full-stack maritime surveillance system capable of processing Sentinel-1 SAR imagery, detecting ships, identifying "dark vessels" using AIS correlation, segmenting oil spills, simulating drift trajectories via CMEMS current data, and presenting real-time intelligence on a web dashboard.

## 2. Scope Definition

### In-Scope (Milestone v1.0)
- **SAR Preprocessing:** Ingestion of Sentinel-1 C-band GRD data, radiometric calibration (digital numbers to $\sigma^0$), speckle filtering (Lee/Enhanced Lee filter), and geographic tile tiling/projection.
- **Vessel Detection:** Deep learning inference pipeline to detect ships with bounding boxes, confidence scores, and geo-coordinates (latitude/longitude).
- **AIS Correlation:** Spatio-temporal matching between SAR vessel detections and AIS broadcast positions within a configurable distance and time window, automatically flagging non-reporting targets as **Dark Vessels**.
- **Oil Spill Detection:** Segmentation model to distinguish oil slicks / look-alikes from open water surfaces.
- **Ocean Drift Simulation:** Lagrangian drift model using CMEMS u/v ocean velocity vectors to forecast trajectory of detected slicks and drifting vessels.
- **Backend API:** FastAPI REST endpoints for uploading/selecting SAR products, triggering processing, querying detection logs, and streaming alerts.
- **Geospatial Dashboard:** React-based web interface with MapLibre/Leaflet rendering SAR footprints, detected vessels (color-coded by AIS status), segmented oil spill polygons, and drift vectors.
- **Data Ingestion:** Hybrid mode supporting local sample datasets (SAFE packages, NetCDF files, AIS CSVs) as well as API connector stubs for Copernicus Data Space & CMEMS.

### Out-of-Scope (v1.0)
- Global-scale petabyte ingestion pipelines (cloud cluster orchestration like Apache Spark/Ray).
- Real-time satellite downlinks (direct ground station hardware interface).
- Autonomous drone or vessel dispatch integration.

## 3. Functional Requirements

### FR-1: SAR Data Ingestion & Preprocessing
- **FR-1.1:** System shall ingest Sentinel-1 Level-1 GRD (Ground Range Detected) products (VV / VH polarizations).
- **FR-1.2:** System shall convert Digital Numbers (DN) to backscatter coefficient ($\sigma^0$ in decibels).
- **FR-1.3:** System shall apply speckle filtering algorithms (adaptive Lee filter) to attenuate granular radar noise while preserving edges and point targets.
- **FR-1.4:** System shall project raster grids into standard WGS84 (EPSG:4326) or Web Mercator (EPSG:3857) and generate coordinate-indexed image tiles.

### FR-2: AI-Powered Ship Detection & Classification
- **FR-2.1:** System shall run deep learning object detection on preprocessed SAR patches.
- **FR-2.2:** System shall extract vessel center coordinates (lat, lon), estimated length/width, heading, and confidence score.
- **FR-2.3:** System shall suppress false positives (land masking using GSHHG / Natural Earth coastline polygons).

### FR-3: AIS Correlation & Dark Vessel Identification
- **FR-3.1:** System shall parse AIS message records (MMSI, timestamp, latitude, longitude, speed over ground, course over ground).
- **FR-3.2:** System shall interpolate/extrapolate vessel positions to the exact SAR acquisition timestamp.
- **FR-3.3:** System shall match SAR detections with AIS reports using a spatio-temporal distance threshold.
- **FR-3.4:** System shall classify detections with no matching AIS signal as "Dark Vessel" with risk score indicators.

### FR-4: Marine Oil Spill Segmentation
- **FR-4.1:** System shall identify dark patches indicative of oil discharges using segmentation neural networks.
- **FR-4.2:** System shall generate GeoJSON polygon masks of segmented oil slicks with estimated area (sq km).

### FR-5: Ocean Drift Trajectory Simulation
- **FR-5.1:** System shall parse CMEMS ocean current data (eastward velocity $u$, northward velocity $v$).
- **FR-5.2:** System shall run forward/backward Lagrangian particle trajectory calculations over a user-selected time window (e.g., 6h, 12h, 24h, 48h).
- **FR-5.3:** System shall export predicted trajectory points and uncertainty bounding ellipses as GeoJSON.

### FR-6: Backend REST Services & Storage
- **FR-6.1:** System shall store detection metadata, vessel catalogs, and incident records in an SQLite/SpatiaLite database.
- **FR-6.2:** FastAPI shall provide endpoints:
  - `POST /api/v1/sar/process`: Trigger preprocessing on selected SAR scene.
  - `GET /api/v1/detections`: Retrieve vessels and slicks for a scene or bounding box.
  - `POST /api/v1/drift/simulate`: Run drift model on coordinates.
  - `GET /api/v1/tiles/{z}/{x}/{y}`: Serve preprocessed SAR raster tiles.
- **FR-6.3:** System shall provide WebSocket / SSE notifications when processing completes.

### FR-7: Frontend Surveillance Dashboard
- **FR-7.1:** Web UI shall feature an interactive map with satellite basemaps and SAR raster overlay toggles.
- **FR-7.2:** Detections shall be rendered as interactive markers:
  - Green/Blue: AIS-verified vessels.
  - Red/Flashing: Dark vessels (no AIS correlation).
  - Purple/Dark Polygon: Segmented oil slicks.
- **FR-7.3:** Sidebar inspector shall display selected vessel metadata (MMSI, speed, dimensions, SAR crop thumbnail).
- **FR-7.4:** Drift visualization shall animate projected path with time-slider controls.

## 4. Non-Functional Requirements

- **NFR-1 (Performance):** SAR tile preprocessing and inference on a standard scene patch (1024x1024 px) shall complete within < 3 seconds on GPU, < 10 seconds on CPU.
- **NFR-2 (Reliability):** Ingestion pipelines shall fail gracefully on corrupted files with descriptive error logs without crashing the API server.
- **NFR-3 (Modularity):** Preprocessing, ML inference, drift simulation, and API server must be decoupled into independent Python packages/modules.
- **NFR-4 (Usability):** Web dashboard must provide intuitive map zoom/pan, layer filtering, and responsive alert feeds suitable for surveillance operators.

## 5. Traceability Matrix

| Requirement | Module | Verification Method |
|---|---|---|
| FR-1 (SAR Preprocessing) | `core/sar` | Unit test with sample SAR patch; verify $\sigma^0$ values |
| FR-2 (Ship Detection) | `core/ml/vessel` | Inference benchmark on test image; precision/recall check |
| FR-3 (AIS Correlation) | `core/ais` | Synthetic + real AIS matching test; verify dark vessel flags |
| FR-4 (Oil Spill Segmentation) | `core/ml/oil_spill` | Mask IoU evaluation against ground truth test set |
| FR-5 (Drift Simulation) | `core/drift` | Trajectory calculation test against CMEMS NetCDF vector fields |
| FR-6 (Backend API) | `backend/api` | Pytest HTTP client tests for status codes, payloads, errors |
| FR-7 (Frontend UI) | `frontend` | Component testing & visual verification in browser |
