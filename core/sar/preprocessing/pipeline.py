"""SAR Preprocessing Pipeline Orchestrator.

Implements SyntheticSARPreprocessor adhering to SARPreprocessorProtocol.
Executes the sequential end-to-end preprocessing pipeline:
1. Adaptive speckle filtering (standard Lee filter on linear intensities).
2. Radiometric decibel scaling (sigma0 to sigma0_dB) and NESZ noise floor clipping.
3. Polarimetric cross-channel difference computation (VV_dB - VH_dB).
4. Land and invalid data masking.
5. Dynamic range normalization for downstream ML tensor ingestion.
"""

from datetime import datetime, timezone
from typing import Any, Optional, Tuple
import numpy as np

from core.contracts.sar_contract import (
    PolarizationEnum,
    SARProductType,
    SARSceneMetadata,
    SyntheticGroundTruth,
    SyntheticRawSARScene,
)
from core.contracts.types import BoundingBox
from core.sar.preprocessing.base import (
    PreprocessedSARResult,
    SARPreprocessorConfig,
    SARPreprocessorProtocol,
    SpeckleFilterType,
)
from core.sar.preprocessing.calibration import (
    apply_noise_floor_clipping,
    linear_to_decibel,
)
from core.sar.preprocessing.masking import (
    apply_land_mask,
    compute_polarimetric_difference,
    create_valid_mask,
    normalize_to_range,
)
from core.sar.preprocessing.speckle import lee_filter


class SyntheticSARPreprocessor:
    """Concrete preprocessor for synthetic Sentinel-1 SAR scenes."""

    # Default marine backscatter calibration bounds for ML normalization (in dB)
    DEFAULT_VV_NORM_BOUNDS = (-30.0, 0.0)
    DEFAULT_VH_NORM_BOUNDS = (-35.0, -5.0)
    DEFAULT_RATIO_NORM_BOUNDS = (0.0, 20.0)

    def preprocess(
        self,
        raw_scene: Any,
        config: Optional[SARPreprocessorConfig] = None,
    ) -> PreprocessedSARResult:
        """Execute the complete SAR preprocessing pipeline on a raw scene.

        Args:
            raw_scene: SyntheticRawSARScene instance or compatible object containing
                       vv_intensity, vh_intensity, land_mask, and metadata.
            config: Optional SARPreprocessorConfig specifying filtering and masking parameters.

        Returns:
            PreprocessedSARResult with filtered linear intensities, calibrated dB bands,
            polarimetric ratio, valid mask, and normalized ML-ready arrays.
        """
        cfg = config or SARPreprocessorConfig()

        # 1. Extract rasters and metadata
        vv_raw, vh_raw, land_mask, metadata, ground_truth = self._extract_scene_components(raw_scene)

        # 2. Adaptive Speckle Filtering on Linear Intensities
        if cfg.filter_type == SpeckleFilterType.LEE or str(cfg.filter_type).lower() == "lee":
            vv_filtered = lee_filter(
                intensity_raster=vv_raw,
                window_size=cfg.window_size,
                looks=cfg.equivalent_looks,
            )
            vh_filtered = lee_filter(
                intensity_raster=vh_raw,
                window_size=cfg.window_size,
                looks=cfg.equivalent_looks,
            )
        else:
            vv_filtered = np.asarray(vv_raw, dtype=np.float32).copy()
            vh_filtered = np.asarray(vh_raw, dtype=np.float32).copy()

        # 3. Decibel Scaling & Noise Floor Clipping
        vv_db = linear_to_decibel(vv_filtered, epsilon=1e-7)
        vh_db = linear_to_decibel(vh_filtered, epsilon=1e-7)

        if cfg.apply_noise_floor:
            vv_db = apply_noise_floor_clipping(vv_db, polarization="VV")
            vh_db = apply_noise_floor_clipping(vh_db, polarization="VH")

        min_db, max_db = cfg.clip_db_bounds
        vv_db = np.clip(vv_db, min_db, max_db).astype(np.float32)
        vh_db = np.clip(vh_db, min_db, max_db).astype(np.float32)

        # 4. Polarimetric Cross-Channel Difference (VV_dB - VH_dB)
        ratio_db = compute_polarimetric_difference(vv_db, vh_db)

        # 5. Masking
        valid_mask = create_valid_mask(
            shape=vv_db.shape,
            land_mask=land_mask if cfg.apply_land_mask else None,
        )

        # 6. ML Dynamic Range Normalization strictly bounded in [0.0, 1.0]
        # Invalid / land pixels are filled with 0.0 to prevent NaN propagation into ML layers
        vv_norm = normalize_to_range(
            vv_db,
            min_val=self.DEFAULT_VV_NORM_BOUNDS[0],
            max_val=self.DEFAULT_VV_NORM_BOUNDS[1],
            valid_mask=valid_mask,
            fill_invalid=0.0,
        )
        vh_norm = normalize_to_range(
            vh_db,
            min_val=self.DEFAULT_VH_NORM_BOUNDS[0],
            max_val=self.DEFAULT_VH_NORM_BOUNDS[1],
            valid_mask=valid_mask,
            fill_invalid=0.0,
        )
        ratio_norm = normalize_to_range(
            ratio_db,
            min_val=self.DEFAULT_RATIO_NORM_BOUNDS[0],
            max_val=self.DEFAULT_RATIO_NORM_BOUNDS[1],
            valid_mask=valid_mask,
            fill_invalid=0.0,
        )

        # 7. Apply land mask (NaNs) to feature dB bands if requested
        if cfg.apply_land_mask and land_mask is not None:
            vv_db_out = apply_land_mask(vv_db, land_mask=land_mask, fill_value=np.nan)
            vh_db_out = apply_land_mask(vh_db, land_mask=land_mask, fill_value=np.nan)
            ratio_db_out = apply_land_mask(ratio_db, land_mask=land_mask, fill_value=np.nan)
        else:
            vv_db_out = vv_db
            vh_db_out = vh_db
            ratio_db_out = ratio_db

        return PreprocessedSARResult(
            metadata=metadata,
            vv_filtered_linear=vv_filtered,
            vh_filtered_linear=vh_filtered,
            vv_db=vv_db_out,
            vh_db=vh_db_out,
            ratio_db=ratio_db_out,
            valid_mask=valid_mask,
            vv_normalized=vv_norm,
            vh_normalized=vh_norm,
            ratio_normalized=ratio_norm,
            ground_truth=ground_truth,
        )

    def process(
        self,
        raw_scene: Any,
        config: Optional[SARPreprocessorConfig] = None,
    ) -> PreprocessedSARResult:
        """Convenience alias for preprocess."""
        return self.preprocess(raw_scene=raw_scene, config=config)

    @classmethod
    def _extract_scene_components(
        cls,
        raw_scene: Any,
    ) -> Tuple[np.ndarray, np.ndarray, Optional[np.ndarray], SARSceneMetadata, Optional[SyntheticGroundTruth]]:
        """Extract rasters, masks, metadata, and ground truth from raw scene container."""
        if isinstance(raw_scene, SyntheticRawSARScene):
            return (
                np.asarray(raw_scene.vv_intensity, dtype=np.float32),
                np.asarray(raw_scene.vh_intensity, dtype=np.float32),
                raw_scene.land_mask,
                raw_scene.metadata,
                raw_scene.ground_truth,
            )

        if isinstance(raw_scene, dict):
            vv = np.asarray(raw_scene["vv_intensity"], dtype=np.float32)
            vh = np.asarray(raw_scene["vh_intensity"], dtype=np.float32)
            land_mask = raw_scene.get("land_mask")
            metadata = raw_scene.get("metadata")
            ground_truth = raw_scene.get("ground_truth")
        else:
            vv = np.asarray(getattr(raw_scene, "vv_intensity"), dtype=np.float32)
            vh = np.asarray(getattr(raw_scene, "vh_intensity"), dtype=np.float32)
            land_mask = getattr(raw_scene, "land_mask", None)
            metadata = getattr(raw_scene, "metadata", None)
            ground_truth = getattr(raw_scene, "ground_truth", None)

        if metadata is None:
            # Fallback default metadata for testing
            h, w = vv.shape
            metadata = SARSceneMetadata(
                scene_id="SYNTHETIC_SCENE_DEFAULT",
                acquisition_time=datetime.now(timezone.utc),
                sensor_mode="IW",
                polarizations=[PolarizationEnum.VV, PolarizationEnum.VH],
                product_type=SARProductType.GRD,
                footprint=BoundingBox(
                    min_lat=0.0,
                    min_lon=0.0,
                    max_lat=h * 0.001,
                    max_lon=w * 0.001,
                ).to_geojson_polygon(),
                pixel_spacing=10.0,
                is_simulated=True,
            )

        return vv, vh, land_mask, metadata, ground_truth
