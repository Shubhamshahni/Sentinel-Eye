# Phase 1: Project Scaffolding & Data Setup - Phase Specification

## Objective
Establish the foundational modular monolithic architecture, development environment, common data contracts, independent data ingestion modules (SAR, AIS, CMEMS), backend API skeleton, frontend Vite+React shell, and automated test suite for **P-Senti (Sentinel Eye v1.0)**.

## Architectural Constraints & Boundary Guarantees
- **Absolute Scope:** Strictly limited to `D:\Major Project - Final Year\P-Senti`.
- **Zero Access Rule:** `D:\Major Project - Final Year\Project - Sentinel Eye` is strictly prohibited.
- **Decoupled Engines:** `core/sar`, `core/ais`, and `core/cmems` must have no cross-dependencies. They communicate strictly through common data contracts defined in `core/contracts/`.
- **Modular Monolith:** Single repository, cleanly separated domain packages designed for future integration in Phase 6.
- **No Early ML or UI Implementation:** Focus strictly on ingestion, contracts, schema validation, configuration, and test harnesses. No deep learning models or complex UI dashboards in this phase.
- **Lightweight Sample Data:** Include self-contained, synthetic/mock sample data fixtures (< 5MB total) in `data/sample/` so tests execute rapidly and offline.

## Plan Breakdown
1. **01-01-PLAN.md (Wave 1):** Scaffolding, Backend Foundation, Frontend Shell & Environment Config
2. **01-02-PLAN.md (Wave 2):** Common Data Contracts & Independent Ingestion Modules (SAR, AIS, CMEMS)
3. **01-03-PLAN.md (Wave 2):** Test Suite, Sample Fixtures & Baseline Verification
