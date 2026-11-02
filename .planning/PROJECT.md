# P-Senti: Maritime Surveillance & Environmental Intelligence System

## 1. Project Overview & Vision
**P-Senti** is an end-to-end maritime surveillance and ocean intelligence platform designed to monitor maritime domains using Sentinel-1 Synthetic Aperture Radar (SAR) imagery, automatic identification system (AIS) telemetry, and oceanographic data (CMEMS). The system automates satellite data ingestion, radiometrical SAR preprocessing, AI-driven vessel detection, oil spill / slick segmentation, "dark vessel" identification, and ocean current drift simulation, presenting situational awareness through an interactive geospatial dashboard.

## 2. Core Problem Statement
Modern maritime operations face critical challenges:
1. **Dark Vessels (Illegal Maritime Activity):** Vessels involved in illegal fishing, smuggling, or sanctions evasion intentionally turn off AIS transponders to evade terrestrial/satellite radar monitoring.
2. **Marine Pollution (Oil Spills):** Accidental and intentional oil discharges devastate marine ecosystems; rapid detection and trajectory forecasting are essential for containment.
3. **Complex Radar Processing:** Sentinel-1 C-band SAR data requires specialized radiometric calibration, speckle filtering, and georeferencing before it can be parsed by computer vision models.
4. **Disjointed Systems:** Satellite imagery, vessel tracking streams, and ocean current forecasts are rarely synthesized into a single real-time, interactive intelligence interface.

## 3. System Architecture & Modules

```
       +-------------------------------------------------------------+
       |                        Data Sources                         |
       |  - Sentinel-1 SAR (SAFE / GeoTIFF / NetCDF)                 |
       |  - AIS Historical / Live Telemetry (CSV / GeoJSON / API)    |
       |  - CMEMS Ocean Current Vectors (NetCDF)                     |
       +------------------------------+------------------------------+
                                      |
                                      v
       +-------------------------------------------------------------+
       |                SAR Ingestion & Preprocessing                |
       |  - Radiometric Calibration (Sigma0 calculation)             |
       |  - Speckle Filtering (Lee / Enhanced Lee / Frost / Boxcar)  |
       |  - Georeferencing, Tiling & Dynamic Contrast Stretching     |
       +------------------------------+------------------------------+
                                      |
                    +-----------------+-----------------+
                    |                                   |
                    v                                   v
       +-------------------------+         +-------------------------+
       | Vessel Detection Engine |         |  Oil Spill Segmentation |
       |  - Deep Learning Model  |         |  - Deep Learning Model  |
       |  - Bounding Box & Conf  |         |  - Binary Slick Masks   |
       +------------+------------+         +------------+------------+
                    |                                   |
                    v                                   v
       +-------------------------+         +-------------------------+
       |     AIS Correlation     |         | Ocean Drift Simulation  |
       |  - Spatial-Temporal Join|         |  - Lagrangian Particle  |
       |  - Dark Vessel Flagging |         |  - Trajectory Forecast  |
       +------------+------------+         +------------+------------+
                    |                                   |
                    +-----------------+-----------------+
                                      |
                                      v
       +-------------------------------------------------------------+
       |                  FastAPI Backend & Storage                  |
       |  - SQLite / SpatiaLite Geospatial Index & Metadata Store    |
       |  - REST Endpoints & WebSocket Telemetry Stream              |
       |  - File & Raster Tile Provider (GeoJSON / PNG / COG)        |
       +------------------------------+------------------------------+
                                      |
                                      v
       +-------------------------------------------------------------+
       |              Interactive Geospatial Dashboard               |
       |  - React + Vite + Tailwind CSS                              |
       |  - MapLibre GL / Leaflet Interactive Map View               |
       |  - Dual Layering: SAR Intensity, AIS Overlays, Oil Slicks   |
       |  - Detection Alerts, Vessel Inspector & Drift Timeline      |
       +-------------------------------------------------------------+
```

## 4. Technology Stack

- **Backend & Core Engine:**
  - Python 3.10+
  - FastAPI, Uvicorn, Pydantic (Async REST & Streaming APIs)
  - GDAL, Rasterio, Shapely, GeoPandas, Xarray, NetCDF4 (Geospatial & SAR processing)
  - NumPy, SciPy, OpenCV-Python (Image processing & speckle filters)
- **Machine Learning & AI:**
  - PyTorch / Torchvision / Ultralytics (Ship detection & Oil spill segmentation)
  - Pretrained / fine-tuned deep learning architectures (e.g., YOLO / Faster-RCNN for vessels, U-Net / DeepLab for slicks)
- **Data Persistence:**
  - SQLite with SpatiaLite / GeoJSON metadata storage
  - Local filesystem directory structure for raster tiles, GeoTIFFs, and prediction masks
- **Frontend Dashboard:**
  - React 18+ (Vite, TypeScript / modern ES)
  - Tailwind CSS + Lucide Icons (Clean, responsive dark-mode surveillance UI)
  - MapLibre GL / Leaflet (Geospatial visualization, vector tiles, interactive overlays)
- **Tooling & Environment:**
  - Git version control
  - Python virtual environment (`.venv`)
  - Testing via Pytest
