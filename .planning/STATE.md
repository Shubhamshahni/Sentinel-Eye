# Project State: P-Senti

## Current Status
- **Active Milestone:** v1.0 — Full-Stack Maritime Surveillance & Ocean Intelligence System
- **Completed Phases:** 6 / 8
- **Active Phase:** Phase 7 (Frontend Dashboard for Sentinel Eye)
- **Phase Status:** Plans 07-01 and 07-02 Executed & Verified; Ready for Plan 07-03 (Intelligence Drawer & Phase 8 Dossier)
- **Remaining Development Budget:** ~1.65 hours preserved for Phases 7 & 8 (Plan 07-02 completed in ~18 mins)
- **Last Updated:** 2026-11-04

## Phase 7 Execution Progress
- [x] 07-01: Domain Types, API Client & Tactical Shell Architecture (Wave 1, Completed)
  - TypeScript domain contracts in `frontend/src/types/index.ts` strictly matching Phase 6 FastAPI schemas.
  - Centralized API client in `frontend/src/services/api.ts` connecting to `/api/v1/health`, `/scenes`, `/investigations`, and GeoJSON/image streaming endpoints.
  - Tactical dashboard shell with dark theme, brand identity, and synthetic prototype provenance badges.
  - Dynamic `SystemStatusBadge` monitoring operational readiness of all 5 domain engines.
  - Scenario Selector (`strait_of_malacca_spill`, `coastal_patrol`) and Investigation History Selector.
  - `InvestigationRunnerModal` supporting custom wind speed/direction, lookback/forecast durations, and multi-stage execution progress indicator.
  - Clean production build (`npm run build`) passing with zero TypeScript errors or warnings.
  - Focused backend integration suite (`tests/integration/test_phase6_backend_api.py`) passing 9/9 tests in 5.75s.
- [x] 07-02: Interactive Tactical Geospatial Canvas Map & Drift Time-Scrubber (Wave 2, Completed)
  - Zero-dependency geospatial projection engine in `frontend/src/utils/geo.ts` (WGS84 Equirectangular / Mercator transforms, unproject, scale bar math, Haversine distance, degree graticule lines, nautical range rings).
  - Multi-layer `TacticalMap` canvas/SVG renderer in `frontend/src/components/Map/TacticalMap.tsx`:
    - Georeferenced SAR radar underlay (raw preview or ML detection overlay PNG) scaled to bounding box.
    - Slicks (translucent purple polygon masks with hazard border).
    - Cooperative AIS vessels (emerald green triangles with heading ticks and MMSI labels).
    - Dark vessels (crimson red pulsing diamonds with warning indicators).
    - Forward Lagrangian drift trajectories (cyan vectors) and backward deterministic origin trajectories (amber vectors).
    - Possible source-origin regions (amber translucent envelopes with dashed borders).
    - Reconstructed CPA historical attribution links to candidate polluter vessels.
    - Smooth pan, scroll-wheel zoom, reset view (1x), cursor coordinates HUD (decimal degrees and DMS), and 1.0 km scale bar.
    - Interactive hit testing: click feature on map to inspect forensic telemetry in intelligence drawer.
  - `LayerControls` floating manager allowing toggling of SAR underlay modes/opacity and vector overlays.
  - `TimeScrubber` timeline controller stepping through discrete Lagrangian RK2 advection timestamps, with play/pause, playback speed controls (1x, 2x, 5x), and live simulated particle advection marker.
  - Production build (`npm run build`) passing cleanly (39 modules transformed in 2.68s, 0 errors).
  - Mathematical projection verified with $10^{-12}$ corner and reversibility accuracy.
- [ ] 07-03: Intelligence Drawer, Suspicion Ranking & Phase 8 Evidence Dossier (Wave 3, Queued)

## Phase 6 Execution Summary (Backend API & Geospatial Persistence - Complete)
- [x] 06-01: Storage Repository & Unified Investigation Orchestrator (Wave 1, Completed)
  - SQLite metadata catalog (`data/investigations.db`) using Python built-in `sqlite3` for fast indexing, status tracking (`PENDING`, `PROCESSING`, `COMPLETED`, `FAILED`), and summary metrics.
  - File-based investigation bundle (`data/investigations/<id>/`) storing full JSON manifests, RFC 7946 GeoJSON layers, and false-color PNG overlays.
  - Atomic staging protocol: create in `.staging_<uuid>/`, validate completeness, atomically rename to destination, fail-safe cleanup on error.
  - Dual-resource recovery: explicit target directory cleanup if SQLite commit fails after filesystem promotion.
  - Overwrite guardrail: explicit `StorageConflictError` on collision (no silent overwrite).
  - `SceneService` discovering pre-materialized canonical SAR scenarios (`strait_of_malacca_spill`, `coastal_patrol`).
  - `InvestigationService` orchestrating end-to-end pipeline in a controlled, non-redundant sequence (Scene -> Detections -> AIS Correlation -> Drift Simulation -> Atomic Persist).
  - Complete data preservation for Phase 8 PDF evidence report in `investigation.json` (no PDF generation in Phase 6).
  - Automated unit tests: 18 dedicated tests passing in 4.3s covering repository CRUD, staging atomic rename, failure rollback, overwrite protection, and service orchestration.
- [x] 06-02: Modular REST API Routers & GeoJSON Layer Serving (Wave 2, Completed)
  - Pydantic API schemas in `backend/app/schemas/` (`scene_schema`, `detection_schema`, `correlation_schema`, `drift_schema`, `common_schema`).
  - Modular routers registered under `/api/v1/`: `/scenes`, `/detections`, `/correlation`, `/drift`.
  - Cache reuse enabled via `force_recompute: bool = False`: stage endpoints return cached results in $< 15\text{ ms}$ without repeating expensive deep learning segmentation, Hungarian matching, or numerical particle advection.
  - RFC 7946 GeoJSON FeatureCollection streaming with `Content-Type: application/geo+json`.
  - False-color preview and detection overlay PNG streaming endpoints (`image/png`).
  - Comprehensive unit test suites (`tests/unit/test_api_schemas.py`, `tests/unit/test_modular_routers.py`): 19 dedicated tests passing in 0.14s; full test suite (287 tests) passing in 10.8s.
- [x] 06-03: Unified Investigation Endpoints, OpenAPI Contract, System Health & Verification (Wave 3, Completed)
  - Unified investigation lifecycle endpoints: `POST /api/v1/investigations/run`, `GET /api/v1/investigations`, `GET /api/v1/investigations/{id}`, layer streaming (`all_detections`, `spills`, `vessels`, `correlated_vessels`, `dark_vessels`, `drift_trajectories`, `source_compatibility`), image streaming (`preview`, `detection_overlay`), and cascading deletion.
  - Security controls preventing directory traversal across investigation IDs, layer names, and image names.
  - Dynamic module readiness health check (`/api/v1/health`) inspecting operational status of SAR discovery, CFAR detection, AIS telemetry, CMEMS drift, and persistent storage.
  - OpenAPI specification verified covering all 18 endpoints with synthetic provenance declarations and presumption of innocence notices.
  - Comprehensive integration test suite (`tests/integration/test_phase6_backend_api.py`): 9 tests passing in 3.09s covering complete lifecycle, staging failure cleanup, conflict prevention, security traversal, and Phase 8 PDF readiness.
  - Complete Phase 6 test suite: 46 dedicated tests passing in 6.90s.

## Phase 5 Execution Summary
- [x] 05-01: Hydrodynamic Drift Engine & Numerical Particle Advection (Wave 1, Completed)
  - Bilinear CMEMS current interpolation, configurable wind leeway ($\approx 3\%$ with deflection) & Stokes drift ($\approx 1.2\%$).
  - Forward Euler & RK2 integrators with metric-to-degree rate conversion, forward-only random-walk diffusion.
  - Boundary exit handling and graceful missing data fallbacks with explicit synthetic provenance tagging.
- [x] 05-02: Backward Trajectory & Source Origin Reconstruction (Wave 2, Completed)
  - Deterministic reverse-time advection ($\Delta t < 0$, $-\vec{V}$, stochastic diffusion strictly disabled).
  - Separately calculated expanding origin uncertainty envelope ($\sigma_{\text{origin}}(t) = \sqrt{\sigma_0^2 + 2 D \Delta t}$).
  - All reconstructed coordinates designated as "possible source-origin regions" (never verified historical locations).
  - Explicit documentation of physical limitations of time-reversal in chaotic, time-dependent divergent fields.
  - 12-hour loop closure test documented strictly as numerical reversibility and implementation consistency.
- [x] 05-03: Vessel Track Compatibility Scoring & Export Pipeline (Wave 3, Completed)
  - Spatio-temporal track intersection with backward origin cone accounting for temporal overlap.
  - Joint spatial uncertainty: $\sigma_{\text{joint}} = \sqrt{\sigma_{\text{vessel}}^2 + \sigma_{\text{origin}}^2}$ integrating AIS reporting gaps and dead-reckoning limits.
  - Closest Point of Approach (CPA) distance, normalized ratio $\chi_{\text{CPA}}$, and exponential compatibility score ($S_{\text{drift}} \in [0, 100]$).
  - Strict score separation: Phase 4 suspicion priority and Phase 5 drift compatibility remain completely independent.
  - Presumption of innocence disclaimers: drift compatibility represents hydrodynamic consistency, NOT guilt or proof of discharge.
  - Unified `OceanDriftEngine` orchestrator and RFC 7946 GeoJSON / JSON export pipeline with synthetic data honesty.

## Phase 4 Execution Summary
- [x] 04-01: AIS Ingestion Validation, Temporal Mismatch Gate & Track Interpolator (Wave 1, Completed)
- [x] 04-02: Spatial-Kinematic Association & Dark Vessel Identification (Wave 2, Completed)
- [x] 04-03: Multi-Factor Suspicion Scoring, Polluter Ranking & Export Pipeline (Wave 3, Completed)

## Phase 3 Execution Summary
- [x] 03-01: Oil Slick Detection, Segmentation & Physical Characterization (Wave 1, Completed)
- [x] 03-02: SAR Vessel Target Detection, Localization & Dimension Extraction (Wave 1, Completed)
- [x] 03-03: Visual Overlays, Ground-Truth Evaluation & Phase 4 Export Pipeline (Wave 2, Completed)

## Completed Phases
- [x] Phase 1: Project Scaffolding, Environment & Ingestion Foundation (119 automated baseline tests)
- [x] Phase 2: Sentinel-1 SAR Preprocessing Engine (Plans 02-01, 02-02, 02-03, 02-04 complete, 2 canonical scenarios materialized)
- [x] Phase 3: ML Detection Engine: Vessel Detection & Oil Spill Segmentation (Plans 03-01, 03-02, 03-03 complete, 149 unit tests + 4 integration tests)
- [x] Phase 4: AIS Correlation Engine & Dark Vessel Identification (Plans 04-01, 04-02, 04-03 complete, 69 unit tests + 6 integration tests)
- [x] Phase 5: Ocean Drift Trajectory Simulation (Plans 05-01, 05-02, 05-03 complete, 39 unit tests + 2 integration tests)

## Milestone Overview: v1.0
- **Total Phases:** 8
- **Completed Phases:** 6 / 8
- **Phase Roadmap:**
  - [x] Phase 1: Project Scaffolding, Environment & Ingestion Foundation
  - [x] Phase 2: Sentinel-1 SAR Preprocessing Engine
  - [x] Phase 3: ML Detection Engine: Vessel Detection & Oil Spill Segmentation
  - [x] Phase 4: AIS Correlation & Dark Vessel Identification
  - [x] Phase 5: Ocean Drift Trajectory Simulation (CMEMS Integration)
  - [x] Phase 6: FastAPI Backend Services & Geospatial Persistence
  - [ ] Phase 7: Interactive Surveillance Web Dashboard
  - [ ] Phase 8: End-to-End System Integration, Verification & Documentation

## Next Action
Plan 07-02 executed and verified. STOPPED per instructions. Awaiting user review and authorization to proceed with Plan 07-03 execution (Intelligence Drawer, Suspicion Ranking & Phase 8 Evidence Dossier).
