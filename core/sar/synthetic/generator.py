"""Synthetic SAR Scene Generator orchestrating clutter and feature synthesis."""

import math
from datetime import datetime, timezone
from typing import Optional, Tuple
import numpy as np

from core.contracts.sar_contract import (
    PolarizationEnum,
    SARProductType,
    SARSceneMetadata,
    SyntheticGroundTruth,
    SyntheticRawSARScene,
    SyntheticSceneConfig,
)
from core.contracts.types import BoundingBox
from core.sar.synthetic.clutter import generate_sea_clutter
from core.sar.synthetic.features import (
    inject_coastal_land,
    inject_oil_slicks,
    inject_vessel_targets,
)


class SyntheticSARSceneGenerator:
    """Orchestrator for realistic, deterministic synthetic Sentinel-1 SAR scene generation."""

    @classmethod
    def generate(cls, config: SyntheticSceneConfig) -> SyntheticRawSARScene:
        """Generate a complete synthetic raw SAR scene based on the provided configuration.

        Args:
            config: SyntheticSceneConfig specification.

        Returns:
            SyntheticRawSARScene instance containing VV/VH rasters, metadata, and ground truth.
        """
        rng = np.random.default_rng(config.seed)
        h, w = config.dimensions

        # 1. Generate base sea clutter
        vv, vh = generate_sea_clutter(
            shape=config.dimensions,
            sea_state=config.sea_state,
            looks=4.4,
            seed=config.seed,
        )

        # 2. Inject coastal land if enabled
        land_mask: Optional[np.ndarray] = None
        if config.has_land:
            vv, vh, land_mask = inject_coastal_land(vv, vh, shape=config.dimensions, rng=rng)

        # 3. Inject oil slicks and look-alikes
        slicks_gt = []
        if config.slicks:
            vv, vh, slicks_gt = inject_oil_slicks(
                vv, vh, config.slicks, pixel_spacing=config.pixel_spacing, rng=rng
            )

        # 4. Inject vessel targets
        vessels_gt = []
        if config.vessels:
            vv, vh, vessels_gt = inject_vessel_targets(
                vv, vh, config.vessels, pixel_spacing=config.pixel_spacing, rng=rng
            )

        # 5. Calculate geographic coordinates and bounding envelope
        bbox, pixel_to_geo_func = cls._calculate_georeferencing(
            center_lat=config.center_lat,
            center_lon=config.center_lon,
            dimensions=config.dimensions,
            pixel_spacing=config.pixel_spacing,
        )

        # Attach geographic coordinates to ground-truth targets
        for vessel in vessels_gt:
            vr, vc = vessel["center_pixel"]
            v_lat, v_lon = pixel_to_geo_func(vr, vc)
            vessel["center_lat"] = round(v_lat, 6)
            vessel["center_lon"] = round(v_lon, 6)

        for slick in slicks_gt:
            sr, sc = slick["center_pixel"]
            s_lat, s_lon = pixel_to_geo_func(sr, sc)
            slick["center_lat"] = round(s_lat, 6)
            slick["center_lon"] = round(s_lon, 6)
            if "polygon_pixels" in slick:
                slick["polygon_geo"] = [
                    [round(pixel_to_geo_func(pr, pc)[0], 6), round(pixel_to_geo_func(pr, pc)[1], 6)]
                    for pr, pc in slick["polygon_pixels"]
                ]

        ground_truth = SyntheticGroundTruth(
            scene_id=config.scene_id,
            vessel_targets=vessels_gt,
            oil_slicks=slicks_gt,
            has_land=config.has_land,
        )

        metadata = SARSceneMetadata(
            scene_id=config.scene_id,
            acquisition_time=datetime.now(timezone.utc),
            sensor_mode="IW",
            polarizations=[PolarizationEnum.VV, PolarizationEnum.VH],
            product_type=SARProductType.GRD,
            footprint=bbox.to_geojson_polygon(),
            pixel_spacing=config.pixel_spacing,
            calibration_constant=-83.0,
            pass_direction="DESCENDING",
            is_simulated=True,
        )

        return SyntheticRawSARScene(
            metadata=metadata,
            vv_intensity=vv,
            vh_intensity=vh,
            land_mask=land_mask,
            ground_truth=ground_truth,
        )

    @classmethod
    def _calculate_georeferencing(
        cls,
        center_lat: float,
        center_lon: float,
        dimensions: Tuple[int, int],
        pixel_spacing: float,
    ):
        """Compute WGS-84 geographic bounding box and pixel-to-geographic mapping function."""
        h, w = dimensions
        meters_per_deg_lat = 111320.0
        # Cosine factor for longitude degrees at given latitude
        lat_rad = math.radians(center_lat)
        meters_per_deg_lon = max(100.0, 111320.0 * math.cos(lat_rad))

        d_lat_deg = (h * pixel_spacing) / meters_per_deg_lat
        d_lon_deg = (w * pixel_spacing) / meters_per_deg_lon

        min_lat = max(-90.0, center_lat - d_lat_deg / 2.0)
        max_lat = min(90.0, center_lat + d_lat_deg / 2.0)
        min_lon = max(-180.0, center_lon - d_lon_deg / 2.0)
        max_lon = min(180.0, center_lon + d_lon_deg / 2.0)

        bbox = BoundingBox(
            min_lat=min_lat,
            min_lon=min_lon,
            max_lat=max_lat,
            max_lon=max_lon,
        )

        # Resolution per pixel in degrees
        deg_per_px_lat = d_lat_deg / h
        deg_per_px_lon = d_lon_deg / w

        def pixel_to_geo(row: int, col: int) -> Tuple[float, float]:
            lat = max_lat - (row + 0.5) * deg_per_px_lat
            lon = min_lon + (col + 0.5) * deg_per_px_lon
            return lat, lon

        return bbox, pixel_to_geo
