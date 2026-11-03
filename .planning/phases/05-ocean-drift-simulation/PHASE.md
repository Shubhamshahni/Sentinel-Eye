# Phase 5: Ocean Drift Trajectory Simulation & Source Attribution

## 1. Executive Summary & Objective

The objective of **Phase 5 (Ocean Drift Simulation)** is to build a scientifically plausible, computationally lightweight, and mathematically explicit ocean drift simulation for **Sentinel Eye v1.0 (P-Senti)**.

Phase 5 bridges satellite radar observations (Phase 3 oil spill segmentations and vessel detections) and transponder telemetry (Phase 4 AIS correlation and candidate polluter rankings) with hydrodynamic ocean modeling:
1. **Environmental Ocean Vector Fields & Provenance Honesty:** Ingest or load hydrodynamic surface current fields ($u, v$ in m/s) via Copernicus Marine (CMEMS) NetCDF/JSON formats or synthetic eddy-current generators (`LocalCMEMSReader`). Missing real environmental observations are **never silently manufactured to look real**: when offline fallbacks occur, outputs are explicitly marked with `fallback_synthetic_used = True`, `data_source = "SYNTHETIC_OFFLINE_FALLBACK"`, and full synthetic provenance.
2. **Multi-Component Surface Drift:** Model surface transport by explicitly separating hydrodynamic ocean currents ($\vec{V}_{\text{current}}$), wind-driven leeway drift ($\vec{V}_{\text{wind\_drift}} \approx 3\%$ of $W_{10}$ with Coriolis deflection), and wave-induced Stokes drift ($\vec{V}_{\text{stokes}} \approx 1.2\%$ of wind speed) as independent, configurable contributions.
3. **Reproducible Numerical Advection:** Implement forward 2D Lagrangian particle tracking using explicit numerical integration (Forward Euler and 2nd-order Runge-Kutta / RK2) with horizontal turbulent diffusion (random-walk dispersion), projecting slick movement over forecast horizons (6h, 12h, 24h, 48h).
4. **Mathematically Explicit Backward Trajectory Simulation & Scientific Limitations:**
   - Preserve deterministic reverse-time numerical advection from detected spill centroids and polygon footprints using the negative time step ($\Delta t < 0$ or inverted velocity $-\vec{V}$).
   - **Do not reverse random-walk diffusion by merely negating time:** stochastic diffusion is strictly disabled during deterministic backward advection.
   - Represent turbulent dispersion and oceanographic uncertainty through a **separately calculated, forward-in-uncertainty expanding origin envelope** ($\sigma_{\text{origin}}(t)$) or a dedicated multi-particle ensemble initialized across the observed slick footprint.
   - Reconstructed positions are explicitly labeled as **"possible source-origin regions"** (hypothetical release corridors), **never as verified historical locations**.
   - Document the fundamental physical limitations of reversing time-dependent environmental fields (e.g., non-conservative flows, chaotic advection, and unrecorded sub-grid eddies cannot be recovered by mathematical time inversion).
5. **Historical Vessel Track Compatibility Analysis:**
   - Intersect historical AIS tracks with backward drift origin cones across the lookback window $[T_{\text{SAR}} - \Delta T_{\text{lookback}}, T_{\text{SAR}}]$.
   - Account for joint spatial uncertainty $\sigma_{\text{joint}}(t) = \sqrt{\sigma_{\text{vessel}}^2(t) + \sigma_{\text{origin}}^2(t)}$, incorporating vessel position uncertainty, dead-reckoning extrapolation limits, and reporting gaps.
   - Calculate Closest Point of Approach (CPA) distance, temporal alignment, and explainable compatibility scores ($0-100$).
6. **Evidentiary Contrast & Presumption of Innocence:**
   - Maintain **Phase 4 instantaneous suspicion priority** and **Phase 5 drift compatibility** as **completely separate, independent scores**.
   - If a combined investigative priority index is computed, document the exact weighting formula ($S_{\text{combined}} = w_1 S_{\text{suspicion}} + w_2 S_{\text{drift}}$) and preserve both underlying scores independently in all data models and exports.
   - Drift compatibility is strictly a hydrodynamic consistency metric; it is **never described as mathematical probability of guilt or legal proof of discharge**.
7. **Downstream Serialization & Integration:** Export standardized simulation states (`drift_simulation.json`), RFC 7946 GeoJSON trajectories with UI time-scrubber metadata (`drift_trajectories.geojson`), and source compatibility features (`source_compatibility.geojson`) for direct integration into Phase 6 FastAPI backend services and Phase 7 web dashboard.

---

## 2. Technical Direction & Academic Prototype Constraints

In alignment with the **academic prototype objective** and the **~4.8 hours total remaining project budget**, Phase 5 adheres strictly to:
- **Lightweight, Vectorized Geodesics:** Pure Python and NumPy vectorized numerical integration and SciPy spatial algorithms without heavy external hydrodynamic solvers (e.g. OpenDrift, Parcels, or GNOME), keeping memory footprint $< 100\text{ MB}$ and execution latency $< 500\text{ ms}$ on standard CPU.
- **Zero Heavy External Dependencies:** Fully execute within the existing virtual environment using already installed packages (`numpy`, `scipy`, `pydantic`, `fastapi`, `pytest`).
- **Target Implementation Time Budget:** Total Phase 5 execution is strictly scoped to **60–75 minutes**, divided into three focused plans (~20–25 minutes each), leaving ~3.6 hours for Phases 6–8.
- **Strict Ground-Truth & Detector Decoupling:** Algorithmic drift modeling operates strictly on provided input contracts (`SARSceneDetections`, `AISCorrelationResult`, `OceanCurrentGrid`).
- **Synthetic Data Honesty:** All simulated trajectories and synthetic environmental fields carry explicit `is_synthetic = True` and `"provenance": "SYNTHETIC_SIMULATION"` markers. Missing real data is never masked as real observations.
- **Decoupled Fallbacks:** Seamlessly handle missing wind data, absent Stokes drift, missing NetCDF files, and out-of-bounds boundary transitions with graceful fallbacks and diagnostic warnings.

---

## 3. Scientific Foundation & Mathematical Formulation

### 3.1 Coordinate Conventions & Conversions
- **Coordinate System:** Standard WGS84 geographic coordinates (Latitude $\phi \in [-90.0, 90.0]^\circ$, Longitude $\lambda \in [-180.0, 180.0]^\circ$).
- **Earth Radius:** Mean spherical Earth radius $R_E = 6,371,008.8\text{ m}$ (`core.utils.geo.EARTH_RADIUS_M`).
- **Velocity to Degree Rate Transformation:**
  $$\frac{d\phi}{dt} = \frac{v_{\text{tot}}}{R_E} \cdot \left(\frac{180}{\pi}\right) \quad [\text{deg/s}]$$
  $$\frac{d\lambda}{dt} = \frac{u_{\text{tot}}}{R_E \cos(\phi \cdot \frac{\pi}{180})} \cdot \left(\frac{180}{\pi}\right) \quad [\text{deg/s}]$$
  where $u_{\text{tot}}$ is total eastward velocity (m/s) and $v_{\text{tot}}$ is total northward velocity (m/s).

### 3.2 Total Surface Drift Velocity
The surface transport velocity $\vec{V}_{\text{drift}} = (u_{\text{tot}}, v_{\text{tot}})$ is computed as the vector sum of three distinct physical contributions:
$$\vec{V}_{\text{drift}}(x, y, t) = \vec{V}_{\text{current}}(x, y, t) + \vec{V}_{\text{wind\_drift}}(x, y, t) + \vec{V}_{\text{stokes}}(x, y, t)$$

1. **Ocean Current Velocity ($\vec{V}_{\text{current}}$):**
   - Sampled from `OceanCurrentGrid` via bilinear spatial interpolation in latitude and longitude.
2. **Wind-Driven Drift Leeway ($\vec{V}_{\text{wind\_drift}}$):**
   - Derived from 10-meter surface wind vector $\vec{W}_{10} = (U_{10}, V_{10})$.
   - Leeway factor $\alpha_{\text{wind}}$ (default $\alpha_{\text{wind}} = 0.030$, representing $3.0\%$ of wind speed).
   - Deflection angle $\theta_{\text{def}}$: Accounts for Coriolis-induced surface Ekman/leeway veer (default $+5.0^\circ$ clockwise in the Northern Hemisphere, $-5.0^\circ$ counterclockwise in the Southern Hemisphere):
     $$\begin{pmatrix} u_{\text{wind}} \\ v_{\text{wind}} \end{pmatrix} = \alpha_{\text{wind}} \begin{pmatrix} \cos\theta_{\text{def}} & -\sin\theta_{\text{def}} \\ \sin\theta_{\text{def}} & \cos\theta_{\text{def}} \end{pmatrix} \begin{pmatrix} U_{10} \\ V_{10} \end{pmatrix}$$
3. **Stokes Drift ($\vec{V}_{\text{stokes}}$):**
   - Wave-induced surface mass transport. When full wave spectra are unavailable, empirically parameterized from wind speed:
     $$\vec{V}_{\text{stokes}} = \alpha_{\text{stokes}} \vec{W}_{10}, \quad \text{where } \alpha_{\text{stokes}} \approx 0.012\text{ (1.2% of wind)}$$
   - Alternatively loaded as an independent wave vector or toggled off ($\alpha_{\text{stokes}} = 0.0$).
4. **Missing Wind / Stokes Fallback:**
   - If wind data is unavailable, $\vec{V}_{\text{wind\_drift}} = 0$ and $\vec{V}_{\text{stokes}} = 0$. The system sets explicit diagnostic flags `wind_applied = False` and `stokes_applied = False` without crashing.

### 3.3 Numerical Integration Schemes
Given particle position $\mathbf{x} = (\lambda, \phi)$ at time $t$ and velocity field $\vec{V}(\mathbf{x}, t)$:
- **Forward Euler (Order 1):**
  $$\mathbf{x}(t + \Delta t) = \mathbf{x}(t) + \mathbf{f}(\mathbf{x}(t), t) \Delta t$$
- **Runge-Kutta 2nd Order (RK2 / Midpoint Method, Order 2):**
  $$\mathbf{k}_1 = \mathbf{f}(\mathbf{x}(t), t)$$
  $$\mathbf{x}_{\text{mid}} = \mathbf{x}(t) + \mathbf{k}_1 \frac{\Delta t}{2}$$
  $$\mathbf{k}_2 = \mathbf{f}\left(\mathbf{x}_{\text{mid}}, t + \frac{\Delta t}{2}\right)$$
  $$\mathbf{x}(t + \Delta t) = \mathbf{x}(t) + \mathbf{k}_2 \Delta t$$
  where $\mathbf{f}(\mathbf{x}, t)$ computes the geographic rate $(d\lambda/dt, d\phi/dt)$.
- **Time Step:** Configurable numerical time step $\Delta t \in [300, 3600]\text{ s}$ (default $600\text{ s} = 10\text{ min}$).

### 3.4 Turbulent Diffusion in Forward Ensembles
For forward trajectory ensembles, particle dispersion incorporates horizontal turbulent diffusion via a random-walk displacement at each forward time step:
$$\delta x_{\text{turb}} = \zeta_x \sqrt{2 D_h \Delta t}, \quad \delta y_{\text{turb}} = \zeta_y \sqrt{2 D_h \Delta t}$$
where $\zeta_x, \zeta_y \sim \mathcal{N}(0, 1)$ are independent standard normal random variables, and $D_h$ is the horizontal diffusivity coefficient (default $D_h = 2.0\text{ m}^2/\text{s}$, range $0.5 - 10.0\text{ m}^2/\text{s}$).

### 3.5 Backward Trajectory Simulation: Formulations & Scientific Limitations

#### Mathematical Formulation
Backward trajectory integration reconstructs possible source-origin corridors over an elapsed lookback window $[T_{\text{SAR}} - \Delta T_{\text{lookback}}, T_{\text{SAR}}]$:
- **Deterministic Reverse-Time Advection:**
  Integration proceeds strictly with negative time step $\Delta t_{\text{step}} = -\Delta t$ (or reversed velocity field $-\vec{V}$):
  $$\mathbf{x}(t - \Delta t) = \mathbf{x}(t) - \mathbf{f}(\mathbf{x}(t), t) \Delta t$$
  using the deterministic RK2 or Euler scheme.
- **Diffusion Treatment in Reverse Time (Crucial Scientific Correction):**
  Turbulent diffusion is a non-reversible, entropy-increasing physical process. **Random-walk diffusion cannot be reversed by simply negating time.** Doing so is mathematically unphysical. Therefore:
  1. Stochastic random-walk diffusion is **strictly disabled** along the deterministic backward trajectory.
  2. The effect of unresolved sub-grid turbulent diffusion and oceanographic dispersion is modeled by a **separately calculated, forward-in-uncertainty expanding origin envelope**:
     $$\sigma_{\text{origin}}(t) = \sqrt{\sigma_0^2 + 2 D_{\text{eff}} \cdot (T_{\text{SAR}} - t)}$$
     where $\sigma_0$ is the initial slick radius (scaled from detected polygon area: $\sigma_0 = \sqrt{A_{\text{slick}} / \pi}$) and $D_{\text{eff}}$ is the effective turbulent spreading rate.
  3. Reconstructed positions are strictly designated as **"possible source-origin regions"** (or "hypothetical release corridors"), **never as verified historical locations**.

#### Oceanographic Limitations of Reversing Time-Dependent Fields
Real ocean hydrodynamic fields possess physical characteristics that impose strict limitations on time-inversion:
- **Chaotic Advection & Positive Lyapunov Exponents:** Forward particle trajectories diverge exponentially in chaotic velocity fields. Reversing trajectories backward amplifies initial localization uncertainties.
- **Unresolved Sub-Grid Physics:** Sub-mesoscale eddies, Langmuir circulation, surface wave breaking, and vertical wind shear present in nature are not captured in macroscopic hydrodynamic current grids and cannot be recovered by time reversal.
- **Time-Dependent Non-Conservative Divergence:** Surface velocity fields are generally not divergence-free ($\nabla_H \cdot \vec{V} \ne 0$) due to upwelling/downwelling. Backward integration in a divergent field causes artificial particle concentration or rarefaction.
- **Decision Support Context:** Reconstructed origin zones provide operational guidance for reconnaissance; they do not constitute exact physical ground truth.

### 3.6 Numerical Reversibility vs. Oceanographic Accuracy (Loop Closure)
- **Purpose of 12-Hour Loop Closure Test:**
  The forward-then-backward integration test (advecting forward 12h, then backward 12h) is **strictly a test of numerical reversibility, algorithmic implementation consistency, and floating-point stability**.
- **Conditions:** Performed in a stationary deterministic velocity field with stochastic diffusion **disabled**.
- **Pass Threshold:** Reconstructed coordinate returns to starting origin within $< 20\text{ meters}$.
- **Important Qualification:** This test verifies that the numerical code correctly implements time reversal; **it does not validate real-world oceanographic accuracy**.

### 3.7 Historical Vessel Track Compatibility Analysis

#### Spatio-Temporal Intersections & Joint Uncertainty
For each candidate vessel with historical telemetry:
1. **Temporal Overlap Verification:**
   Determine the intersection between the vessel's track timestamps $[T_{\text{AIS, min}}, T_{\text{AIS, max}}]$ and the backward drift lookback window $[T_{\text{SAR}} - \Delta T_{\text{lookback}}, T_{\text{SAR}}]$.
   If the intersection is empty or insufficient, classify as `UNVERIFIABLE_HISTORICAL_TRACK`.
2. **Joint Spatial Uncertainty:**
   At each evaluation timestamp $t_k$:
   - The vessel has dynamic positional uncertainty $\sigma_{\text{vessel}}(t_k)$ (from Phase 4, based on elapsed time since broadcast $\Delta t_{\text{gap}}$ and vessel speed $v$, with dead-reckoning extrapolation limits capped at 15 min).
   - The backward origin cone has expanding uncertainty $\sigma_{\text{origin}}(t_k) = \sqrt{\sigma_0^2 + 2 D_{\text{eff}} (T_{\text{SAR}} - t_k)}$.
   - Total joint uncertainty is:
     $$\sigma_{\text{joint}}(t_k) = \sqrt{\sigma_{\text{vessel}}^2(t_k) + \sigma_{\text{origin}}^2(t_k)}$$
3. **Closest Point of Approach (CPA):**
   $$d(t_k) = \text{haversine\_distance}(P_{\text{vessel}}(t_k), P_{\text{origin\_centroid}}(t_k))$$
   $$t_{\text{CPA}} = \arg\min_k d(t_k), \quad d_{\text{CPA}} = \min_k d(t_k)$$
4. **Normalized Uncertainty Ratio:**
   $$\chi_{\text{CPA}} = \frac{d_{\text{CPA}}}{\sigma_{\text{joint}}(t_{\text{CPA}})}$$
5. **Drift Compatibility Score ($S_{\text{drift}} \in [0, 100]$):**
   $$S_{\text{drift}} = 100 \cdot \exp\left(-0.5 \cdot \chi_{\text{CPA}}^2\right)$$
   - `DRIFT_HIGHLY_COMPATIBLE` ($S_{\text{drift}} \ge 75$, $d_{\text{CPA}} \le 1.0 \sigma_{\text{joint}}$): Track directly passed through probable release zone at release time.
   - `DRIFT_PLAUSIBLE` ($50 \le S_{\text{drift}} < 75$, $1.0\sigma < d_{\text{CPA}} \le 2.0\sigma$): Track passed within 2-sigma margin of the origin corridor.
   - `DRIFT_UNLIKELY` ($20 \le S_{\text{drift}} < 50$, $2.0\sigma < d_{\text{CPA}} \le 3.0\sigma$): Weak hydrodynamic association.
   - `DRIFT_INCOMPATIBLE` ($S_{\text{drift}} < 20$, $d_{\text{CPA}} > 3.0\sigma$): Candidate vessel was elsewhere during the discharge window.
   - `UNVERIFIABLE_HISTORICAL_TRACK`: Telemetry absent or disjoint from lookback window.

#### Separation of Scores & Optional Combined Priority Ranking
- **Strict Independence:**
  - $S_{\text{suspicion}}$ (Phase 4, $0-100$): Instantaneous co-location priority at SAR acquisition time $T_{\text{SAR}}$.
  - $S_{\text{drift}}$ (Phase 5, $0-100$): Hydrodynamic compatibility with the backward drift origin cone over historical lookback time.
  - Both scores remain completely separate, unmerged, and independently queryable.
- **Combined Investigative Ranking Index (If Calculated):**
  $$S_{\text{combined}} = w_{\text{susp}} \cdot S_{\text{suspicion}} + w_{\text{drift}} \cdot S_{\text{drift}}$$
  where default weights are $w_{\text{susp}} = 0.40$ and $w_{\text{drift}} = 0.60$.
  All output models and exports preserve $S_{\text{suspicion}}$, $S_{\text{drift}}$, and $S_{\text{combined}}$ as explicit separate attributes.
- **Presumption of Innocence Safeguard:**
  Drift compatibility represents physical hydrodynamic consistency only. **It does not represent mathematical probability of guilt or legal proof of discharge.**

---

## 4. Reusable Components from Phases 1–4

Phase 5 builds cleanly on prior phase outputs without modifying them:
1. **Phase 1 CMEMS Ingestion (`core/cmems/`, `core/contracts/cmems_contract.py`):**
   - `OceanCurrentGrid`: Standard grid container for $u, v$ matrices, latitudes, longitudes, bounding box.
   - `LocalCMEMSReader`: Parsing NetCDF/JSON datasets and `generate_synthetic_grid()` eddy-current generator.
   - `CMEMSValidator`: Physical velocity bounds ($|u|, |v| \le 10\text{ m/s}$) and dimension checks.
2. **Phase 1 Geo Utilities (`core/utils/geo.py`):**
   - `haversine_distance`: Great-circle distance in meters, kilometers, nautical miles.
   - `bbox_contains`, `bbox_intersects`, `calculate_bbox`.
   - `interpolate_position`: Spherical position interpolation across time.
3. **Phase 3 Oil Spill Detections (`core/contracts/detection_contract.py`):**
   - `SARSceneDetections`: Scene metadata, timestamp, bounding box.
   - `OilSpillPolygon`: Spill centroid coordinates (`centroid_geo`), surface area (`area_sq_km`), severity classification.
4. **Phase 4 AIS Correlation & Candidates (`core/contracts/correlation_contract.py`):**
   - `AISCorrelationResult`: Scene correlation result, candidate polluters (`priority_ranked_vessels`).
   - `CorrelatedVessel`: Vessel ID, MMSI, location, classification, instantaneous proximity score.

---

## 5. Phase 5 Plan Breakdown

```mermaid
flowchart TD
    subgraph Wave 1: Hydrodynamic Engine & Particle Advection
        P01["Plan 05-01: Hydrodynamic Drift Engine & Numerical Particle Advection"]
    end

    subgraph Wave 2: Backward Simulation & Source Origin
        P02["Plan 05-02: Backward Trajectory & Source Origin Reconstruction"]
    end

    subgraph Wave 3: Track Compatibility & Export Pipeline
        P03["Plan 05-03: Vessel Track Compatibility Scoring & Export Pipeline"]
    end

    P01 --> P02
    P02 --> P03
```

| Plan ID | Title | Wave | Scope Summary | Est. Time |
|---|---|---|---|---|
| **05-01** | Hydrodynamic Drift Engine & Numerical Particle Advection | Wave 1 | Drift domain contracts (`drift_contract.py`), environmental field provider with bilinear current interpolation (`environment.py`), configurable wind-driven leeway drift & Stokes drift, Euler and RK2 forward numerical integrators with metric-to-degree transformations, horizontal turbulent diffusion in forward ensembles, domain boundary exits and missing wind/Stokes fallbacks, numerical reversibility test documentation, unit tests | ~25 min |
| **05-02** | Backward Trajectory & Source Origin Reconstruction | Wave 2 | Reverse-time deterministic numerical advection engine (`backward.py`, $\Delta t < 0$, diffusion disabled), expanding backward origin uncertainty cone modeling ($\sigma(t) = \sqrt{\sigma_0^2 + 2 D \Delta t}$), explicit designation of reconstructed positions as possible source-origin regions, documentation of physical limitations of reversing time-dependent fields, fallback to synthetic current grid on missing/disjoint CMEMS data with explicit provenance tagging, unit tests | ~20 min |
| **05-03** | Vessel Track Compatibility Scoring & Export Pipeline | Wave 3 | Spatio-temporal vessel track vs. backward drift cone compatibility analyzer (`compatibility.py`), joint uncertainty modeling ($\sigma_{\text{joint}} = \sqrt{\sigma_{\text{vessel}}^2 + \sigma_{\text{origin}}^2}$), Closest Point of Approach (CPA) calculation, normalized compatibility score ($0-100$), strict separation of Phase 4 suspicion score and Phase 5 drift compatibility, optional combined ranking formula documentation, presumption of innocence disclaimers, unified `OceanDriftEngine` orchestrator (`engine.py`), RFC 7946 GeoJSON and JSON export pipeline, end-to-end integration tests | ~25 min |
| **Total** | **Phase 5 Implementation Budget** | | **Calibrated Academic Prototype Scope** | **~70 min** |

---

## 6. Architecture & Data Flow

```mermaid
flowchart LR
    subgraph Inputs
        CMEMS_DATA["CMEMS Current Grid / Synthetic Field"]
        WIND_DATA["Wind Vector (Speed & Heading)"]
        SPILLS["OilSpillPolygon (Phase 3)"]
        VESSELS["AISCorrelationResult / AISTracks (Phase 4)"]
    end

    subgraph "Plan 05-01: Hydrodynamic Engine"
        ENV["EnvironmentalFieldProvider (Bilinear u/v)"]
        LEEWAY["Wind & Stokes Drift Calculator"]
        NUM_INT["Numerical Integrator (Euler / RK2)"]
        DIFF["Random-Walk Diffusion (Forward Only)"]
        FWD_SIM["Forward Trajectory Forecaster (6h, 12h, 24h, 48h)"]
    end

    subgraph "Plan 05-02: Backward Origin Reconstruction"
        REV_INT["Deterministic Reverse-Time Advection (-V, -dt)"]
        CONE["Expanding Origin Uncertainty Cone (σ_origin)"]
        ORIGIN_POLY["Possible Source-Origin Footprint Slices"]
    end

    subgraph "Plan 05-03: Compatibility & Export"
        TRACK_INTERP["Historical Track Interp & Uncertainty (σ_vessel)"]
        JOINT_UNC["Joint Uncertainty (σ_joint = √(σ_vessel² + σ_origin²))"]
        CPA_CALC["Closest Point of Approach (CPA)"]
        COMPAT_SCORE["Drift Compatibility Scorer (Separate S_drift & S_susp)"]
        EXPORTER["GeoJSON & JSON Exporter (with Provenance)"]
    end

    CMEMS_DATA --> ENV
    WIND_DATA --> LEEWAY
    ENV --> NUM_INT
    LEEWAY --> NUM_INT
    DIFF --> NUM_INT
    SPILLS --> FWD_SIM
    NUM_INT --> FWD_SIM

    SPILLS --> REV_INT
    NUM_INT --> REV_INT
    REV_INT --> CONE
    CONE --> ORIGIN_POLY

    VESSELS --> TRACK_INTERP
    ORIGIN_POLY --> JOINT_UNC
    TRACK_INTERP --> JOINT_UNC
    JOINT_UNC --> CPA_CALC
    CPA_CALC --> COMPAT_SCORE
    COMPAT_SCORE --> EXPORTER
    FWD_SIM --> EXPORTER
    ORIGIN_POLY --> EXPORTER
```

---

## 7. Downstream Interfaces for Phase 6 Backend & Phase 7 Frontend

### 7.1 Phase 6 REST Endpoints (`backend/api/`)
Phase 5 exports standardized Pydantic models and serializable dictionaries that map 1-to-1 to Phase 6 API routes:
- `POST /api/v1/drift/simulate`: Ingests `DriftSimulationRequest` (spill location, duration, wind conditions, particle count) and returns `DriftSimulationResult`.
- `GET /api/v1/drift/trajectories/{spill_id}`: Serves precomputed forward and backward trajectory GeoJSON.
- `GET /api/v1/drift/compatibility/{spill_id}`: Serves scored candidate polluters ranked by trajectory compatibility.

### 7.2 Phase 7 Interactive Dashboard (`frontend/`)
The exported GeoJSON layers (`drift_trajectories.geojson` and `source_compatibility.geojson`) conform to RFC 7946 and include time properties for MapLibre/Leaflet rendering:
- **Forward Drift Trajectories:** LineString features with `time_iso` timestamps, coordinates, and uncertainty radiuses for animated time-slider playback.
- **Backward Origin Cone:** Polygon / multi-point features styled as an expanding translucent cone representing possible spill origin corridors.
- **Vessel Intersections:** Point features indicating the Closest Point of Approach (CPA) with color-coded compatibility markers (`DRIFT_HIGHLY_COMPATIBLE`: Red/Orange, `DRIFT_PLAUSIBLE`: Amber, `DRIFT_INCOMPATIBLE`: Gray).

---

## 8. Test & Verification Matrix

| Test Suite | File Path | Scope Covered | Acceptance Target |
|---|---|---|---|
| **Drift Environment** | `tests/unit/test_drift_environment.py` | Bilinear current interpolation, boundary exit detection, wind leeway rotation, Stokes drift calculation, missing data fallback | 100% pass, exact velocity values verified |
| **Drift Advection** | `tests/unit/test_drift_advection.py` | Euler vs RK2 convergence, coordinate conversion accuracy ($m/s \rightarrow \text{deg/s}$), forward random-walk diffusion spread, reproducible particle seeds | 100% pass, RK2 error < Euler error |
| **Backward Simulation** | `tests/unit/test_drift_backward.py` | Deterministic numerical reversibility loop closure (< 20m in stationary field with diffusion disabled; not real ocean accuracy), expanding origin cone radius $\sigma(t)$, possible source-origin labeling | 100% pass, loop closure within $< 20\text{ m}$ |
| **Compatibility Scorer** | `tests/unit/test_drift_compatibility.py` | Historical track CPA calculation, joint spatial uncertainty ($\sigma_{\text{joint}}$), separation of Phase 4 suspicion and Phase 5 drift scores, combined formula verification, attribution disclaimers | 100% pass, tanker intersecting cone scores $> 75$ |
| **Phase 5 E2E Pipeline** | `tests/integration/test_phase5_drift_e2e.py` | Full end-to-end execution on canonical scenarios (`strait_of_malacca_spill`, `coastal_patrol`), synthetic data provenance tags, GeoJSON/JSON file serialization, CPU latency benchmark | 100% pass, full simulation $< 500\text{ ms}$ |
