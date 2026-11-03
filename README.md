# P-Senti: Sentinel Eye v1.0

> **Full-Stack Maritime Surveillance & Ocean Intelligence System**

P-Senti is an end-to-end maritime intelligence platform fusing multi-source remote sensing data:
- **Sentinel-1 SAR**: Synthetic Aperture Radar calibrated backscatter for all-weather vessel detection and oil spill segmentation.
- **AIS (Automatic Identification System)**: Terrestrial and satellite ship tracking data.
- **Dark Vessel Detection**: Spatial-temporal correlation isolating non-broadcasting radar contacts against AIS transponder feeds.
- **CMEMS Ocean Current Drift**: Hydrodynamic modeling (Copernicus Marine Service) simulating oil spill slick trajectory diffusion.

---

## 🏛️ System Architecture

P-Senti is architected as a decoupled, modular monolith:
```
P-Senti/
├── backend/                  # FastAPI Application Services & Endpoints
│   └── app/
│       ├── api/v1/           # Versioned REST API routes (health, sar, ais, drift, etc.)
│       ├── core/             # Configuration, logging, exception handlers
│       └── main.py           # Application entrypoint with CORS & lifecycle handlers
├── core/                     # Domain Processing Engines & Contracts
│   ├── contracts/            # Standardized Pydantic schemas (SAR, AIS, CMEMS, Detections)
│   ├── sar/                  # Sentinel-1 ingestion, calibration, speckle filtering
│   ├── ais/                  # AIS feed parsing, interpolation, spatial indexing
│   ├── cmems/                # Ocean surface current velocity grid ingestion
│   ├── ml/                   # ML detection and segmentation pipelines
│   └── simulation/           # Lagrangian drift trajectory simulator
├── frontend/                 # React + TypeScript + Vite Maritime Operations Dashboard
├── data/                     # Raw, processed, and test fixture datasets
│   ├── raw/                  # Downloaded raw SAR granules, AIS dumps, CMEMS NetCDF
│   ├── processed/            # Calibrated GeoTIFFs, parquet tables, slick masks
│   └── sample/               # Lightweight mock fixtures for tests and offline dev
└── .planning/                # GSD Project specifications, roadmap, and phase execution plans
```

---

## 🗺️ 8-Phase Development Roadmap

| Phase | Description | Status |
|---|---|---|
| **Phase 1** | **Project Scaffolding, Environment & Ingestion Foundation** | **In Progress** |
| Phase 2 | Sentinel-1 SAR Preprocessing Engine (Calibration & Adaptive Filtering) | Queued |
| Phase 3 | ML Detection Engine: Vessel Detection & Oil Spill Segmentation | Queued |
| Phase 4 | AIS Correlation & Dark Vessel Identification | Queued |
| Phase 5 | Ocean Drift Trajectory Simulation (CMEMS Integration) | Queued |
| Phase 6 | FastAPI Backend Services & Geospatial Persistence | Queued |
| Phase 7 | Interactive Surveillance Web Dashboard (MapLibre / Leaflet) | Queued |
| Phase 8 | End-to-End System Integration, Verification & Documentation | Queued |

---

## 🚀 Quickstart & Setup

### Prerequisites
- Python 3.12.10+
- Node.js 18+ / npm

### 1. Python Environment Setup
```powershell
# Create virtual environment (if not already created)
python -m venv .venv

# Activate virtual environment
.\.venv\Scripts\Activate.ps1

# Install core dependencies
pip install -r requirements.txt
```

### 2. Configure Environment
```powershell
Copy-Item .env.example .env
```

### 3. Running Backend Service
```powershell
uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```
API Documentation will be available at:
- Swagger UI: `http://localhost:8000/docs`
- Redoc: `http://localhost:8000/redoc`
- Health check: `http://localhost:8000/api/v1/health`

### 4. Running Frontend
```bash
cd frontend
npm install
npm run dev
```
Dashboard will be available at: `http://localhost:5173`

---

## 🧪 Testing
```powershell
pytest
```
