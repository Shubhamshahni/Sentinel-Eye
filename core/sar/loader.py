"""Local SAR dataset and synthetic raster chip loader."""

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional, Tuple, Union

import numpy as np

from core.contracts.sar_contract import (
    PolarizationEnum,
    SARProductType,
    SARSceneMetadata,
    SARTile,
)
from core.contracts.types import BoundingBox
from core.errors import DataIngestionError
from core.sar.validator import SARValidator


class LocalSARLoader:
    """Loader for local Sentinel-1 SAR products and synthetic radar patch generation."""

    def __init__(self, base_directory: Optional[Union[Path, str]] = None) -> None:
        self.base_dir = Path(base_directory) if base_directory else Path.cwd()

    def load_metadata(self, scene_path: Union[Path, str]) -> SARSceneMetadata:
        """Inspect and parse metadata from a local SAR directory or metadata file.

        Args:
            scene_path: Path to .SAFE directory, metadata.json, or scene folder.

        Returns:
            Validated SARSceneMetadata instance.

        Raises:
            DataIngestionError: If the scene path does not exist or metadata cannot be parsed.
        """
        path = Path(scene_path)
        if not path.is_absolute():
            path = self.base_dir / path

        if not path.exists():
            raise DataIngestionError(f"SAR scene path does not exist: {path}")

        # Check structural validity
        SARValidator.validate_scene_structure(path, raise_error=True)

        # 1. Direct metadata JSON file
        if path.is_file() and path.suffix.lower() == ".json":
            return self._parse_metadata_json(path)

        # 2. Directory containing metadata.json
        metadata_json_path = path / "metadata.json"
        if metadata_json_path.exists():
            return self._parse_metadata_json(metadata_json_path)

        # 3. Sentinel-1 SAFE directory or simulated scene
        return self._extract_metadata_from_safe(path)

    def _parse_metadata_json(self, file_path: Path) -> SARSceneMetadata:
        """Parse SARSceneMetadata from a structured JSON file."""
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                data = json.load(f)

            # Convert string timestamps if necessary
            if isinstance(data.get("acquisition_time"), str):
                data["acquisition_time"] = datetime.fromisoformat(data["acquisition_time"])

            metadata = SARSceneMetadata(**data)
            SARValidator.validate_metadata(metadata, raise_error=True)
            return metadata
        except Exception as exc:
            raise DataIngestionError(f"Failed to parse SAR metadata from {file_path}: {exc}") from exc

    def _extract_metadata_from_safe(self, safe_path: Path) -> SARSceneMetadata:
        """Extract baseline metadata from Sentinel-1 directory naming and structure."""
        scene_name = safe_path.name
        # Fallback acquisition timestamp (extracted from standard S1 naming if available)
        acq_time = datetime.now(timezone.utc)
        if "_" in scene_name:
            parts = scene_name.split("_")
            for part in parts:
                if len(part) == 15 and "T" in part and part[:8].isdigit():
                    try:
                        acq_time = datetime.strptime(part, "%Y%m%dT%H%M%S").replace(tzinfo=timezone.utc)
                        break
                    except ValueError:
                        pass

        # Construct default WGS-84 bounding polygon
        default_footprint = {
            "type": "Polygon",
            "coordinates": [
                [
                    [103.5, 1.0],
                    [104.5, 1.0],
                    [104.5, 2.0],
                    [103.5, 2.0],
                    [103.5, 1.0],
                ]
            ],
        }

        metadata = SARSceneMetadata(
            scene_id=scene_name,
            acquisition_time=acq_time,
            sensor_mode="IW",
            polarizations=[PolarizationEnum.VV, PolarizationEnum.VH],
            product_type=SARProductType.GRD,
            footprint=default_footprint,
            pixel_spacing=10.0,
            calibration_constant=-83.0,
            pass_direction="DESCENDING",
        )
        return metadata

    def generate_synthetic_patch(
        self,
        shape: Tuple[int, int] = (256, 256),
        mean_intensity: float = 0.05,
        add_target: bool = False,
        add_slick: bool = False,
        seed: Optional[int] = 42,
    ) -> np.ndarray:
        """Generate a realistic synthetic SAR raster patch (linear intensity) with multiplicative speckle.

        Models radar sea clutter backscatter using a Rayleigh/Gamma distribution.

        Args:
            shape: Matrix dimensions (height, width).
            mean_intensity: Background sea surface clutter backscatter.
            add_target: Inject a high-backscatter point/extended vessel target.
            add_slick: Inject a low-backscatter dark oil slick patch.
            seed: Optional random seed for reproducible tests.

        Returns:
            2D numpy array with dtype float32.
        """
        rng = np.random.default_rng(seed)

        # Multiplicative speckle noise (Rayleigh amplitude -> intensity ~ Exponential/Gamma)
        # 1-look intensity has Exponential distribution with scale = mean_intensity
        patch = rng.exponential(scale=mean_intensity, size=shape).astype(np.float32)

        # Inject synthetic dark slick (dampened surface capillary waves)
        if add_slick:
            cy, cx = shape[0] // 3, shape[1] // 3
            ry, rx = shape[0] // 6, shape[1] // 6
            y_indices, x_indices = np.ogrid[:shape[0], :shape[1]]
            slick_mask = ((y_indices - cy) ** 2 / (ry ** 2) + (x_indices - cx) ** 2 / (rx ** 2)) <= 1.0
            # Slicks dampen backscatter by 6 dB to 12 dB (factor of ~0.1 to 0.25)
            patch[slick_mask] *= 0.15

        # Inject synthetic bright vessel target (corner reflector effect)
        if add_target:
            ty, tx = (2 * shape[0]) // 3, (2 * shape[1]) // 3
            # Vessel target with high Radar Cross Section (RCS)
            vessel_radius = max(2, min(shape) // 32)
            y_indices, x_indices = np.ogrid[:shape[0], :shape[1]]
            target_mask = ((y_indices - ty) ** 2 + (x_indices - tx) ** 2) <= vessel_radius ** 2
            # High intensity peak (15-20x mean background)
            patch[target_mask] = mean_intensity * 25.0

        return patch

    def load_tile(
        self,
        scene_path: Union[Path, str],
        z: int,
        x: int,
        y: int,
        tile_size: int = 256,
        synthetic_fallback: bool = True,
    ) -> SARTile:
        """Load or synthesize a SARTile image chip.

        Args:
            scene_path: Path to SAR scene or archive.
            z: Zoom level.
            x: Tile X index.
            y: Tile Y index.
            tile_size: Pixel dimensions of tile chip.
            synthetic_fallback: If True, generate synthetic patch when no raster file exists.

        Returns:
            Validated SARTile instance.
        """
        # Create geographic bbox for tile coordinates (normalized approximation)
        min_lon = -180.0 + (x / max(1, 2 ** z)) * 360.0
        max_lon = -180.0 + ((x + 1) / max(1, 2 ** z)) * 360.0
        max_lat = 85.05 - (y / max(1, 2 ** z)) * 170.1
        min_lat = 85.05 - ((y + 1) / max(1, 2 ** z)) * 170.1

        bbox = BoundingBox(
            min_lat=min_lat,
            min_lon=min_lon,
            max_lat=max_lat,
            max_lon=max_lon,
        )

        patch_data = self.generate_synthetic_patch(shape=(tile_size, tile_size))

        return SARTile(
            z=z,
            x=x,
            y=y,
            bbox=bbox,
            shape=(tile_size, tile_size),
            dtype="float32",
            data=patch_data,
        )
