# Phase 4: AIS Correlation & Dark Vessel Identification

## 1. Executive Summary & Objective

The objective of **Phase 4 (AIS Correlation Engine)** is to deliver a lightweight, scientifically defensible spatio-temporal correlation engine for **Sentinel Eye v1.0 (P-Senti)**.

Phase 4 fuses radar-derived vessel targets and oil spill segmentations (`SARSceneDetections` from Phase 3) with maritime Automatic Identification System (AIS) broadcast telemetry to establish maritime domain awareness:
1. **AIS Telemetry Ingestion & Track Assembly:** Ingest, clean, and validate historical and synthetic AIS broadcast feeds, grouping sequential reports into chronological vessel tracks with kinematic sanity checks.
2. **Temporal Mismatch Gate & Defense:** Detect and report temporal mismatches when real-world datasets have disjoint time horizons (such as historical AIS from Jan 1, 2025 vs. Sentinel-1 SAR acquisition from Sept 7, 2026). Ensure the system explicitly reports mismatches and **never manufactures false vessel attribution from disjoint telemetry**.
3. **Spatio-Temporal Track Interpolation & Uncertainty Modeling:** Project vessel positions, Course Over Ground (COG), Speed Over Ground (SOG), and estimated headings to the exact second of SAR scene acquisition. Distinguish true interpolation from extrapolation, estimate positional uncertainty dynamically based on reporting intervals and elapsed duration, enforce strict dead-reckoning limits ($\le 15\text{ min}$), and flag stale tracks.
4. **Spatial-Kinematic Correlation:** Match SAR vessel detections against interpolated AIS transponder positions using distance gating, bipartite association, and heading/dimension plausibility cross-checks (accounting for the $180^\circ$ radar heading ambiguity).
5. **Calibrated Dark Vessel Classification:** Classify targets into an evidence-based hierarchy that avoids unsupported accusations:
   - `COOPERATIVE_VESSEL`: Valid radar-AIS association.
   - `POTENTIAL_DARK_VESSEL`: Radar target with no AIS association within the search threshold.
   - `SUSPECTED_DARK_VESSEL`: Stronger supporting evidence of non-cooperation when adequate AIS receiver coverage and vessel characteristics (e.g., SOLAS-mandated size) are present.
   - `UNVERIFIED_RADAR_TARGET`: Low-confidence radar detection lacking AIS (suppressing clutter false accusations).
   - `UNMATCHED_AIS_GHOST`: AIS transponder report present inside scene extent without a corresponding radar detection.
   - **Coverage-Dependent Confirmation Rule:** Only permit a confirmed dark-vessel classification if independent AIS receiver coverage and dataset completeness evidence support it. If coverage information is unavailable, explicitly report that dark-vessel status cannot be confirmed.
6. **Multi-Factor Suspicion Scoring & Polluter Ranking:** Compute explainable, transparent suspicion scores ($0-100$) for vessels in proximity to detected oil spills based on spatial distance, trajectory alignment, transponder status, and vessel cargo capability. The score strictly represents **investigative priority**, not probability of guilt:
   - Unknown vessel capability remains explicitly `UNKNOWN` (never guessed).
   - Missing AIS data is not assumed to be deliberate non-compliance.
   - Look-alike spill regions receive reduced scoring influence.
   - Attribution remains preliminary; Phase 5 drift modeling is explicitly noted as mandatory for hydrodynamic source assessment.
7. **Decoupled Synthetic Fixture Generation:** Provide realistic synthetic AIS demonstration datasets with known challenge cases (matched, unmatched, missing-record/silent-gap, and temporally mismatched). Keep synthetic fixture generation strictly separated from inference and evaluation: the inference engine never accesses SAR ground truth or reads detector outputs to manufacture guaranteed matches.

---

## 2. Technical Direction & Academic Prototype Constraints

In alignment with the **academic prototype objective** and the **~6.5 hours remaining development budget**, Phase 4 strictly adheres to:
- **Lightweight, Vectorized Geodesics:** Rely on pure Python/NumPy vectorized spherical calculations (`haversine_distance`, spherical linear interpolation) and SciPy spatial algorithms (`scipy.spatial.distance_matrix`, linear sum assignment) avoiding heavy geospatial databases at the core engine level.
- **Zero Heavy External Dependencies:** Fully execute within the existing virtual environment using already installed packages (`numpy`, `scipy`, `pydantic`, `fastapi`, `pytest`).
- **Strict Ground-Truth & Detector Decoupling:** Algorithmic correlation operates blindly on its inputs (`SARSceneDetections` + `AISTrack` sequences). Synthetic demo tracks are generated as independent offline fixtures, explicitly tagged with `is_synthetic = True` and labeled `SYNTHETIC_DEMO`.
- **Explainability Over Black-Box Scoring:** Suspicion scoring is decomposed into transparent sub-factors (Proximity, Alignment, Compliance/Reporting, Vessel Profile) with clear reasoning strings; no uninterpretable black-box ML classifiers for attribution.
- **Scientific Presumption of Innocence:** High suspicion indicates physical proximity and kinematic plausibility only; the system explicitly outputs disclaimers that legal attribution requires hydrodynamic drift modeling (Phase 5) and chemical finger-printing.
- **Target Time Budget:** Total Phase 4 execution budget is **~1.75 hours (105 minutes)**, preserving **~4.75 hours** for Phases 5 through 8.

---

## 3. Critical Data Limitation & Provenance Defense

### The Reality of Temporal Discontinuity in Open Datasets
In real-world marine surveillance, open-source Sentinel-1 SAR imagery and open-source terrestrial AIS datasets rarely overlap without commercial services:
- The real sample AIS dataset is dated **January 1, 2025**.
- The real Sentinel-1 SAR acquisition scene is dated **September 7, 2026** (with canonical synthetic scenarios centered around **November 3, 2026**).

### Architectural Defense Mechanism: Temporal Mismatch Gate
Blindly running nearest-neighbor spatial matching between a 2026 radar image and a 2025 AIS record would manufacture wildly inaccurate, unethical, and scientifically fraudulent vessel attribution (attributing an oil spill in 2026 to a ship transiting those coordinates 614 days earlier).

To address this limitation rigorously:
1. **`TemporalMismatchDetector`:** Before correlation begins, the engine inspects the temporal span $[T_{\text{AIS, min}}, T_{\text{AIS, max}}]$ against the SAR scene acquisition timestamp $T_{\text{SAR}}$.
2. **Disjoint Window Interception:** If the temporal intersection $[T_{\text{SAR}} - \Delta t, T_{\text{SAR}} + \Delta t] \cap [T_{\text{AIS, min}}, T_{\text{AIS, max}}] = \emptyset$, the engine generates a structured `TemporalMismatchReport`:
   - Flags status as `TEMPORAL_WINDOW_DISJOINT`.
   - Records the exact temporal delta (e.g., `temporal_gap_days: 614.5`).
   - Aborts attribution with explicit diagnostic message: `"Attribution aborted: AIS records are disjoint from SAR acquisition. False attribution suppressed."`
3. **Decoupled Synthetic Fixtures for Demonstration:** Independent synthetic AIS datasets simulate realistic maritime traffic synchronized with the canonical scenarios, containing varied test cases:
   - Cooperative vessels with continuous reports.
   - Vessels with missing-record gaps (intermittent broadcasts).
   - Unmatched AIS vessels (outside radar detection or small craft).
   - Non-reporting vessels (potential dark vessels).
   - Disjoint/mismatched time feeds.
4. **Explicit Provenance Labeling:** Every record and report derived from synthetic data carries `is_synthetic = True` and `"provenance": "SYNTHETIC_DEMO"`.

---

## 4. Reusable Components from Phases 1, 2 & 3

Phase 4 builds directly on the contracts and modules delivered in earlier phases:
1. **Phase 1 Foundation (`core/contracts/ais_contract.py`, `core/ais/`):**
   - `AISRecord`: Pydantic model for single AIS telemetry broadcasts with MMSI, coordinates, SOG, COG, heading, vessel name, type, and callsign.
   - `AISTrack`: Chronological sequence of `AISRecord` with start/end time and point counts.
   - `LocalAISParser` (`core/ais/parser.py`): Ingestion for local CSV and JSON/NDJSON files with corrupt row filtering.
   - `AISValidator` (`core/ais/validator.py`): Validation for coordinate ranges, speeds, courses, and 9-digit MMSIs.
   - `haversine_distance` (`core/utils/geo.py`): Great-circle distance calculations in meters, kilometers, and nautical miles.
2. **Phase 2 Canonical Scenarios (`core/sar/synthetic/scenarios.py`):**
   - Canonical scenario parameters (`strait_of_malacca_spill`, `coastal_patrol`) used strictly as reference for independent synthetic AIS fixture creation—never read during inference.
3. **Phase 3 Unified Detections Contract (`core/contracts/detection_contract.py`):**
   - `SARSceneDetections`: Unified container holding `vessels: List[VesselDetection]`, `oil_spills: List[OilSpillPolygon]`, `detection_time`, `calculate_vessel_spill_distances()`, and GeoJSON export methods.
   - `VesselDetection`: Centroid coordinates (`location.lat`, `location.lon`), `confidence`, `estimated_length_m`, `estimated_heading_deg`, and `bbox`.
   - `OilSpillPolygon`: Spill centroid (`centroid_geo`), surface area (`area_sq_km`), `severity`, and geometry.

---

## 5. Phase 4 Plan Breakdown

```mermaid
flowchart TD
    subgraph Wave 1: Ingestion, Validation & Spatio-Temporal Interpolation
        P01["Plan 04-01: AIS Ingestion Validation, Temporal Mismatch Gate & Track Interpolator"]
    end

    subgraph Wave 2: Spatial Association & Dark Vessel Classification
        P02["Plan 04-02: Spatial-Kinematic Association & Dark Vessel Identification"]
    end

    subgraph Wave 3: Suspicion Scoring & Integration Pipeline
        P03["Plan 04-03: Multi-Factor Suspicion Scoring, Polluter Ranking & Export Pipeline"]
    end

    P01 --> P02
    P02 --> P03
```

| Plan ID | Title | Wave | Scope Summary | Est. Time |
|---|---|---|---|---|
| **04-01** | AIS Ingestion Validation, Temporal Mismatch Gate & Track Interpolator | Wave 1 | Temporal mismatch detection & reporting, time-window track filtering ($T_{\text{SAR}} \pm 35\text{m}$), spherical linear interpolation, dead-reckoning extrapolation (strictly capped at $15\text{ min}$), dynamic positional uncertainty estimation, stale track flagging ($> 60\text{ min}$), independent synthetic AIS fixture generator with matched/unmatched/missing-record cases, unit tests | ~35 min |
| **04-02** | Spatial-Kinematic Association & Dark Vessel Identification | Wave 2 | Distance matrix computation, bipartite association matching ($D_{\text{gate}} \approx 1000\text{m}$), kinematic heading/COG cross-validation ($180^\circ$ radar ambiguity resolution), calibrated dark vessel classification (`COOPERATIVE_VESSEL`, `POTENTIAL_DARK_VESSEL`, `SUSPECTED_DARK_VESSEL`, `UNVERIFIED_RADAR_TARGET`, `UNMATCHED_AIS_GHOST`), coverage-dependent confirmation defense, unit tests | ~35 min |
| **04-03** | Multi-Factor Suspicion Scoring, Polluter Ranking & Export Pipeline | Wave 3 | Multi-factor explainable suspicion index ($0-100$: proximity, alignment, transponder status, vessel capability) representing **investigative priority**, neutral handling of unknown vessel capabilities, reduced scoring influence for look-alikes, preliminary attribution disclaimer requiring Phase 5 drift simulation, unified `AISCorrelationResult` export (`correlation.json`, `dark_vessels.geojson`), end-to-end integration tests | ~35 min |
| **Total** | **Phase 4 Implementation Budget** | | **Calibrated Academic Prototype Scope** | **~1.75 hours** |

---

## 6. Architecture & Data Flow

```mermaid
flowchart LR
    subgraph Inputs
        SAR["SARSceneDetections (Phase 3)"]
        AIS_DATA["AIS Telemetry (Real CSV / Synthetic Fixtures)"]
    end

    subgraph "Plan 04-01: Ingestion & Interpolation"
        GATE{"Temporal Mismatch Gate"}
        MM_REPORT["TemporalMismatchReport (Disjoint: Abort)"]
        FILTER["Temporal Window Filter (T_sar ± 35 min)"]
        INTERP["Spatio-Temporal Track Interpolator (with Uncertainty)"]
    end

    subgraph "Plan 04-02: Spatial Correlation"
        DIST_MAT["Spatial Distance Matrix"]
        BIPARTITE["Bipartite Association (Hungarian / Greedy)"]
        KINEMATIC["Kinematic Heading/COG Check (180° Symmetry)"]
        DARK_CLASS["Calibrated Dark Vessel Classifier"]
    end

    subgraph "Plan 04-03: Suspicion & Export"
        SCORER["Multi-Factor Suspicion Scorer (Investigative Priority)"]
        RANK["Polluter Priority Ranking"]
        EXPORT["GeoJSON & JSON Exporter"]
    end

    AIS_DATA --> GATE
    SAR --> GATE
    GATE -- Disjoint Dates --> MM_REPORT
    GATE -- Overlapping / Synced --> FILTER
    FILTER --> INTERP
    INTERP --> DIST_MAT
    SAR --> DIST_MAT
    DIST_MAT --> BIPARTITE
    BIPARTITE --> KINEMATIC
    KINEMATIC --> DARK_CLASS
    DARK_CLASS --> SCORER
    SAR --> SCORER
    SCORER --> RANK
    RANK --> EXPORT
```

---

## 7. Traceability to System Requirements

| Requirement | Description | Plan | Verification Method |
|---|---|---|---|
| **FR-3.1** | AIS Telemetry Parsing & Track Assembly | Plan 04-01 | Ingest CSV/JSON, filter corrupt rows, build chronological tracks |
| **FR-3.2** | Position Interpolation & Uncertainty Modeling | Plan 04-01 | Interpolate lat/lon/COG/SOG to SAR timestamp; output dynamic uncertainty estimates |
| **FR-3.3** | Spatio-Temporal Association & Matching | Plan 04-02 | Match SAR detections to AIS targets within distance threshold ($1000\text{m}$) |
| **FR-3.4** | Calibrated Dark Vessel Classification | Plan 04-02 | Classify into 5-tier hierarchy; prevent confirmed dark classification without coverage evidence |
| **FR-3.5** | Polluter Proximity & Suspicion Ranking | Plan 04-03 | Rank candidate vessels near slicks by investigative priority; dampen look-alikes |
| **NFR-1** | Performance & Scalability | All Plans | Correlation execution for 50 vessels in $< 200\text{ ms}$ on standard CPU |
| **NFR-2** | Scientific Integrity & Mismatch Defense | Plan 04-01 | Verify system detects 2025 vs 2026 mismatch and halts attribution |
| **NFR-3** | Decoupling & Downstream Readiness | Plan 04-03 | Export standardized GeoJSON layers ready for Phase 6 API & Phase 7 UI |

---

## 8. Acceptance Criteria & Quality Gates

1. **Temporal Mismatch Defense:**
   - Real January 2025 AIS evaluated against September 2026 SAR generates `TemporalMismatchReport(status='TEMPORAL_WINDOW_DISJOINT')` with zero false accusations.
2. **Interpolation & Uncertainty Modeling:**
   - Interpolation computes dynamic positional uncertainty based on interval duration and speed ($\sigma_{\text{pos}} = f(\Delta t, v)$).
   - Stale tracks ($> 60\text{ min}$ gap) are explicitly flagged with high uncertainty.
   - Dead reckoning is strictly rejected if time since last report exceeds $15\text{ minutes}$.
   - Interpolation and extrapolation are explicitly distinguished in output contracts.
3. **Synthetic Decoupling & Challenge Cases:**
   - Synthetic AIS fixtures are created independently of SAR detection outputs and never access SAR ground truth during inference.
   - Fixtures include matched, unmatched, missing-record (intermittent gap), and temporally mismatched cases.
4. **Calibrated Dark Vessel Classification:**
   - Radar detections without AIS are classified as `POTENTIAL_DARK_VESSEL`.
   - Low-confidence radar returns ($< 0.50$) are flagged as `UNVERIFIED_RADAR_TARGET`.
   - Classification as `SUSPECTED_DARK_VESSEL` requires supporting evidence (e.g. verified terrestrial receiver coverage, SOLAS size).
   - If coverage data is absent, system explicitly states dark-vessel status cannot be confirmed.
5. **Investigative Suspicion Scoring:**
   - Suspicion score represents investigative priority, not probability of guilt.
   - Unknown vessel capability remains `UNKNOWN` (neutral score contribution).
   - Missing AIS is not automatically treated as deliberate evasion.
   - Look-alike slicks receive reduced scoring weight ($50\%$ attenuation).
   - Mandatory disclaimers note that Phase 5 drift simulation is required for physical source attribution.
6. **Execution Latency & Test Suite:**
   - Complete correlation and ranking executes in $< 200\text{ ms}$ on CPU.
   - $\ge 25$ automated unit and integration tests passing.
