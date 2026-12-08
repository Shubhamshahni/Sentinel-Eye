<div align="center">

# 🛰️ SENTINEL EYE

### AI-Assisted Oil Spill Detection & Maritime Surveillance

An intelligent maritime monitoring prototype combining satellite radar imagery, vessel tracking, and ocean drift simulation to identify potential oil spills and rank associated vessel candidates.

<br/>

![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-20232A?style=for-the-badge&logo=react&logoColor=61DAFB)
![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?style=for-the-badge&logo=typescript&logoColor=white)

**Final Year Major Project · Version 1.0**

[Features](#-key-features) · [Architecture](#-system-architecture) · [Setup](#-getting-started) · [Limitations](#-important-notice)

</div>

---

## 🌊 Overview

Oil spills are difficult to detect and trace using satellite imagery alone.

**Sentinel Eye** addresses this challenge through an integrated analytical workflow that:

- Detects potential oil spills using SAR imagery.
- Identifies vessels and correlates them with AIS tracking data.
- Simulates ocean drift to estimate possible spill origins.
- Ranks vessel candidates using explainable scoring.
- Generates interactive visualizations and PDF evidence reports.

The goal is to support maritime investigation through multiple sources of evidence, not automatically determine responsibility.

## ⚡ Key Features

| Module | Capabilities |
|---|---|
| 🛰️ SAR Analysis | Image preprocessing, speckle filtering, oil slick segmentation and vessel detection |
| 🚢 AIS Correlation | Vessel matching, temporal analysis and potential dark vessel identification |
| 🌊 Drift Simulation | Forward and backward ocean drift modelling using RK2 integration |
| 🎯 Candidate Ranking | Separate vessel suspicion and drift compatibility scores |
| 🗺️ Interactive Dashboard | Geospatial visualization, detection layers and timeline controls |
| 📄 Evidence Reports | Automatically generated, multi-page PDF investigation reports |

## 🏗️ System Architecture

```mermaid
flowchart TD
    A[SAR Satellite Imagery] --> B[SAR Preprocessing]
    B --> C[Oil Spill & Vessel Detection]

    C --> D[AIS Correlation]
    C --> E[Ocean Drift Simulation]

    F[AIS Tracking Data] --> D
    G[Ocean Current & Wind Data] --> E

    D --> H[Vessel Candidate Ranking]
    E --> H

    H --> I[FastAPI Backend]
    I --> J[React Dashboard]
    I --> K[PDF Evidence Report]
```

## 🛠️ Tech Stack

| Component | Technologies |
|---|---|
| Backend | Python, FastAPI, Pydantic |
| Frontend | React, TypeScript, Vite, Tailwind CSS |
| Image Processing | NumPy, SciPy, Pillow |
| Geospatial Data | GeoJSON, custom Canvas/SVG rendering |
| Storage | SQLite, JSON, file-based storage |
| Reporting | ReportLab |
| Testing | Pytest |

## 🚀 Getting Started

### Prerequisites

- Python 3.12+
- Node.js and npm
- Git

### 1. Clone the repository

```bash
git clone https://github.com/Shubhamshahni/Sentinel-Eye.git
cd Sentinel-Eye
```

### 2. Set up the backend

```bash
python -m venv .venv

# Windows
.venv\Scripts\activate

pip install -r requirements.txt
```

### 3. Install frontend dependencies

```bash
cd frontend
npm install
cd ..
```

### 4. Launch Sentinel Eye

**Windows:**

```bash
start_system.bat
```

**Cross-platform:**

```bash
python run_demo.py
```

### 5. Open the dashboard

| Service | Address |
|---|---|
| 🗺️ Dashboard | http://127.0.0.1:5173 |
| ⚙️ API Documentation | http://127.0.0.1:8000/docs |
| 💚 System Health | http://127.0.0.1:8000/api/v1/health |

## 🧪 Demonstration Scenarios

**Strait of Malacca**

A synthetic maritime scenario featuring oil slicks, vessel detections, AIS correlations and potential dark vessel candidates.

**Coastal Patrol**

A synthetic coastal monitoring scenario featuring land masking, vessel detection and shoreline false-alarm handling.

## 🔬 Important Notice

> **Academic Prototype — Synthetic Data**

This project currently uses synthetic SAR imagery, AIS records and environmental data for demonstration and testing.

Detection results, vessel rankings and drift simulations are experimental. Suspicion and drift compatibility scores are investigative indicators, not probabilities of guilt or legal evidence.

Real-world deployment requires validation using operational satellite imagery, AIS feeds and oceanographic datasets.

## 🔮 Future Scope

- Integration with real Sentinel-1 satellite imagery.
- Live AIS data ingestion.
- Real-time ocean current and weather integration.
- Validation using real-world oil spill datasets.
- Improved ML-based spill segmentation and classification.

---

<div align="center">

### Built with curiosity, engineering and a little help from AI.

**Sentinel Eye · Academic Project · 2026**

</div>
