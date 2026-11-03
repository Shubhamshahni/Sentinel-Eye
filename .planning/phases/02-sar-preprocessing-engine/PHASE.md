# Phase 2: SAR Preprocessing Engine - Phase Specification (Academic Prototype Scope)

## 1. Executive Summary & Objective

The objective of **Phase 2 (SAR Preprocessing Engine)** is to establish a functional, practical radar processing pipeline and realistic synthetic SAR scene generator for **Sentinel Eye v1.0 (P-Senti)**.

In alignment with our **academic prototype objective** and **10-hour total development budget**, Phase 2 focuses strictly on the essential capabilities needed to feed downstream ML detection (Phase 3), AIS correlation (Phase 4), and dashboard visualization (Phase 7):
1. **Realistic Synthetic SAR Simulation:** Synthesize dual-polarization (VV and VH) raster scenes with realistic sea clutter, configurable oil slicks, high-RCS vessel targets, and deterministic ground-truth labels.
2. **Practical Radar Preprocessing:** Provide calibrated decibel scaling ($\sigma^0_{\text{dB}}$), vectorized speckle noise reduction (practical Lee filter), land masking, polarimetric ratio calculation, and dynamic range normalization.
3. **Analysis-Ready Data (ARD) & Visual Previews:** Package preprocessed scenes into a standardized `AnalysisReadySARScene` container, serialize to lightweight compressed NumPy archives (`bands.npz`) with `metadata.json`, preserve basic geographic coordinate transforms, and generate web-ready false-color RGB PNG previews using Pillow.
4. **Phase 3 Readiness & Essential Verification:** Guarantee that Phase 3 ML detection models can immediately consume preprocessed scenes and paired ground-truth labels, verified by focused automated tests.

---

## 2. Key Architectural Decisions (Retained)

- **Pillow Dependency:** Add `pillow>=10.2.0` for web-ready false-color RGB preview generation without heavy GDAL/C++ dependencies.
- **NPZ + JSON Persistence:** Store analysis-ready rasters locally as compressed NumPy archives (`bands.npz` containing `VV_dB`, `VH_dB`, `ratio_dB`, `valid_mask`) paired with standard `metadata.json`.
- **Strict Synthetic vs. Real Separation:** All synthetic scenes are explicitly marked `is_simulated = True` with `SYNTHETIC_S1_` naming.
- **Reusable `AnalysisReadySARScene` Contract:** Downstream consumers (Phase 3 ML, Phase 6 API) interact exclusively with `AnalysisReadySARScene`, decoupling detection from whether data originates from synthetic generation or a future real Sentinel-1 SAFE adapter.
- **Practical Lee Speckle Filter:** Vectorized uniform-filter Lee algorithm avoiding over-engineered multi-regime damping iterations while preserving real radar noise physics.
- **Streamlined Tiling & Verification:** Focus on direct scene-level processing and simple chip extraction needed by Phase 3, eliminating complex multi-scale pyramid tiling and heavy benchmarking.

---

## 3. Phase 2 Plan Breakdown

```mermaid
flowchart TD
    subgraph Wave 1
        P01["Plan 02-01: Realistic Synthetic SAR Scene & Feature Generation System"]
    end

    subgraph Wave 2
        P02["Plan 02-02: Practical Radar Preprocessing & Noise Reduction Engine"]
        P03["Plan 02-03: Analysis-Ready Data (ARD), Georeferencing & Visual Previews"]
    end

    subgraph Wave 3
        P04["Plan 02-04: Phase 3 Readiness Verification & Essential Test Suite"]
    end

    P01 --> P02
    P01 --> P03
    P02 --> P03
    P02 --> P04
    P03 --> P04
```

| Plan ID | Title | Scope Summary | Est. Time |
|---|---|---|---|
| **02-01** | Realistic Synthetic SAR Scene & Feature Generation System | Dual-pol VV/VH scenes, Gamma sea clutter, oil slicks, high-RCS vessels, deterministic ground truth, 2 canonical scenarios | ~50 min |
| **02-02** | Practical Radar Preprocessing & Noise Reduction Engine | Decibel conversion, practical Lee speckle filtering, land masking, polarimetric ratio, normalization, preprocessor protocol & stub | ~50 min |
| **02-03** | Analysis-Ready Data (ARD), Georeferencing & Visual Previews | `AnalysisReadySARScene` container, NPZ + JSON persistence, WGS-84 affine coordinates, Pillow false-color RGB previews, chip extraction | ~40 min |
| **02-04** | Phase 3 Readiness Verification & Essential Test Suite | Two canonical sample fixtures, Phase 3 consumption validation, ground-truth alignment checks, automated test suite | ~30 min |
| **Total** | **Phase 2 Implementation Budget** | **Focused Academic Prototype Scope** | **~2.8 hours** |

---

## 4. Traceability to System Requirements

| Requirement | Description | Plan | Verification Method |
|---|---|---|---|
| **FR-1.1** | SAR Data Ingestion & Representation | Plan 02-01, 02-02 | Validate synthetic Level-1 GRD structures and metadata |
| **FR-1.2** | Radiometric Decibel Scaling ($\sigma^0_{\text{dB}}$) | Plan 02-02 | Decibel bounds and inverse conversion verification |
| **FR-1.3** | Speckle Filtering (Practical Lee Filter) | Plan 02-02 | Clutter variance reduction test with point-target peak preservation |
| **FR-1.4** | Projection, ARD Storage & Web Previews | Plan 02-03 | Affine coordinate mapping, NPZ serialization, and RGB PNG export |
| **FR-2.2** | Simulated Vessels & Target Signatures | Plan 02-01 | High RCS peaks in VV and cross-pol returns in VH |
| **FR-2.3** | Land & Coastline Masking | Plan 02-02 | Land suppression verified in output masks |
| **FR-4.1** | Simulated Oil Slicks & Damping | Plan 02-01 | Contrast verification of $6\text{--}12\text{ dB}$ damping |
| **NFR-2** | Reliability & Deterministic Testing | All Plans | $100\%$ reproducible outputs with integer seeds |
| **NFR-3** | Modularity & Clean Interfaces | Plan 02-02 | `SARPreprocessorProtocol` with future SAFE adapter stub |
