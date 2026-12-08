<div align="center">

# Sentinel Eye (`P-Senti`)

**Autonomous Maritime Surveillance, Dark Vessel Interdiction & Ocean Oil Spill Intelligence**  
*Final Year Major Project · Milestone v1.0*

<p>
  <img src="https://img.shields.io/badge/Status-Operational-10b981?style=flat-square" alt="System Status" />
  <img src="https://img.shields.io/badge/Python-3.12.10-3776ab?style=flat-square&logo=python&logoColor=white" alt="Python" />
  <img src="https://img.shields.io/badge/FastAPI-0.115-009688?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/React_18-TypeScript_5-61dafb?style=flat-square&logo=react&logoColor=black" alt="React" />
  <img src="https://img.shields.io/badge/Tests-327_Passing-22c55e?style=flat-square&logo=pytest&logoColor=white" alt="Tests" />
  <img src="https://img.shields.io/badge/PDF-ReportLab_5.1-ef4444?style=flat-square" alt="ReportLab" />
  <img src="https://img.shields.io/badge/License-MIT-64748b?style=flat-square" alt="License" />
</p>

<p>
  <a href="#architecture">Architecture</a> •
  <a href="#quick-start">Quick Start</a> •
  <a href="#canonical-scenarios">Scenarios</a> •
  <a href="#benchmarks--verification">Benchmarks</a> •
  <a href="#deep-dive-reference">API & Viva Runbook</a>
</p>

</div>

---

> [!IMPORTANT]
> **Academic Prototype & Synthetic Data Notice**  
> All SAR rasters, AIS feeds, and CMEMS current grids used in demonstrations are **physics-based synthetic datasets** (K-distribution speckle, Marangoni oil damping, RK2 advection). Spatio-temporal correlations, CPA metrics, and drift scores identify **candidate vessels for inspection**—they do not constitute legal proof of guilt, and the presumption of innocence applies to all vessels.

---

## Core Capabilities

| Pillar | What It Does |
| :--- | :--- |
| **SAR Remote Sensing** | Calibrates C-band backscatter (0), applies 77 Enhanced Lee filtering, detects ships via Two-Parameter CFAR, and segments oil slicks vs. biogenic look-alikes. |
| **Dark Vessel Engine** | Correlates radar targets against interpolated AIS telemetry, flagging non-broadcasting contacts as `POTENTIAL_DARK_VESSEL` and computing kinematic suspicion ($S_{\text{susp}}$). |
| **Lagrangian Drift (RK2)** | Simulates forward dispersion (+12h) and backward release envelopes (-4h) using ocean currents plus $3.1\%$ wind leeway to compute drift compatibility ($S_{\text{drift}}$) and CPA. |
| **Tactical Dashboard** | Zero-dependency React + Canvas geospatial interface with radar/ML layer toggles, interactive drift time-scrubber (-4h+12h), and forensic target inspector. |
| **PDF Evidence Dossiers** | Compiles 3-page, watermarked forensic reports via ReportLab 5.1 (`NumberedCanvas`) with side-by-side radar imagery, attribution matrices, and legal disclaimers. |

---

## Architecture

```mermaid
flowchart LR
    subgraph P1_3["Phases 1–3 · SAR & Detection"]
        SAR["SAR Granules / ARD"] --> Cal["Multilook + Lee Filter<br/>Calibrated σ⁰ (dB)"]
        Cal --> CFAR["CFAR Ship Detector"]
        Cal --> Otsu["Slick Segmentation"]
    end

    subgraph P4_5["Phases 4–5 · AIS & Drift"]
        CFAR & AIS["AIS Telemetry"] --> Corr["AIS Correlator<br/>Dark Vessels & S_susp"]
        Otsu & CMEMS["CMEMS Currents + Wind"] --> RK2["Lagrangian RK2<br/>-4h Origin / +12h Forecast"]
        Corr & RK2 --> CPA["CPA Matcher<br/>Drift Score (S_drift)"]
    end

    subgraph P6_8["Phases 6–8 · API, UI & Evidence"]
        CPA --> Orch["Orchestrator<br/>SQLite + GeoJSON/PNG Cache"]
        Orch --> API["FastAPI Gateway<br/>(19 Endpoints)"]
        API --> UI["React 18 + TS<br/>Tactical Canvas Map"]
        API --> PDF["ReportLab 5.1<br/>PDF Dossier Engine"]
    end


Tech Stack
Layer
Technologies
Backend & API
Python 3.12.10, FastAPI 0.115, Uvicorn, Pydantic v2, SQLite 3
Science & Imaging
NumPy 2.2, SciPy 1.15, Pillow 11.1 (8-bit radar PNGs)
Frontend
React 18.3, TypeScript 5.5, Vite 5.4, TailwindCSS 3.4, Lucide React, Custom 2D Canvas/SVG Projection
Reporting & QA
ReportLab 5.1 (Platypus + two-pass NumberedCanvas), Pytest 8.3 (327 tests)

Quick Start
1. Install Dependencies



Bash
git clone [https://github.com/your-org/P-Senti.git](https://github.com/your-org/P-Senti.git)
cd P-Senti

# Backend
python -m venv .venv
.venv\Scripts\activate          # Windows (Linux/macOS: source .venv/bin/activate)
pip install -r requirements.txt

# Frontend
cd frontend && npm install && npm run build && cd ..


2. Launch (Single Command)



Bash
python run_demo.py              # Cross-platform launcher
# or on Windows:
start_system.bat


--no-browser — Skip auto-opening the browser
--backend-only / --frontend-only — Run a single service
--port <PORT> / --frontend-port <PORT> — Override default ports (8000 / 5173)
3. Access Endpoints
Service
URL
Tactical Dashboard
http://127.0.0.1:5173
Swagger API Docs
http://127.0.0.1:8000/docs
Health Telemetry
http://127.0.0.1:8000/api/v1/health

Canonical Scenarios
Attribute
Scenario A: strait_of_malacca_spill
Scenario B: coastal_patrol
Region
One Fathom Bank, Strait of Malacca ($101.0^\circ\text{–}101.4^\circ\text{E},\ 2.7^\circ\text{–}3.1^\circ\text{N}$)
Malacca Coastline & Shoals ($101.2^\circ\text{–}101.6^\circ\text{E},\ 2.5^\circ\text{–}2.9^\circ\text{N}$)
Profile
Heavy shipping lane with illicit nighttime bilge discharge
Routine coastal patrol with high-backscatter land topography
Detections
2 slicks (14.8km2 mineral oil + 3.2km2 biogenic look-alike) · 6 vessels (5 AIS + 1 dark)
0 slicks (clean sea) · Land pixels masked to suppress shoreline false alarms
Key Output
Top candidate SYN_MT_OCEAN_PIONEER (CPA=0.42km, $S_{\text{susp}}=78\%$, $S_{\text{drift}}=92\%$)
Clean-sea zero-error pipeline handling & verification PDF dossier

Benchmarks & Verification
All stages run on standard CPU hardware with zero GPU dependency, passing 327 / 327 automated tests (24.34s).
Stage
Target (NFR-1)
Measured
Margin
SAR Multilooking & Lee Filtering
<500ms
112.4 ms
4.4 faster
CFAR & Otsu Slick Segmentation
<500ms
128.6 ms
3.9 faster
AIS Spatio-Temporal Correlation
<100ms
18.2 ms
5.5 faster
Lagrangian RK2 Drift Advection
<500ms
84.3 ms
5.9 faster
Full 5-Stage Investigation
<3000ms
442.2 ms
6.8 faster
ReportLab PDF (Cold / Cached)
<1000ms / <50ms
664.2 ms / 0.8 ms
1.5 / 62.5
Frontend Production Build
<10s
2.58 s
3.8 faster




Bash
pytest tests/ -v                                                        # Full suite (327 tests)
pytest tests/integration/test_phase8_e2e_verification.py -v             # E2E integration checks


Deep-Dive Reference
Step
Action
Expected Result
1
Run python run_demo.py or start_system.bat
Pre-flight checks pass; Uvicorn + Vite start; dashboard opens.
2
Check top-right SystemStatusBadge
Reads SYSTEM READY with 5/5 engines (sar, detection, ais, cmems, storage).
3
Select Strait of Malacca Major Oil Discharge
SAR sensor metadata and geographic bounds load in header.
4
Click [+ Run Investigation] (wind: 5.0m/s @ 240)
5-stage pipeline completes in <500ms.
5
Toggle Raw Radar vs. ML Detection Overlay
Georeferenced radar underlay, slick polygons, and vessel pins render smoothly.
6
Scrub drift timeline (-4h+12h) or click Play
Amber backward origin envelope meets vessel tracks; cyan forward vectors project dispersion.
7
Inspect SYN_MT_OCEAN_PIONEER in IntelligenceDrawer
Displays separated $S_{\text{susp}}=78.0\%$, $S_{\text{drift}}=92.0\%$, CPA=0.42km, and narrative.
8
Click [Evidence Dossier] → [Download PDF]
Downloads 3-page watermarked ReportLab PDF with imagery and disclaimers.
9
Switch to Coastal Patrol (Clean Sea) and re-run
Land masking prevents false alarms; exports clean-sea verification PDF.


Subsystem
Method
Endpoint
Description
Health
GET
/api/v1/health
Subsystem readiness & diagnostics
Scenes
GET
/api/v1/scenes
List discovered SAR scenes


GET
/api/v1/scenes/{scene_id}
Detailed scene metadata


GET
/api/v1/scenes/{scene_id}/preview
8-bit false-color radar preview PNG
Detections
POST
/api/v1/detections/run
Run CFAR vessel & slick segmentation


GET
/api/v1/detections/{id}/spills
Segmented slicks (GeoJSON)


GET
/api/v1/detections/{id}/vessels
Extracted vessels (GeoJSON)


GET
/api/v1/detections/{id}/overlay
Detection overlay PNG
AIS
POST
/api/v1/correlation/run
Correlate radar targets with AIS


GET
/api/v1/correlation/{id}/correlated
Matched AIS vessels (GeoJSON)


GET
/api/v1/correlation/{id}/dark_vessels
Uncorrelated dark vessels (GeoJSON)
Drift
POST
/api/v1/drift/simulate
Run RK2 forward & backward drift


GET
/api/v1/drift/{id}/trajectories
Drift vectors (GeoJSON)


GET
/api/v1/drift/{id}/compatibility
Candidate origin envelopes (GeoJSON)
Investigations
POST
/api/v1/investigations/run
Execute unified 5-stage bundle


GET
/api/v1/investigations
List SQLite investigation catalog


GET
/api/v1/investigations/{id}
Complete investigation manifest JSON


GET
/api/v1/investigations/{id}/layers/{name}
Stream GeoJSON layer (7 available)


GET
/api/v1/investigations/{id}/images/{name}
Stream preview or overlay PNG


GET
/api/v1/investigations/{id}/report.pdf
Download 3-page ReportLab PDF dossier


DELETE
/api/v1/investigations/{id}
Delete manifest, DB row, and cache

Radar Speckle (K-Distribution): 0K(,,) combining gamma-distributed sea swell with Rayleigh coherent speckle.
Marangoni Viscous Damping: slick0=sea0(-visc) with 6–12dB attenuation for mineral oil vs. 2–4dB feathered damping for biogenic look-alikes.
Lagrangian Advection (RK2): x(t+t)=x(t)+12t(v1+v2) combining $100\%$ surface currents (ucurrent) and $3.1\%$ wind leeway (uwind).
Decoupled Scoring: Kinematic transponder suspicion (Ssusp[0,100]) and hydrodynamic drift compatibility (Sdrift[0,100]) are always reported separately—never collapsed into an opaque guilt score.
Operational Data Adapters (Drop-in Swaps)
Sentinel-1 SAR: Copernicus Data Space Ecosystem (CDSE) STAC API / sentinelhub-py → Level-1 GRD IW products calibrated via ESA SNAP or GDAL.
Live AIS: NMEA 0183 TCP/UDP feeds (Spire Maritime / AISHub) decoded via pyais into rolling Redis buffers.
CMEMS Currents: copernicusmarine Python client querying GLOBAL_ANALYSISFORECAST_PHY_001_024 (1/12 grid).
Traceability Matrix
ID
Requirement
Module
Status
FR-1
SAR Ingestion & Calibration
core/sar/
Verified
FR-2
CFAR Vessel & Slick Segmentation
core/ml/
Verified
FR-3
AIS Correlation & Dark Targets
core/ais/
Verified
FR-4
Forward & Backward RK2 Drift
core/simulation/
Verified
FR-5
REST API & SQLite Persistence
backend/app/
Verified
FR-6
Tactical Canvas Map & Scrubber
frontend/src/components/Map/
Verified
FR-7
ReportLab PDF Evidence Dossier
backend/app/services/pdf_report_service.py
Verified
NFR-1–4
CPU Latency, Clean-Sea Safety, Modularity, One-Command Launch
core/, backend/, run_demo.py
Verified


