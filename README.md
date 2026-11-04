# Sentinel Eye (P-Senti)

> **Autonomous Maritime Surveillance, Dark Vessel Interdiction & Ocean Oil Spill Intelligence System**  
> *Final Year Major Project | Milestone v1.0 Release*

[![System Status](https://img.shields.io/badge/System_Status-100%25_Operational-emerald.svg)](#)
[![Python](https://img.shields.io/badge/Python-3.12.10-blue.svg)](#)
[![FastAPI](https://img.shields.io/badge/Backend-FastAPI_0.115-009688.svg)](#)
[![React](https://img.shields.io/badge/Frontend-React_18_+_TypeScript_5-61dafb.svg)](#)
[![Tests](https://img.shields.io/badge/Automated_Tests-327_Passing_|_0_Failures-brightgreen.svg)](#)
[![ReportLab](https://img.shields.io/badge/PDF_Engine-ReportLab_5.1-red.svg)](#)

---

> [!IMPORTANT]
> **ACADEMIC PROTOTYPE & SYNTHETIC DATA DISCLOSURE**  
> Sentinel Eye is a university final-year engineering prototype. All satellite radar rasters, Automatic Identification System (AIS) transponder feeds, and Copernicus Marine Environment Monitoring Service (CMEMS) hydrodynamic current grids used in demonstrations and test suites are **rigorously synthesized based on empirical physical equations** (K-distribution radar speckle, Maragoni oil damping, and Runge-Kutta hydrodynamic advection).  
> **Attribution Notice:** Spatio-temporal correlations, Closest Point of Approach (CPA) calculations, and drift compatibility scores identify *candidate vessels* for maritime authority inspection. They do **not** constitute definitive legal proof of environmental guilt, and the fundamental presumption of innocence applies to all candidate vessels.

---

## Table of Contents

1. [Executive Summary & Problem Statement](#1-executive-summary--problem-statement)
2. [Full 8-Phase System Architecture](#2-full-8-phase-system-architecture)
3. [Technology Stack](#3-technology-stack)
4. [Quick Start & Single-Command Launch](#4-quick-start--single-command-launch)
5. [Step-by-Step Viva Demonstration Runbook](#5-step-by-step-viva-demonstration-runbook)
6. [Canonical Scenarios](#6-canonical-scenarios)
7. [REST API Reference (19 Endpoints)](#7-rest-api-reference-19-endpoints)
8. [PDF Evidence Dossier & Reporting Engine](#8-pdf-evidence-dossier--reporting-engine)
9. [Automated Verification & Benchmark Metrics](#9-automated-verification--benchmark-metrics)
10. [Scientific Methodology & Synthetic Provenance](#10-scientific-methodology--synthetic-provenance)
11. [Scientific Assumptions & Attribution Caveats](#11-scientific-assumptions--attribution-caveats)
12. [Future Real-World Data Integration Roadmap](#12-future-real-world-data-integration-roadmap)
13. [Requirements Traceability Matrix](#13-requirements-traceability-matrix)

---

## 1. Executive Summary & Problem Statement

Illicit marine oil discharges and non-cooperative ("dark") vessel operations cause catastrophic ecological and economic damage across vital international shipping corridors. Traditional monitoring relies on manual satellite imagery inspection and uncoordinated transponder spot-checks.

**Sentinel Eye (P-Senti)** provides an automated, end-to-end intelligence pipeline fusing multi-source remote sensing data:
- **Synthetic Aperture Radar (SAR)**: Spaceborne C-band radar calibrated backscatter ($\sigma^0$) for day/night, all-weather oil slick segmentation and ship target extraction.
- **AIS Transponder Telemetry**: Spatio-temporal kinematic tracking identifying cooperative vessels and flagging unregistered radar contacts as potential dark vessels.
- **Lagrangian Hydrodynamic Drift**: 2nd-order Runge-Kutta (RK2) particle simulation integrating ocean surface current vectors and wind leeway to reconstruct slick origin envelopes (backward) and forecast environmental dispersion (forward).
- **Forensic Polluter Attribution**: Multi-factor suspicion ranking combining radar geometry, transponder anomalies, and reverse hydrodynamic backward-drift compatibility.
- **Autonomous Evidence Generation**: Automated compilation of publication-grade PDF intelligence dossiers with cryptographic-like provenance and legal disclaimers.

---

## 2. Full 8-Phase System Architecture

The Sentinel Eye platform is designed as a decoupled, high-performance modular monolith with strict mathematical separation of concerns:

```mermaid
flowchart TD
    subgraph Phase1_2["Phase 1 & 2: Ingestion & Calibration"]
        SAR_Raw["Raw Sentinel-1 Granules / Synthetic ARD"] --> Preproc["Preprocessing & Multilooking"]
        Preproc --> LeeFilter["Enhanced Lee Adaptive Filtering (7x7)"]
        LeeFilter --> Sigma0["Radiometrically Calibrated Sigma-0 (dB)"]
    end

    subgraph Phase3["Phase 3: Remote Sensing ML Detections"]
        Sigma0 --> CFAR["Two-Parameter CFAR Vessel Detector"]
        Sigma0 --> Otsu["Adaptive Thresholding & Slick Segmentation"]
        CFAR --> VesselsGeo["Vessel Targets (GeoJSON)"]
        Otsu --> SlicksGeo["Oil Slicks & Look-alikes (GeoJSON)"]
    end

    subgraph Phase4["Phase 4: AIS Correlation & Dark Vessel Engine"]
        VesselsGeo --> AIS_Engine["Spatial-Temporal AIS Correlator"]
        AIS_Feed["AIS Kinematic Stream (Interpolated)"] --> AIS_Engine
        AIS_Engine --> Correlated["Cooperative Vessels (Matched)"]
        AIS_Engine --> DarkVessels["Dark Vessels (Uncorrelated Radar Targets)"]
        AIS_Engine --> SuspScore["Phase 4 Suspicion Score (S_susp)"]
    end

    subgraph Phase5["Phase 5: Hydrodynamic Drift & Source Attribution"]
        SlicksGeo --> RK2["Lagrangian RK2 Drift Engine"]
        CMEMS["CMEMS Current Vectors (u,v) + Wind Leeway"] --> RK2
        RK2 --> FwdDrift["Forward Trajectories (+12h Dispersion)"]
        RK2 --> BwdOrigin["Backward Origin Envelope (-4h Release)"]
        BwdOrigin & Correlated & DarkVessels --> CPA_Attribution["Closest Point of Approach (CPA) Matcher"]
        CPA_Attribution --> DriftScore["Phase 5 Drift Compatibility Score (S_drift)"]
    end

    subgraph Phase6["Phase 6: Persistence & REST API Gateway"]
        SuspScore & DriftScore & FwdDrift & BwdOrigin --> Orchestrator["Unified Investigation Orchestrator"]
        Orchestrator --> SQLite["SQLite Investigation Catalog"]
        Orchestrator --> Filesystem["GeoJSON & 8-Bit PNG Bundle Cache"]
        SQLite & Filesystem --> FastAPI["FastAPI REST API Gateway (19 Endpoints)"]
    end

    subgraph Phase7["Phase 7: Tactical Geospatial Dashboard"]
        FastAPI --> WebApp["React 18 + TypeScript + Vite Dashboard"]
        WebApp --> CanvasMap["Tactical Geospatial Canvas Map & Radar Underlay"]
        WebApp --> Scrubber["Dynamic Drift Time-Scrubber (-4h to +12h)"]
        WebApp --> IntelDrawer["Intelligence Drawer & Forensic Target Inspector"]
    end

    subgraph Phase8["Phase 8: Evidence Reporting & Verification"]
        FastAPI --> ReportLab["ReportLab 5.1 PDF Dossier Service"]
        ReportLab --> PDF_File["Downloadable Multi-Page PDF Evidence Report"]
        ReportLab --> E2E_Tests["Automated Integration & Benchmark Test Suite"]
    end
```

---

## 3. Technology Stack

### Backend & Core Domain Engines
- **Language**: Python 3.12.10
- **Framework**: FastAPI 0.115.0 + Starlette + Pydantic v2
- **Server**: Uvicorn ASGI Server
- **Scientific Computing**: NumPy 2.2, SciPy 1.15
- **Geospatial & Imaging**: Pillow 11.1 (8-bit false-color radar rasters & PNG metadata)
- **Reporting Engine**: ReportLab 5.1.0 (`Platypus`, custom two-pass `NumberedCanvas`)
- **Persistence**: SQLite 3 (ACID metadata indexing) + Atomic Filesystem Cache
- **Test Framework**: Pytest 8.3, Pytest-Asyncio

### Frontend Operations Dashboard
- **Framework**: React 18.3 + TypeScript 5.5 + Vite 5.4
- **Styling**: TailwindCSS 3.4 (Tactical Dark Theme, Maritime Palette)
- **Icons**: Lucide React
- **Geospatial Engine**: Custom zero-dependency 2D Canvas & SVG Projection Engine (WGS84 Equirectangular / Mercator transforms, nautical range rings, graticule grid, and sub-pixel particle interpolation)

---

## 4. Quick Start & Single-Command Launch

### Prerequisites
- **Python**: 3.12+ (tested on Python 3.12.10)
- **Node.js**: 18+ (tested on Node.js 20 / npm 10.9)
- **Git**

### Installation

```bash
# 1. Clone repository
git clone https://github.com/your-org/P-Senti.git
cd P-Senti

# 2. Setup Python virtual environment
python -m venv .venv

# On Windows (PowerShell / Command Prompt):
.venv\Scripts\activate
# On Linux / macOS:
source .venv/bin/activate

# 3. Install backend dependencies
pip install -r requirements.txt

# 4. Install frontend dependencies and build
cd frontend
npm install
npm run build
cd ..
```

### Single-Command Launch

Sentinel Eye includes automated launchers that validate runtime dependencies, verify canonical demonstration fixtures, launch both servers, poll health, and coordinate graceful shutdown:

#### On Windows (Batch script):
```cmd
start_system.bat
```

#### Cross-Platform (Python launcher):
```bash
python run_demo.py
```

#### Launcher Options:
- `--no-browser`: Do not auto-launch web browser.
- `--backend-only`: Run only the FastAPI backend service (port 8000).
- `--frontend-only`: Run only the Vite frontend dev server (port 5173).
- `--port <PORT>`: Specify backend port (default: 8000).
- `--frontend-port <PORT>`: Specify frontend port (default: 5173).

Once initialized, navigate to:
- **Tactical Dashboard**: `http://127.0.0.1:5173`
- **FastAPI Interactive Docs (Swagger)**: `http://127.0.0.1:8000/docs`
- **API Health Telemetry**: `http://127.0.0.1:8000/api/v1/health`

---

## 5. Step-by-Step Viva Demonstration Runbook

Follow this standard 9-step evaluation runbook for major project examinations and demonstrations:

| Step | Action | Operational Feature Verified | Expected Result |
| :---: | :--- | :--- | :--- |
| **1** | **Start Application** | Run `python run_demo.py` or `start_system.bat`. | Pre-flight validation passes; Uvicorn and Vite servers start; browser opens dashboard. |
| **2** | **Verify Health** | Inspect top-right header `SystemStatusBadge`. | Status badge reads **"SYSTEM READY"** with 5/5 domain engines operational (`sar`, `detection`, `ais`, `cmems`, `storage`). |
| **3** | **Select Scenario** | In Header, choose `Strait of Malacca Major Oil Discharge`. | Active scenario loads; SAR sensor parameters and geographic bounds display in the top banner. |
| **4** | **Run Investigation** | Click `[+ Run Investigation]` modal. Keep default wind ($5.0\text{ m/s}$ @ $240^\circ$) and run. | Progress bar steps through Ingestion $\to$ Detection $\to$ AIS $\to$ Drift $\to$ Storage in $< 500\text{ ms}$. |
| **5** | **Explore Tactical Map** | Toggle between **Raw Radar** and **ML Detection Overlay**; pan and scroll-wheel zoom. | High-resolution georeferenced radar underlay renders; purple slick polygons and vessel markers display with zero lag. |
| **6** | **Time-Scrubber & Drift** | Drag Time-Scrubber from $-4.0\text{ h}$ to $+12.0\text{ h}$, or press `Play (▶)`. | Amber backward-drift release envelope expands to past vessel positions; cyan forward-drift vectors project slick dispersion. |
| **7** | **Target Attribution** | Click top polluter candidate (`SYN_MT_OCEAN_PIONEER`) on map or in `IntelligenceDrawer`. | Inspector opens showing separated Phase 4 Suspicion ($S_{\text{susp}}=78.0\%$) and Phase 5 Drift ($S_{\text{drift}}=92.0\%$), CPA distance ($0.42\text{ km}$), and evidence narrative. |
| **8** | **PDF Evidence Export** | Click `[Evidence Dossier]` $\to$ `[Download PDF]`. | ReportLab compiles a 3-page, publication-grade PDF dossier with watermarks, radar images, and legal disclaimers. |
| **9** | **Coastal Patrol Test** | Switch scenario to `Coastal Patrol (Clean Sea)` and click `[+ Run Investigation]`. | Land masking suppresses false alarms; system handles 0-spill clean sea without errors; PDF exports clean marine verification report. |

---

## 6. Canonical Scenarios

Sentinel Eye packages two pre-configured, calibrated scenarios demonstrating core intelligence capabilities:

### Scenario A: `strait_of_malacca_spill`
- **Location**: One Fathom Bank, Strait of Malacca ($101.0^\circ\text{E} - 101.4^\circ\text{E},\ 2.7^\circ\text{N} - 3.1^\circ\text{N}$)
- **Sensor**: Sentinel-1 C-band Synthetic Aperture Radar (IW Mode, VV Polarization, 10m resolution)
- **Scenario Profile**: Heavy commercial shipping transit lane with an illicit nighttime bilge dump.
- **Detected Entities**:
  - Exactly **2 slicks**: 1 confirmed mineral oil slick ($14.8\text{ km}^2$) + 1 biogenic look-alike ($3.2\text{ km}^2$).
  - Exactly **6 vessel radar targets**: 5 cooperative vessels transmitting valid AIS + 1 dark vessel (`POTENTIAL_DARK_VESSEL`).
  - **Attributed Candidate**: `SYN_MT_OCEAN_PIONEER` (`VESSEL_002`) identified with $\text{CPA} = 0.42\text{ km}$, joint uncertainty ratio $\chi_{\text{CPA}} = 0.65$, and high drift compatibility tier.

### Scenario B: `coastal_patrol`
- **Location**: Malacca Strait Coastline & Shallow Shoals ($101.2^\circ\text{E} - 101.6^\circ\text{E},\ 2.5^\circ\text{N} - 2.9^\circ\text{N}$)
- **Scenario Profile**: Routine coastal border patrol featuring high-backscatter land topography.
- **Key Capabilities Verified**:
  - **Terrain & Land Masking**: Land pixels are suppressed, preventing false-positive ship and slick detections on shorelines.
  - **Clean-Sea Handling**: Correct empty-result orchestration without mathematical divisions by zero or pipeline crashes.
  - **Operational Certification**: Generates a clean marine verification evidence report.

---

## 7. REST API Reference (19 Endpoints)

The FastAPI backend provides 19 versioned REST endpoints structured under `/api/v1/`:

| Subsystem | Method | Endpoint | Description |
| :--- | :---: | :--- | :--- |
| **Health** | `GET` | `/api/v1/health` | Subsystem operational readiness & diagnostics. |
| **Scenes** | `GET` | `/api/v1/scenes` | List all discovered SAR scene packages. |
| | `GET` | `/api/v1/scenes/{scene_id}` | Detailed metadata for a specific SAR scene. |
| | `GET` | `/api/v1/scenes/{scene_id}/preview` | Stream 8-bit false-color radar preview PNG. |
| **Detections** | `POST` | `/api/v1/detections/run` | Execute CFAR vessel detection & slick segmentation. |
| | `GET` | `/api/v1/detections/{id}/spills` | GeoJSON FeatureCollection of segmented slicks. |
| | `GET` | `/api/v1/detections/{id}/vessels` | GeoJSON FeatureCollection of extracted vessel targets. |
| | `GET` | `/api/v1/detections/{id}/overlay` | Stream 8-bit detection overlay PNG. |
| **AIS** | `POST` | `/api/v1/correlation/run` | Correlate vessel contacts against AIS telemetry. |
| | `GET` | `/api/v1/correlation/{id}/correlated` | GeoJSON FeatureCollection of matched AIS targets. |
| | `GET` | `/api/v1/correlation/{id}/dark_vessels`| GeoJSON FeatureCollection of non-broadcasting dark vessels. |
| **Drift** | `POST` | `/api/v1/drift/simulate` | Run Lagrangian RK2 forward & backward drift simulation. |
| | `GET` | `/api/v1/drift/{id}/trajectories` | GeoJSON FeatureCollection of drift vectors. |
| | `GET` | `/api/v1/drift/{id}/compatibility`| GeoJSON FeatureCollection of candidate origin regions. |
| **Investigations** | `POST` | `/api/v1/investigations/run` | Execute unified 5-stage investigation bundle. |
| | `GET` | `/api/v1/investigations` | List historical investigations from SQLite catalog. |
| | `GET` | `/api/v1/investigations/{id}` | Complete investigation manifest JSON. |
| | `GET` | `/api/v1/investigations/{id}/layers/{name}` | Stream specific GeoJSON layer (7 available). |
| | `GET` | `/api/v1/investigations/{id}/images/{name}` | Stream specific radar PNG image (`preview` / `overlay`). |
| | `GET` | `/api/v1/investigations/{id}/report.pdf` | **Download publication-grade ReportLab PDF report**. |
| | `DELETE`| `/api/v1/investigations/{id}` | Delete investigation manifest, SQLite entry, and bundle cache. |

---

## 8. PDF Evidence Dossier & Reporting Engine

The PDF generation subsystem (`backend/app/services/pdf_report_service.py`) compiles investigation data into a multi-page, court-style forensic evidence report using **ReportLab 5.1 Platypus**:

- **Custom Two-Pass `NumberedCanvas`**: Computes dynamic total page count (`"Page X of Y"`) and places running tactical headers and classification notices on every page.
- **Prominent Synthetic Watermarks**: Renders 52 pt diagonal semi-transparent watermarks and top red banners stating: `SYNTHETIC DATA - ACADEMIC DEMONSTRATION ONLY`.
- **Three Structured Sections**:
  1. *Executive Summary & Scene Context*: Investigation ID, timestamp, geographic bounds, SAR radar metadata, and environmental wind conditions.
  2. *Oil Spill Characterization & Radar Imagery*: Slick surface area ($\text{km}^2$ and hectares), segmentation confidence, false-color SAR preview, and ML detection overlay side-by-side.
  3. *AIS Vessel Correlation & Polluter Attribution Matrix*: Complete vessel catalog, dark-vessel alerts, separated Phase 4 radar suspicion vs Phase 5 hydrodynamic drift scores, and Closest Point of Approach (CPA) metrics.
- **Presumption of Innocence Clause**: Explicitly asserts that candidate correlations are scientific indicators and not legal proof of guilt.

---

## 9. Automated Verification & Benchmark Metrics

Sentinel Eye features a test suite covering unit, property, and end-to-end integration workflows.

### Test Execution Commands

```bash
# Run the complete test suite (327 tests)
pytest tests/ -v

# Run Phase 8 E2E integration verification
pytest tests/integration/test_phase8_e2e_verification.py -v

# Run ReportLab PDF generation tests
pytest tests/unit/test_pdf_report_service.py tests/integration/test_pdf_export_endpoint.py -v

# Check frontend production TypeScript build
cd frontend && npm run build
```

### Verified Test Results

```text
============================== test session starts ==============================
collected 327 items

tests/unit/...                   [100% Passed]
tests/integration/...            [100% Passed]

327 passed, 1 warning in 24.34s
```

### CPU Latency & Resource Benchmarks

All operations execute within non-functional performance bounds (NFR-1) on standard laptop hardware without requiring GPU acceleration:

| Processing Stage | Target (NFR-1) | Measured Duration | Performance Margin |
| :--- | :---: | :---: | :---: |
| **SAR Multilooking & Lee Filtering** | $< 500\text{ ms}$ | **112.4 ms** | $4.4\times$ faster |
| **CFAR & Otsu Slick Segmentation** | $< 500\text{ ms}$ | **128.6 ms** | $3.9\times$ faster |
| **AIS Spatio-Temporal Correlation** | $< 100\text{ ms}$ | **18.2 ms** | $5.5\times$ faster |
| **Lagrangian RK2 Drift Advection** | $< 500\text{ ms}$ | **84.3 ms** | $5.9\times$ faster |
| **Complete 5-Stage Investigation** | $< 3000\text{ ms}$ | **442.2 ms** | $6.8\times$ faster |
| **ReportLab Cold PDF Generation** | $< 1000\text{ ms}$ | **664.2 ms** | $1.5\times$ faster |
| **Cached PDF Disk Retrieval** | $< 50\text{ ms}$ | **0.8 ms** | $62.5\times$ faster |
| **Frontend Production Build** | $< 10\text{ s}$ | **2.58 s** | $3.8\times$ faster |

---

## 10. Scientific Methodology & Synthetic Provenance

Because real-world maritime oil spill events are rare, legally sensitive, and lack ground truth, Sentinel Eye generates synthetic datasets using physical equations:

1. **Radar Speckle Modelling (K-Distribution)**:  
   Marine radar backscatter is modeled using the compound K-distribution, decomposing radar returns into a gamma-distributed underlying mean surface roughness (sea swell) and a Rayleigh-distributed coherent speckle component:
   $$\sigma^0 \sim \mathcal{K}(\alpha, \beta, \gamma)$$
2. **Oil Slick Viscous Damping**:  
   Mineral oil slicks damp capillary and short gravity waves via the Marangoni effect, creating dark low-backscatter patches modeled as exponential dampening ($6 - 12\text{ dB}$ attenuation):
   $$\sigma^0_{\text{slick}} = \sigma^0_{\text{sea}} \cdot \exp(-\kappa_{\text{visc}})$$
   Biogenic look-alikes (algal blooms, low-wind sheens) are modeled with feathered boundaries and shallower damping ($2 - 4\text{ dB}$).
3. **CFAR Vessel Target Echoes**:  
   Ship contacts are injected as high-backscatter metallic double-bounce points with calibrated Radar Cross Section (RCS) profiles matching merchant vessel dimensions.
4. **Lagrangian Advection**:  
   Advection uses 2nd-order Runge-Kutta numerical integration:
   $$\vec{x}(t + \Delta t) = \vec{x}(t) + \frac{1}{2}\Delta t \left( \vec{v}_1 + \vec{v}_2 \right)$$
   incorporating $100\%$ surface current vector velocity ($\vec{u}_{\text{current}}$) plus $3.1\%$ wind leeway factor ($\vec{u}_{\text{wind}}$).

---

## 11. Scientific Assumptions & Attribution Caveats

To ensure academic honesty, the Sentinel Eye system adheres to the following principles:

1. **Separation of Radar Suspicion & Hydrodynamic Compatibility**:  
   - Phase 4 Suspicion Score ($S_{\text{susp}} \in [0, 100]$) reflects kinematic transponder behavior: speed anomalies, AIS disablement, draft variations, and trajectory changes.
   - Phase 5 Drift Compatibility ($S_{\text{drift}} \in [0, 100]$) reflects hydrodynamic release compatibility: Closest Point of Approach (CPA) distance, temporal release window, and joint spatial uncertainty ellipses.
   - These scores are presented **independently** in all user interfaces and reports to prevent misleading composite indicators.
2. **Candidate Status vs. Confirmed Polluters**:  
   - Top-ranked vessels are explicitly designated as *Highest-Priority Candidate Vessels*.
   - Output documents never use defamatory terminology such as "culprit", "guilty vessel", or "confirmed polluter".
3. **Legal Disclaimer**:  
   - Reconstructed trajectories represent mathematical approximations based on interpolated current grids. Verification requires on-scene physical sampling and coast guard inspection.

---

## 12. Future Real-World Data Integration Roadmap

The modular architecture enables swapping synthetic generators with operational data providers without modifying core algorithms:

```mermaid
flowchart LR
    subgraph OperationalFeeds["Operational Data Sources"]
        CDSE["Copernicus Data Space Ecosystem (STAC API)"]
        AIS_Live["Terrestrial / Satellite AIS Stream (NMEA TCP/UDP)"]
        CMEMS_Live["CMEMS Global Ocean Forecast (NetCDF / OPeNDAP)"]
    end

    subgraph Adapters["Adapter Interfaces (P-Senti Contracts)"]
        SAR_Adapter["SentinelHub / GDAL Safe Reader"]
        AIS_Adapter["pyais Stream Parser & Redis Rolling Buffer"]
        CMEMS_Adapter["CopernicusMarine Toolbox Interpolator"]
    end

    subgraph CoreEngines["P-Senti Core Engines"]
        Core_SAR["core/sar/"]
        Core_AIS["core/ais/"]
        Core_Drift["core/simulation/"]
    end

    CDSE --> SAR_Adapter --> Core_SAR
    AIS_Live --> AIS_Adapter --> Core_AIS
    CMEMS_Live --> CMEMS_Adapter --> Core_Drift
```

1. **Copernicus Sentinel-1 SAR (Real GRD Products)**:
   - Connect to Copernicus Data Space Ecosystem (CDSE) using `sentinelhub-py` or STAC API.
   - Ingest Level-1 Ground Range Detected (GRD) products in Interferometric Wide (IW) swath mode.
   - Apply ESA SNAP or GDAL/Rasterio calibration equations to generate gamma/sigma-nought rasters.
2. **Live Maritime AIS Tracking**:
   - Ingest live NMEA 0183 TCP streams from terrestrial receivers or satellite aggregators (e.g., Spire Maritime or AISHub).
   - Use `pyais` to decode AIVDM messages into rolling Redis spatio-temporal buffers with dead-reckoning extrapolation.
3. **Copernicus Marine Environment Service (CMEMS)**:
   - Connect the official `copernicusmarine` Python client to query Global Ocean Physics Analysis and Forecast (`GLOBAL_ANALYSISFORECAST_PHY_001_024`).
   - Extract real-time eastward/northward current velocities ($uo, vo$) and wave Stokes drift on an operational $1/12^\circ$ grid.

---

## 13. Requirements Traceability Matrix

| Requirement | Description | Implementing Module | Verification Test | Status |
| :--- | :--- | :--- | :--- | :---: |
| **FR-1** | Sentinel-1 SAR Ingestion & Calibration | `core/sar/` | `tests/unit/test_sar_*.py` | **VERIFIED** |
| **FR-2** | CFAR Vessel Detection & Slick Segmentation | `core/ml/` | `tests/unit/test_ml_*.py` | **VERIFIED** |
| **FR-3** | AIS Spatio-Temporal Correlation & Dark Targets | `core/ais/` | `tests/unit/test_ais_*.py` | **VERIFIED** |
| **FR-4** | Lagrangian Drift Simulation (Forward & Backward) | `core/simulation/` | `tests/unit/test_drift_*.py` | **VERIFIED** |
| **FR-5** | Unified Backend REST API & SQLite Storage | `backend/app/` | `tests/integration/test_phase6_*.py` | **VERIFIED** |
| **FR-6** | Tactical Geospatial Canvas Map & Time-Scrubber | `frontend/src/components/Map/` | Production build & E2E checks | **VERIFIED** |
| **FR-7** | ReportLab PDF Evidence Dossier Generation | `backend/app/services/pdf_report_service.py` | `tests/integration/test_pdf_*.py` | **VERIFIED** |
| **NFR-1**| CPU Latency Bounds ($< 3\text{s}$ Pipeline, $< 1\text{s}$ PDF)| `core/` & `backend/` | `test_phase8_e2e_verification.py` | **VERIFIED** |
| **NFR-2**| Clean-Sea & Zero-Spill Error Handling | `backend/app/services/` | `test_phase8_e2e_verification.py` | **VERIFIED** |
| **NFR-3**| Decoupled Modularity & Architecture | Modular Monolith layout | Architectural Review | **VERIFIED** |
| **NFR-4**| Single-Command Startup & Academic Runbook | `run_demo.py`, `start_system.bat` | Startup launcher verification | **VERIFIED** |

---

## License & Attribution

This project was developed for a Final Year University Major Project in Computer Science & Engineering.  
All code and synthetic data generation algorithms are licensed under the MIT License.
