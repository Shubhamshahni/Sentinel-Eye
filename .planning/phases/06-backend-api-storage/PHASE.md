# Phase 6: FastAPI Backend Services & Geospatial Persistence

## 1. Executive Summary & Objective

The objective of **Phase 6 (Backend API & Storage)** is to build a reliable, high-performance, and modular REST API and persistence layer for the **Sentinel Eye (P-Senti)** academic prototype.

Phase 6 bridges the core scientific algorithms developed in Phases 1–5 with the downstream interactive surveillance dashboard (Phase 7) and automated evidence reporting (Phase 8):
1. **Direct Engine Integration & Non-Redundant Execution:** Connects the existing, battle-tested core processing modules directly without duplicating scientific algorithms in API routes:
   - Phase 2: Canonical SAR scenario loaders and ARD products (`core.sar.synthetic.scenarios`, `AnalysisReadySARScene`, `SARPreviewGenerator`).
   - Phase 3: Marine oil spill segmentation and SAR vessel target detection (`core.detection.pipeline.SARDetectorPipeline`, `DetectionOverlayGenerator`).
   - Phase 4: AIS telemetry parsing, temporal gating, Kuhn-Munkres correlation, dark vessel classification, and multi-factor suspicion scoring (`core.ais.engine.AISCorrelationEngine`).
   - Phase 5: Forward Lagrangian advection, backward deterministic source origin reconstruction, expanding origin cones, and vessel track compatibility scoring (`core.drift.engine.OceanDriftEngine`).
   - **Avoid Redundant Computation:** Orchestrator executes pipeline stages in a controlled, linear sequence passing intermediate in-memory contracts. Individual modular API endpoints check persistence/cache first and reuse existing results unless `force_recompute=True` is explicitly requested.
2. **Simplified, Resilient Storage Architecture (Dual-Layer Persistence):** Avoids complex, brittle external database infrastructure (e.g., PostgreSQL/PostGIS or SpatiaLite with DLL incompatibilities on Windows). Implements a **Dual-Layer Persistence Store**:
   - **File-Based Investigation Bundle:** Stores complete Pydantic JSON manifests, standard RFC 7946 GeoJSON layers, and 8-bit false-color PNG overlays under `data/investigations/<investigation_id>/`.
   - **SQLite Metadata Catalog:** Uses Python 3.12's standard library `sqlite3` (v3.49.1) to maintain an indexed catalog of investigations (`data/investigations.db`) for instant $(< 2\text{ ms})$ listing, sorting, filtering, and summary statistics.
3. **Storage Integrity & Atomic Staging Protocol:**
   - Atomic investigation creation using an isolated temporary staging directory (`data/investigations/.staging_<uuid>/`).
   - Publication occurs only after all JSON manifests, GeoJSON layers, and visual images are written and validated, followed by an atomic filesystem move/rename and SQLite transaction commit.
   - Immediate cleanup of staging folders upon any computation or I/O failure.
   - Protection against silent overwrite: raises explicit storage conflict errors if an investigation ID already exists.
   - Rigorous investigation status values: `PENDING`, `PROCESSING`, `COMPLETED`, `FAILED`. Partially completed investigations are never published or marked as successful.
4. **Frontend-Ready Geospatial & Visual API:** Exposes clean REST endpoints serving standard GeoJSON FeatureCollections (`application/geo+json`) for immediate consumption by MapLibre GL / Leaflet canvases, alongside streaming endpoints for SAR preview and detection overlay PNG images.
5. **Phase 8 PDF Evidence Report Data Preparation:**
   - Preserves all tabular metrics, environmental parameters, suspicion scores, drift compatibility breakdowns, disclaimers, and image references inside the investigation bundle, guaranteeing 100% data readiness for Phase 8 PDF evidence generation without implementing PDF generation in Phase 6.
6. **Academic Prototype Safeguards & Scientific Honesty:**
   - **Synthetic Provenance Honesty:** All endpoints explicitly return `is_synthetic: true` and `"provenance": "SYNTHETIC_SIMULATION"` markers. Synthetic scenario data is never disguised as real-world satellite observations.
   - **Presumption of Innocence:** Instantaneous suspicion scores ($S_{\text{susp}}$) and hydrodynamic drift compatibility scores ($S_{\text{drift}}$) are strictly kept independent. The API explicitly disclaims confirmed attribution: candidates represent prioritized operational leads for coast guard reconnaissance, not legal proof of illegal discharge.
   - **Defensive Error Handling:** Distinguishes validation errors (400), missing scenes (404), pipeline execution errors (422/500), and storage failures (500) without exposing internal stack traces.

---

## 2. Storage Architecture & Recommendation

### 2.1 The Architectural Dilemma for Academic Prototypes
A common pitfall in geospatial academic projects is over-engineering the database layer:
- **PostgreSQL / PostGIS:** Requires hosting an external database daemon, managing connection pooling, user credentials, environment configuration, and complex migration tools (Alembic). This introduces substantial friction during evaluation, viva presentation, and local testing.
- **SpatiaLite with SQLite:** While lighter than Postgres, SpatiaLite requires loading compiled platform-specific dynamic link libraries (`mod_spatialite.dll` on Windows). On Python 3.12 under Windows, DLL loading frequently fails due to missing C++ runtimes, GEOS/PROJ path mismatches, and sandbox restrictions.

### 2.2 The Recommended Solution: Dual-Layer File & SQLite Storage
Sentinel Eye adopts a pragmatic, production-grade pattern common in modern ML and remote sensing systems (e.g., MLflow, Hugging Face Datasets, Cloud-Optimized GeoTIFF catalogs):

```mermaid
flowchart TD
    API["FastAPI Routes (/api/v1/investigations)"] --> Repo["InvestigationRepository"]
    Repo --> Staging["Atomic Staging Dir (.staging_<uuid>/)<br/>1. Write manifests & JSONs<br/>2. Write GeoJSON layers<br/>3. Copy PNG images<br/>4. Validate completeness"]
    Staging -->|Success: Atomic Rename| FileStore["Published Bundle (data/investigations/<id>/)<br/>• investigation.json<br/>• layers/*.geojson<br/>• images/*.png"]
    Staging -->|Failure: Clean up| Discard["Discard & Remove Staging Dir"]
    Repo --> SQLite["SQLite Catalog (data/investigations.db)<br/>• Fast indexing & sorting<br/>• Status: COMPLETED / FAILED<br/>• Zero-dependency (built-in sqlite3)"]
```

#### Layer 1: SQLite Catalog Index (`data/investigations.db`)
Maintained using Python's built-in `sqlite3` module. Manages a single lightweight table `investigations`:
```sql
CREATE TABLE IF NOT EXISTS investigations (
    id TEXT PRIMARY KEY,
    scene_id TEXT NOT NULL,
    title TEXT NOT NULL,
    created_at TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('PENDING', 'PROCESSING', 'COMPLETED', 'FAILED')),
    spills_count INTEGER NOT NULL DEFAULT 0,
    vessels_count INTEGER NOT NULL DEFAULT 0,
    dark_vessels_count INTEGER NOT NULL DEFAULT 0,
    top_candidate_mmsi INTEGER,
    top_candidate_name TEXT,
    top_candidate_score REAL,
    is_synthetic INTEGER NOT NULL DEFAULT 1,
    storage_dir TEXT NOT NULL,
    error_message TEXT
);
CREATE INDEX IF NOT EXISTS idx_investigations_created_at ON investigations(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_investigations_scene_id ON investigations(scene_id);
CREATE INDEX IF NOT EXISTS idx_investigations_status ON investigations(status);
```

#### Layer 2: File-Based Investigation Bundle (`data/investigations/<investigation_id>/`)
Each completed investigation is written atomically to an isolated directory:
```
data/investigations/<investigation_id>/
├── investigation.json          # Complete Pydantic composite investigation state (PDF-ready)
├── detections.json             # Phase 3 SARSceneDetections payload
├── correlation.json            # Phase 4 AISCorrelationResult payload
├── drift.json                  # Phase 5 OceanDriftResult payload
├── layers/
│   ├── all_detections.geojson  # Slicks and vessels combined
│   ├── spills.geojson          # Oil slick polygons with damping/area metrics
│   ├── vessels.geojson         # SAR detected vessel bounding boxes & centroids
│   ├── correlated_vessels.geojson # Bipartite matched & dark vessels with suspicion
│   ├── dark_vessels.geojson    # Standalone non-reporting suspect vessels
│   ├── drift_trajectories.geojson # Forward & backward trajectories with time metadata
│   └── source_compatibility.geojson # Candidate vessel CPA & origin intersection points
└── images/
    ├── preview.png             # False-color 8-bit SAR preview image
    └── detection_overlay.png   # False-color inspection overlay with detections
```

### 2.3 Storage Integrity & Transactional Protocol
1. **Atomic Directory Rename:** All files are initially written to `data/investigations/.staging_<uuid>/`. Only when all files are flushed and validated is the directory moved to `data/investigations/<uuid>/` using an atomic rename (`os.replace`).
2. **Fail-Safe Cleanup:** If an exception occurs at any point during simulation, file generation, or database insertion, the staging directory is immediately purged in a `finally` block via `shutil.rmtree(staging_dir, ignore_errors=True)`.
3. **No Silent Overwrite:** If `investigation_id` already exists in SQLite or on disk, `InvestigationRepository` raises `StorageConflictError` unless `overwrite=True` is explicitly passed.
4. **Transactional SQLite Consistency:** SQLite index records are committed in the same step as directory publication. If SQLite insertion fails, the directory move is rolled back.
5. **Rigorous Status Transitions:** Status values strictly transition from `PENDING` $\rightarrow$ `PROCESSING` $\rightarrow$ `COMPLETED`. If a failure occurs, status is recorded as `FAILED` with an explanatory error summary, or the record is rolled back entirely.

---

## 3. Computation Optimization & Non-Redundant Execution

To maximize API responsiveness and avoid redundant CPU cycles:
1. **Controlled Pipeline Sequencing:**
   - In the unified investigation orchestrator (`InvestigationService.run_investigation`), stages execute in a strict, linear pipeline:
     $$\text{Scene ARD} \longrightarrow \text{Detections} \longrightarrow \text{AIS Correlation} \longrightarrow \text{Drift Simulation} \longrightarrow \text{Atomic Persist}$$
   - Intermediate in-memory Pydantic objects are passed directly from one stage to the next without serialization round-trips or re-parsing.
2. **Modular Endpoint Cache Reuse:**
   - Individual stage endpoints (`POST /detections/run`, `POST /correlation/run`, `POST /drift/run`) accept a query flag:
     `force_recompute: bool = False`
   - If `force_recompute` is `False`, the endpoints check if pre-computed products exist (e.g., in `data/processed/detections/<scene_id>/` or in the latest investigation for that scene). If found, the persisted results are returned immediately in $< 10\text{ ms}$ rather than repeating expensive numerical operations.

---

## 4. Phase 8 PDF Evidence Report Data Preparation Contract

While PDF compilation is reserved for **Phase 8**, Phase 6 guarantees that all necessary data points and visual assets are pre-structured and persisted within `investigation.json` and the file bundle:

```mermaid
flowchart LR
    P6["Phase 6 Investigation Bundle<br/>(investigation.json + images/ + layers/)"] --> P8["Phase 8 PDF Generator<br/>(ReportLab Evidence Report)"]
    P8 --> PDF["Official Downloadable PDF<br/>• Scene parameters & preview<br/>• Slick & vessel metrics table<br/>• AIS correlation & suspicion breakdown<br/>• Drift trajectory & CPA compatibility<br/>• Presumption of innocence disclaimers"]
```

### Preserved Artifacts for PDF Generation:
1. **Header & Acquisition Metadata:** Investigation ID, scene ID, satellite platform (Sentinel-1), acquisition timestamp (UTC), center coordinates, bounding box, dimensions, sea state, land mask presence.
2. **Oil Slick Characterization Table:** Polygon IDs, surface area ($km^2$), perimeter ($km$), centroid coordinates, damping ratio (dB), look-alike vs confirmed classification.
3. **Vessel Detection Table:** Vessel IDs, coordinates, estimated length ($m$), beam ($m$), radar heading ($^\circ$), backscatter RCS multiplier, detection confidence score.
4. **AIS Correlation & Suspicion Breakdown Table:** MMSI, vessel name, flag/callsign, distance to slick centroid ($km$), alignment angle delta ($^\circ$), transponder status (`COMPLIANT_COOPERATIVE`, `INTERMITTENT_COOPERATIVE`, `POTENTIAL_DARK_VESSEL`, `SUSPECTED_DARK_VESSEL`), statutory carriage obligation, individual score breakdown ($S_{\text{prox}}, S_{\text{align}}, S_{\text{transponder}}, S_{\text{cap}}$), and total suspicion score ($S_{\text{susp}}$).
5. **Hydrodynamic Drift & Vessel Compatibility Table:** Wind speed and direction, ocean current velocity vector, Stokes drift factor, lookback hours, forecast hours, backward origin zone coordinates, Closest Point of Approach (CPA) distance, joint uncertainty ratio $\chi_{\text{CPA}}$, drift compatibility score ($S_{\text{drift}}$), compatibility tier, and combined priority index ($S_{\text{combined}}$).
6. **Embedded Inspection Imagery:** Direct filesystem paths to 8-bit false-color `images/preview.png` and `images/detection_overlay.png` ready for high-resolution report embedding.
7. **Legal Disclaimers & Provenance Statements:** Mandatory synthetic data notice and presumption of innocence disclaimer.

*Constraint Check:* **No PDF generation code is written in Phase 6.** Phase 6 strictly guarantees complete data preservation so Phase 8 can implement the PDF renderer seamlessly.

---

## 5. API Endpoint Architecture

All endpoints are mounted under `/api/v1/` and grouped into modular routers:

### 5.1 Scenario & Scene Catalog (`/api/v1/scenes`)
| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/scenes` | List all canonical SAR surveillance scenarios with bounding boxes, center coordinates, dimensions, sea state, and synthetic provenance flags. |
| `GET` | `/scenes/{scene_id}` | Retrieve comprehensive metadata and geographic parameters for a specific SAR scenario. |
| `GET` | `/scenes/{scene_id}/preview` | Stream 8-bit false-color SAR preview image (`image/png`). |

### 5.2 Detection Services (`/api/v1/detections`)
| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/detections/run` | Execute Phase 3 `SARDetectorPipeline` on a selected SAR scene. Supports `force_recompute: bool = False` to reuse cached detection products. |
| `GET` | `/detections/{scene_id}` | Retrieve latest or cached detection summary for a scene. |
| `GET` | `/detections/{scene_id}/overlay` | Stream false-color detection overlay PNG (`image/png`). |
| `GET` | `/detections/{scene_id}/geojson` | Serve RFC 7946 GeoJSON FeatureCollection (`application/geo+json`) with layer filtering (`all`, `spills`, `vessels`). |

### 5.3 AIS Correlation & Suspicion Scoring (`/api/v1/correlation`)
| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/correlation/run` | Execute Phase 4 `AISCorrelationEngine` with synthetic AIS tracks. Supports `force_recompute: bool = False`. Returns matches, dark vessels, and suspicion scores. |
| `GET` | `/correlation/{scene_id}` | Retrieve AIS correlation summary and ranked candidate list for a scene. |
| `GET` | `/correlation/{scene_id}/geojson` | Serve RFC 7946 GeoJSON FeatureCollection of correlated vessels or dark vessels. |

### 5.4 Ocean Drift Simulation (`/api/v1/drift`)
| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/drift/run` | Execute Phase 5 `OceanDriftEngine` forward and backward simulation. Supports `force_recompute: bool = False`. |
| `GET` | `/drift/{scene_id}` | Retrieve drift simulation summary, origin zones, and vessel compatibility tiers. |
| `GET` | `/drift/{scene_id}/geojson` | Serve RFC 7946 GeoJSON FeatureCollection of drift trajectories or source compatibility markers. |

### 5.5 Unified Investigation Lifecycle (`/api/v1/investigations`)
| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/investigations/run` | Execute complete end-to-end pipeline (Scene $\rightarrow$ Detect $\rightarrow$ Correlate $\rightarrow$ Drift $\rightarrow$ Atomic Persist) and return composite investigation results. |
| `GET` | `/investigations` | List persisted investigations with pagination, status filtering, and summary metrics. |
| `GET` | `/investigations/{investigation_id}` | Retrieve full unified investigation payload. |
| `GET` | `/investigations/{investigation_id}/layers/{layer_name}` | Serve specific GeoJSON layer (`spills`, `vessels`, `correlated_vessels`, `dark_vessels`, `drift_trajectories`, `source_compatibility`). |
| `GET` | `/investigations/{investigation_id}/images/{image_name}` | Stream investigation preview or detection overlay PNG. |
| `DELETE` | `/investigations/{investigation_id}` | Delete an investigation record from SQLite and remove its storage directory. |

### 5.6 System Health & Documentation
| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/health` | Dynamic health check verifying overall system status and readiness of all 5 domain modules and storage. |
| `GET` | `/docs` | Interactive Swagger UI API documentation with complete schemas and disclaimers. |
| `GET` | `/openapi.json` | Complete OpenAPI 3.1 specification for client generation. |

---

## 6. Defensive Error Handling & Failure Taxonomy

API exception handling translates internal domain errors into standardized HTTP responses using `PSentiException` without leaking internal tracebacks:

| Error Type | HTTP Status | Error Code | Description |
|---|---|---|---|
| **Validation Error** | `400 Bad Request` | `VALIDATION_ERROR` | Invalid input parameters, missing fields, or out-of-range numerical values. |
| **Missing Resource** | `404 Not Found` | `RESOURCE_NOT_FOUND` | Scene ID or Investigation ID does not exist. |
| **Storage Conflict** | `409 Conflict` | `STORAGE_CONFLICT` | Investigation ID already exists on disk or in SQLite (silent overwrite blocked). |
| **Pipeline Failure** | `422 Unprocessable` | `PIPELINE_ERROR` | Algorithmic error during detection, correlation, or drift simulation. |
| **Storage Failure** | `500 Internal Error`| `STORAGE_ERROR` | Staging creation, file writing, or SQLite commit failure. |

Every error response follows the standard format:
```json
{
  "error": {
    "code": "RESOURCE_NOT_FOUND",
    "message": "SAR scene 'invalid_scene_name' not found in catalog.",
    "details": {},
    "path": "/api/v1/scenes/invalid_scene_name"
  }
}
```

---

## 7. Phase 6 Plan Breakdown

In alignment with GSD Core methodology and the ~3.4 hours remaining project budget, Phase 6 is divided into 3 focused, sequential plans (~20–25 minutes each, ~75 minutes total):

```mermaid
flowchart LR
    P06_01["Plan 06-01: Storage & Orchestration<br/>(~25 min)"] --> P06_02["Plan 06-02: Modular REST Routers<br/>(~25 min)"]
    P06_02 --> P06_03["Plan 06-03: Unified API & Verification<br/>(~25 min)"]
```

### Plan 06-01: Storage Repository & Unified Investigation Orchestrator
- **Wave:** 1
- **Estimated Time:** 25 minutes
- **Focus:** Data persistence layer and backend orchestration services with atomic staging protocol.
- **Key Deliverables:**
  - `backend/app/storage/repository.py`: `InvestigationRepository` with atomic staging directory (`.staging_<uuid>/`), overwrite protection, cascading deletion, and SQLite catalog index.
  - `backend/app/services/scene_service.py`: `SceneService` to discover and inspect pre-materialized canonical SAR scenes.
  - `backend/app/services/investigation_service.py`: `InvestigationService` coordinating Phase 3 detection, Phase 4 AIS correlation, and Phase 5 drift simulation in a controlled, non-redundant sequence. Preserves all Phase 8 PDF evidence metrics in `investigation.json`.
  - Unit tests in `tests/unit/test_investigation_repository.py` and `tests/unit/test_investigation_service.py`.

### Plan 06-02: Modular REST API Routers & GeoJSON Layer Serving
- **Wave:** 2
- **Estimated Time:** 25 minutes
- **Focus:** Exposing individual domain capabilities with result caching/reuse and geospatial layer access.
- **Key Deliverables:**
  - Pydantic API schemas in `backend/app/schemas/` (`scene_schema.py`, `detection_schema.py`, `correlation_schema.py`, `drift_schema.py`, `common_schema.py`).
  - Modular routers in `backend/app/api/v1/`:
    - `scenes.py`: `/api/v1/scenes` (list, detail, preview image stream).
    - `detections.py`: `/api/v1/detections` (run with `force_recompute` toggle, detail, overlay stream, GeoJSON layers).
    - `correlation.py`: `/api/v1/correlation` (run with cache reuse, detail, GeoJSON layers).
    - `drift.py`: `/api/v1/drift` (run with cache reuse, detail, GeoJSON trajectories).
  - Register routers in `backend/app/api/v1/router.py`.
  - Unit tests in `tests/unit/test_modular_routers.py`.

### Plan 06-03: Unified Investigation Endpoints, OpenAPI Contract, System Health & Verification
- **Wave:** 3
- **Estimated Time:** 25 minutes
- **Focus:** End-to-end investigation lifecycle endpoints, health checks, OpenAPI metadata, and full API integration verification.
- **Key Deliverables:**
  - `backend/app/api/v1/investigations.py`: `/api/v1/investigations` (run, list, detail, layer download, image stream, delete).
  - Updated `backend/app/api/v1/health.py`: Full readiness verification of all 5 domain modules and storage health.
  - OpenAPI metadata enrichment: Descriptive docstrings, tags, synthetic provenance disclaimers, presumption of innocence notices.
  - Comprehensive integration test suite: `tests/integration/test_phase6_backend_api.py` validating the entire API lifecycle, atomic staging failure cleanup, and PDF report data completeness.
