# Phase 3: ML Detection Engine — Vessel Detection & Oil Spill Segmentation

## 1. Executive Summary & Objective

The objective of **Phase 3 (ML Detection Engine)** is to deliver a functional, practical, and scientifically sound detection and segmentation engine for **Sentinel Eye v1.0 (P-Senti)**.

Phase 3 transforms preprocessed SAR imagery (`AnalysisReadySARScene`) into structured, georeferenced maritime intelligence:
1. **Oil Slick Detection & Segmentation:** Segment dark ocean patches caused by capillary wave damping using adaptive statistical thresholding, morphological filtering, connected-component analysis, and polygon contour extraction.
2. **Physical Spill Characterization:** Estimate surface area ($\text{km}^2$), geographic centroid, equivalent ellipse dimensions, damping depth ($\text{dB}$), severity classification (Heavy, Moderate, Sheen), look-alike suspect flags, and explainable confidence scoring.
3. **Vessel Detection & Localization:** Detect high-RCS radar reflections using cross-polarization ($\text{VH}$) and co-polarization ($\text{VV}$) adaptive thresholding, cluster hull returns, estimate centroid $(\text{lat}, \text{lon})$, physical dimensions (length, beam in meters), heading angle, and radar cross-section.
4. **Visual Detection Overlays:** Composite detected spill contours and vessel bounding boxes onto 8-bit false-color SAR RGB previews with an informative analyst banner and legend.
5. **Rigorous Evaluation against Synthetic Ground Truth:** Benchmark detection accuracy (IoU, Precision, Recall, F1, Localization Error) against Phase 2 ground-truth annotations, while maintaining strict separation between algorithmic detections and simulated annotations.
6. **Phase 4 Readiness:** Export standardized detection data structures (`SARSceneDetections`, `VesselDetection`, `OilSpillPolygon`) ready for direct consumption by Phase 4 AIS correlation and vessel polluter ranking.

---

## 2. Technical Direction & Prototype Optimization

In alignment with the **academic prototype objective** and the **~7 hours remaining development budget**, Phase 3 strictly adheres to:
- **Lightweight, Deterministic Algorithms:** Rely on vectorized NumPy and SciPy (`scipy.ndimage`, `scipy.spatial`) algorithms rather than training complex deep learning models on scarce synthetic samples.
- **Zero Heavy External Dependencies:** Fully execute using already-installed dependencies (`numpy`, `scipy`, `pillow`, `pydantic`, `fastapi`, `pytest`).
- **Explainable Metrics over Black-Box Heuristics:** Detection confidence is derived from physical radar contrasts (damping depth below clutter for slicks; RCS contrast and depolarization for vessels).
- **Strict Ground-Truth Decoupling:** Ground truth is strictly used for validation and automated evaluation; the detection engine processes SAR rasters blindly without access to ground-truth labels.
- **Target Time Budget:** Total Phase 3 execution budget is **~1.75 hours (105 minutes)**, preserving **~5.25 hours** for Phases 4 through 8.

---

## 3. Reusable Components from Phase 1 & Phase 2

Phase 3 directly leverages the robust foundation delivered in Phases 1 and 2:
1. **`AnalysisReadySARScene` (`core/sar/ard.py`):**
   - Calibrated decibel rasters (`VV_dB`, `VH_dB`, `ratio_dB`).
   - Valid data mask (`valid_mask`) for automatic terrestrial land suppression.
   - Geographic bidirectional coordinate mapping (`pixel_to_geo`, `geo_to_pixel`).
   - Normalized multi-band rasters and localized chip extraction (`extract_patch`).
2. **Canonical Surveillance Scenarios (`core/sar/synthetic/scenarios.py`):**
   - `strait_of_malacca_spill`: High-traffic shipping strait with crude spill, look-alike slick, and 6 commercial vessels.
   - `coastal_patrol`: Coastal zone with land boundary, nearshore diesel spill, and 4 patrol/suspect vessels.
3. **Deterministic Ground Truth (`core/contracts/sar_contract.py`):**
   - `SyntheticGroundTruth`: Ground-truth bounding boxes, hull dimensions, slick ellipses, and damping ratios.
4. **Visual Preview Engine (`core/sar/preview.py`):**
   - `SARPreviewGenerator`: False-color RGB rendering pipeline for compositing detection overlays.
5. **Existing Domain Contracts (`core/contracts/detection_contract.py`):**
   - Baseline `VesselDetection` and `OilSpillPolygon` Pydantic models.

---

## 4. Phase 3 Plan Breakdown

```mermaid
flowchart TD
    subgraph Wave 1: Core Detectors
        P01["Plan 03-01: Oil Slick Detection, Segmentation & Characterization"]
        P02["Plan 03-02: Vessel Target Detection, Localization & Dimension Extraction"]
    end

    subgraph Wave 2: Pipeline, Overlays & Evaluation
        P03["Plan 03-03: Visual Overlays, Ground-Truth Evaluation & Phase 4 Export Pipeline"]
    end

    P01 --> P03
    P02 --> P03
```

| Plan ID | Title | Scope Summary | Est. Time |
|---|---|---|---|
| **03-01** | Oil Slick Detection, Segmentation & Physical Characterization | Adaptive thresholding, morphological filtering, connected-component analysis, contour polygon extraction, geographic mapping, area estimation, severity classification, look-alike discrimination | ~40 min |
| **03-02** | SAR Vessel Target Detection, Localization & Dimension Extraction | High-RCS CFAR/adaptive cross-pol thresholding, land suppression, clustering, centroid localization, length/beam estimation via spatial covariance, heading estimation, RCS scoring | ~35 min |
| **03-03** | Visual Overlays, Ground-Truth Evaluation & Phase 4 Export Pipeline | Unified `SARDetectorPipeline`, false-color detection overlay PNG rendering, IoU/F1 evaluation against Phase 2 ground truth, Phase 4 export contracts, end-to-end tests | ~30 min |
| **Total** | **Phase 3 Implementation Budget** | **Focused Academic Prototype Scope** | **~1.75 hours** |

---

## 5. Traceability to System Requirements

| Requirement | Description | Plan | Verification Method |
|---|---|---|---|
| **FR-4.1** | Marine Oil Slick Identification | Plan 03-01 | Segment dark patches in calibrated VV/ratio bands with contrast thresholding |
| **FR-4.2** | GeoJSON Polygon Masks & Area Calculation | Plan 03-01 | Verify closed WGS-84 polygons and surface area ($\text{km}^2$) within 15% of ground truth |
| **FR-2.1** | Ship Detection on SAR Imagery | Plan 03-02 | Detect vessel targets using high-RCS returns with $>85\%$ precision and recall |
| **FR-2.2** | Vessel Localization, Dimensions & Heading | Plan 03-02 | Verify centroid (lat, lon), estimated length/width, heading, and confidence |
| **FR-2.3** | Land Masking & False Positive Suppression | Plan 03-02 | Ensure zero vessel false alarms on terrestrial regions in coastal scenario |
| **NFR-1** | Performance & Latency | All Plans | Scene detection execution in $< 1.5\text{ seconds}$ on standard CPU |
| **NFR-2** | Determinism & Explainability | All Plans | Fully reproducible algorithmic outputs with explainable confidence criteria |
| **NFR-3** | Decoupling & Downstream Readiness | Plan 03-03 | Standalone detection contracts directly consumable by Phase 4 AIS correlation |
