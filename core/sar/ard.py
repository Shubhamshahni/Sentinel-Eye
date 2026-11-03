"""Analysis-Ready Data (ARD) Products and Georeferencing.

Standardizes packaging, storage, geographic coordinate mapping, patch extraction,
and serialization for preprocessed Sentinel-1 SAR scenes (synthetic or operational).
"""

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union
import numpy as np
from pydantic import BaseModel, ConfigDict, Field, model_validator

from core.contracts.sar_contract import (
    ARDMetadata,
    SARProductType,
    SARSceneMetadata,
    SyntheticGroundTruth,
)
from core.contracts.types import BoundingBox


def compute_band_stats(bands: Dict[str, np.ndarray]) -> Dict[str, Dict[str, float]]:
    """Compute summary statistics (mean, std, min, max) for each band array.

    Handles NaNs, Infs, and boolean masks safely.
    """
    stats: Dict[str, Dict[str, float]] = {}
    for name, arr in bands.items():
        if arr is None:
            continue
        arr_np = np.asarray(arr)
        if arr_np.dtype == bool or np.issubdtype(arr_np.dtype, np.bool_):
            stats[name] = {
                "mean": round(float(np.mean(arr_np)), 4),
                "std": round(float(np.std(arr_np)), 4),
                "min": float(int(np.min(arr_np))),
                "max": float(int(np.max(arr_np))),
            }
        else:
            valid = arr_np[np.isfinite(arr_np)]
            if len(valid) > 0:
                stats[name] = {
                    "mean": round(float(np.mean(valid)), 4),
                    "std": round(float(np.std(valid)), 4),
                    "min": round(float(np.min(valid)), 4),
                    "max": round(float(np.max(valid)), 4),
                }
            else:
                stats[name] = {"mean": 0.0, "std": 0.0, "min": 0.0, "max": 0.0}
    return stats


class AnalysisReadySARScene(BaseModel):
    """Analysis-Ready Data (ARD) container for multi-band calibrated SAR scenes.

    Encapsulates calibrated decibel bands, polarimetric ratios, validity masks,
    WGS-84 geographic projection mappings, and localized patch extraction for downstream
    machine learning detection models.
    """

    model_config = ConfigDict(arbitrary_types_allowed=True)

    scene_id: str = Field(..., description="Unique Sentinel-1 SAR scene or ARD identifier")
    acquisition_time: datetime = Field(..., description="UTC acquisition timestamp of observation")
    crs: str = Field(default="EPSG:4326", description="Coordinate Reference System string")
    bbox: BoundingBox = Field(..., description="Geographic bounding box envelope (WGS-84)")
    shape: Tuple[int, int] = Field(..., description="Pixel matrix dimensions (height, width)")
    pixel_spacing: float = Field(default=10.0, gt=0.0, description="Ground sampling distance in meters")
    bands: Dict[str, Any] = Field(
        ...,
        description="Dictionary mapping band names ('VV_dB', 'VH_dB', 'ratio_dB', 'valid_mask') to 2D NumPy arrays",
    )
    band_stats: Dict[str, Dict[str, float]] = Field(
        default_factory=dict,
        description="Per-band statistical summaries (mean, std, min, max)",
    )
    metadata: Optional[SARSceneMetadata] = Field(
        default=None,
        description="Original scene metadata (if available)",
    )
    ground_truth: Optional[SyntheticGroundTruth] = Field(
        default=None,
        description="Paired ground-truth annotations (for simulated scenes)",
    )
    is_simulated: bool = Field(
        default=True,
        description="Flag denoting synthetic/simulated radar imagery vs operational data",
    )
    extra_properties: Dict[str, Any] = Field(
        default_factory=dict,
        description="Arbitrary simulation or processing provenance metadata",
    )

    @model_validator(mode="after")
    def validate_and_populate(self) -> "AnalysisReadySARScene":
        """Validate band dimensions and ensure band_stats are populated."""
        h, w = self.shape
        for band_name, band_array in self.bands.items():
            arr = np.asarray(band_array)
            if arr.shape != (h, w):
                raise ValueError(
                    f"Band '{band_name}' shape {arr.shape} does not match scene shape {self.shape}"
                )

        # Automatically compute summary statistics if empty
        if not self.band_stats:
            self.band_stats = compute_band_stats(self.bands)

        return self

    @property
    def height(self) -> int:
        """Height of scene in pixels."""
        return self.shape[0]

    @property
    def width(self) -> int:
        """Width of scene in pixels."""
        return self.shape[1]

    @property
    def band_names(self) -> List[str]:
        """List of available band names."""
        return list(self.bands.keys())

    def pixel_to_geo(self, row: float, col: float) -> Tuple[float, float]:
        """Convert pixel coordinates (row, col) to WGS-84 geographic coordinates (lat, lon).

        Row 0 is the northernmost edge (max_lat), column 0 is the westernmost edge (min_lon).
        Coordinates are centered at (row + 0.5, col + 0.5).

        Args:
            row: Pixel row index (float or integer, 0 <= row < height).
            col: Pixel column index (float or integer, 0 <= col < width).

        Returns:
            Tuple of (latitude, longitude) in decimal degrees WGS-84.
        """
        h, w = self.shape
        d_lat = self.bbox.max_lat - self.bbox.min_lat
        d_lon = self.bbox.max_lon - self.bbox.min_lon
        deg_per_px_lat = d_lat / h
        deg_per_px_lon = d_lon / w

        lat = self.bbox.max_lat - (row + 0.5) * deg_per_px_lat
        lon = self.bbox.min_lon + (col + 0.5) * deg_per_px_lon
        return float(lat), float(lon)

    def geo_to_pixel(self, lat: float, lon: float, clamp: bool = False) -> Tuple[int, int]:
        """Convert WGS-84 geographic coordinates (lat, lon) to nearest pixel coordinates (row, col).

        Args:
            lat: Latitude in decimal degrees.
            lon: Longitude in decimal degrees.
            clamp: If True, clamps row and col to within scene boundaries [0, dim - 1].

        Returns:
            Tuple of integer pixel indices (row, col).
        """
        h, w = self.shape
        d_lat = self.bbox.max_lat - self.bbox.min_lat
        d_lon = self.bbox.max_lon - self.bbox.min_lon
        deg_per_px_lat = d_lat / h
        deg_per_px_lon = d_lon / w

        r_float = (self.bbox.max_lat - lat) / deg_per_px_lat - 0.5
        c_float = (lon - self.bbox.min_lon) / deg_per_px_lon - 0.5

        row = int(np.rint(r_float))
        col = int(np.rint(c_float))

        if clamp:
            row = max(0, min(h - 1, row))
            col = max(0, min(w - 1, col))

        return row, col

    def extract_patch(
        self,
        center_row: int,
        center_col: int,
        patch_size: int = 256,
        channels: Optional[Sequence[str]] = None,
        pad_mode: str = "constant",
        pad_value: float = 0.0,
    ) -> np.ndarray:
        """Extract a localized multi-channel chip of shape (C, patch_size, patch_size).

        Pads edges automatically when the patch extends beyond scene boundaries, ensuring
        consistent input tensor dimensions for Phase 3 ML detection models.

        Args:
            center_row: Center row index in pixel coordinates.
            center_col: Center column index in pixel coordinates.
            patch_size: Square chip edge dimension in pixels (default: 256).
            channels: Ordered sequence of band names to extract. Defaults to
                      ['VV_dB', 'VH_dB', 'ratio_dB'] (or available subsets).
            pad_mode: Padding mode ('constant' or 'edge').
            pad_value: Fill value when pad_mode is 'constant' (default: 0.0).

        Returns:
            NumPy array of shape (C, patch_size, patch_size) with dtype float32.
        """
        if patch_size <= 0:
            raise ValueError(f"patch_size must be a positive integer, got {patch_size}")

        if channels is None:
            default_candidates = ["VV_dB", "VH_dB", "ratio_dB"]
            channels = [c for c in default_candidates if c in self.bands]
            if not channels:
                channels = list(self.bands.keys())[:3]

        selected_channels = list(channels)
        num_channels = len(selected_channels)
        h, w = self.shape

        half = patch_size // 2
        r_start = center_row - half
        r_end = r_start + patch_size
        c_start = center_col - half
        c_end = c_start + patch_size

        # Initialize output patch array
        patch = np.full((num_channels, patch_size, patch_size), pad_value, dtype=np.float32)

        # Overlapping source coordinates
        src_r0 = max(0, r_start)
        src_r1 = min(h, r_end)
        src_c0 = max(0, c_start)
        src_c1 = min(w, c_end)

        if src_r1 > src_r0 and src_c1 > src_c0:
            dst_r0 = src_r0 - r_start
            dst_r1 = dst_r0 + (src_r1 - src_r0)
            dst_c0 = src_c0 - c_start
            dst_c1 = dst_c0 + (src_c1 - src_c0)

            for idx, ch_name in enumerate(selected_channels):
                if ch_name not in self.bands:
                    raise KeyError(f"Band '{ch_name}' not found in ARD scene. Available: {list(self.bands.keys())}")
                src_arr = np.asarray(self.bands[ch_name], dtype=np.float32)
                patch[idx, dst_r0:dst_r1, dst_c0:dst_c1] = src_arr[src_r0:src_r1, src_c0:src_c1]

                if pad_mode == "edge" and (
                    dst_r0 > 0 or dst_r1 < patch_size or dst_c0 > 0 or dst_c1 < patch_size
                ):
                    # Pad top & bottom
                    if dst_r0 > 0:
                        patch[idx, :dst_r0, dst_c0:dst_c1] = patch[idx, dst_r0 : dst_r0 + 1, dst_c0:dst_c1]
                    if dst_r1 < patch_size:
                        patch[idx, dst_r1:, dst_c0:dst_c1] = patch[idx, dst_r1 - 1 : dst_r1, dst_c0:dst_c1]
                    # Pad left & right across full height
                    if dst_c0 > 0:
                        patch[idx, :, :dst_c0] = patch[idx, :, dst_c0 : dst_c0 + 1]
                    if dst_c1 < patch_size:
                        patch[idx, :, dst_c1:] = patch[idx, :, dst_c1 - 1 : dst_c1]

        return patch

    def to_tensor_array(
        self,
        normalized: bool = True,
    ) -> np.ndarray:
        """Stack bands into a (C, H, W) float32 NumPy array ready for PyTorch ingestion.

        Args:
            normalized: If True, uses normalized bands strictly bounded in [0.0, 1.0].
                        If False, uses calibrated decibel bands.

        Returns:
            Contiguous (3, H, W) np.float32 array.
        """
        if normalized:
            bands_to_use = []
            for name, alias in [
                ("VV_normalized", "VV_dB_norm"),
                ("VH_normalized", "VH_dB_norm"),
                ("ratio_normalized", "ratio_dB_norm"),
            ]:
                if name in self.bands:
                    bands_to_use.append(self.bands[name])
                elif alias in self.bands:
                    bands_to_use.append(self.bands[alias])
                else:
                    raise KeyError(f"Normalized band '{name}' not found in ARD bands.")
        else:
            bands_to_use = [self.bands["VV_dB"], self.bands["VH_dB"], self.bands["ratio_dB"]]

        stacked = np.stack([np.asarray(b, dtype=np.float32) for b in bands_to_use], axis=0)
        return np.ascontiguousarray(stacked)

    def to_ard_metadata(self) -> ARDMetadata:
        """Return standardized ARD metadata contract representation."""
        return ARDMetadata(
            scene_id=self.scene_id,
            acquisition_time=self.acquisition_time,
            crs=self.crs,
            bbox=self.bbox,
            shape=self.shape,
            pixel_spacing=self.pixel_spacing,
            band_names=self.band_names,
            band_stats=self.band_stats,
            is_simulated=self.is_simulated,
        )

    def save(self, directory_path: Union[str, Path]) -> Path:
        """Serialize ARD scene to a directory containing metadata.json and bands.npz.

        Args:
            directory_path: Directory where products will be saved.

        Returns:
            Path object of the directory.
        """
        dir_p = Path(directory_path)
        dir_p.mkdir(parents=True, exist_ok=True)

        # 1. Save compressed bands archive
        bands_dict = {name: np.asarray(arr) for name, arr in self.bands.items()}
        npz_file = dir_p / "bands.npz"
        np.savez_compressed(npz_file, **bands_dict)

        # 2. Save metadata.json
        meta_payload: Dict[str, Any] = {
            "scene_id": self.scene_id,
            "acquisition_time": self.acquisition_time.isoformat(),
            "crs": self.crs,
            "bbox": {
                "min_lat": float(self.bbox.min_lat),
                "min_lon": float(self.bbox.min_lon),
                "max_lat": float(self.bbox.max_lat),
                "max_lon": float(self.bbox.max_lon),
            },
            "shape": list(self.shape),
            "pixel_spacing": float(self.pixel_spacing),
            "band_names": self.band_names,
            "band_stats": self.band_stats,
            "is_simulated": bool(self.is_simulated),
            "simulation_disclaimer": (
                "SYNTHETIC RADAR DATA: Generated for research and pipeline validation. "
                "Do not use as genuine satellite observations."
                if self.is_simulated
                else None
            ),
            "extra_properties": self.extra_properties,
        }

        if self.metadata is not None:
            meta_payload["scene_metadata"] = self.metadata.model_dump(mode="json")
        if self.ground_truth is not None:
            meta_payload["ground_truth"] = self.ground_truth.model_dump(mode="json")

        json_file = dir_p / "metadata.json"
        with open(json_file, "w", encoding="utf-8") as f:
            json.dump(meta_payload, f, indent=2)

        # 3. Save dedicated ground_truth.json if ground truth annotations exist
        if self.ground_truth is not None:
            gt_file = dir_p / "ground_truth.json"
            gt_payload = self.ground_truth.model_dump(mode="json")
            if self.is_simulated:
                gt_payload["is_simulated"] = True
                gt_payload["simulation_disclaimer"] = (
                    "SYNTHETIC GROUND TRUTH: Annotations generated synthetically for training and validation."
                )
            with open(gt_file, "w", encoding="utf-8") as f:
                json.dump(gt_payload, f, indent=2)

        return dir_p

    @classmethod
    def load(cls, directory_path: Union[str, Path]) -> "AnalysisReadySARScene":
        """Load and reconstruct an AnalysisReadySARScene from a directory.

        Args:
            directory_path: Path to directory containing metadata.json and bands.npz.

        Returns:
            Reconstructed AnalysisReadySARScene instance.
        """
        dir_p = Path(directory_path)
        json_file = dir_p / "metadata.json"
        npz_file = dir_p / "bands.npz"

        if not json_file.exists():
            raise FileNotFoundError(f"Missing metadata.json in ARD directory: {dir_p}")
        if not npz_file.exists():
            raise FileNotFoundError(f"Missing bands.npz in ARD directory: {dir_p}")

        with open(json_file, "r", encoding="utf-8") as f:
            meta_payload = json.load(f)

        bands: Dict[str, np.ndarray] = {}
        with np.load(npz_file) as loaded_npz:
            for key in loaded_npz.files:
                bands[key] = loaded_npz[key]

        bbox = BoundingBox(**meta_payload["bbox"])

        scene_metadata = None
        if "scene_metadata" in meta_payload and meta_payload["scene_metadata"]:
            scene_metadata = SARSceneMetadata(**meta_payload["scene_metadata"])

        ground_truth = None
        gt_file = dir_p / "ground_truth.json"
        if gt_file.exists():
            with open(gt_file, "r", encoding="utf-8") as f:
                ground_truth = SyntheticGroundTruth(**json.load(f))
        elif "ground_truth" in meta_payload and meta_payload["ground_truth"]:
            ground_truth = SyntheticGroundTruth(**meta_payload["ground_truth"])

        return cls(
            scene_id=meta_payload["scene_id"],
            acquisition_time=datetime.fromisoformat(meta_payload["acquisition_time"]),
            crs=meta_payload.get("crs", "EPSG:4326"),
            bbox=bbox,
            shape=tuple(meta_payload["shape"]),
            pixel_spacing=float(meta_payload.get("pixel_spacing", 10.0)),
            bands=bands,
            band_stats=meta_payload.get("band_stats", {}),
            metadata=scene_metadata,
            ground_truth=ground_truth,
            is_simulated=meta_payload.get("is_simulated", True),
            extra_properties=meta_payload.get("extra_properties", {}),
        )

    @classmethod
    def from_preprocessed(
        cls,
        result: Any,
        extra_properties: Optional[Dict[str, Any]] = None,
    ) -> "AnalysisReadySARScene":
        """Construct an AnalysisReadySARScene directly from a PreprocessedSARResult.

        Bridges output from Plan 02-02 into standard ARD packaging.
        """
        metadata = getattr(result, "metadata", None)
        ground_truth = getattr(result, "ground_truth", None)

        shape = getattr(result, "shape", (512, 512))
        pixel_spacing = getattr(result, "pixel_spacing", 10.0)
        is_simulated = getattr(result, "is_simulated", True)

        # Extract or construct BoundingBox
        if metadata and hasattr(metadata, "footprint") and isinstance(metadata.footprint, dict):
            coords = metadata.footprint.get("coordinates", [[]])[0]
            if coords:
                min_lon = min(pt[0] for pt in coords)
                max_lon = max(pt[0] for pt in coords)
                min_lat = min(pt[1] for pt in coords)
                max_lat = max(pt[1] for pt in coords)
                bbox = BoundingBox(min_lat=min_lat, min_lon=min_lon, max_lat=max_lat, max_lon=max_lon)
            else:
                bbox = BoundingBox(min_lat=0.0, min_lon=0.0, max_lat=shape[0] * 0.001, max_lon=shape[1] * 0.001)
        else:
            bbox = BoundingBox(min_lat=0.0, min_lon=0.0, max_lat=shape[0] * 0.001, max_lon=shape[1] * 0.001)

        scene_id = metadata.scene_id if metadata else "ARD_SCENE_DEFAULT"
        acquisition_time = metadata.acquisition_time if metadata else datetime.now(timezone.utc)

        # Build bands dictionary
        bands: Dict[str, np.ndarray] = {
            "VV_dB": np.asarray(getattr(result, "vv_db"), dtype=np.float32),
            "VH_dB": np.asarray(getattr(result, "vh_db"), dtype=np.float32),
            "ratio_dB": np.asarray(getattr(result, "ratio_db"), dtype=np.float32),
            "valid_mask": np.asarray(getattr(result, "valid_mask"), dtype=bool),
        }

        # Include normalized ML-ready bands if present
        if hasattr(result, "vv_normalized") and result.vv_normalized is not None:
            bands["VV_normalized"] = np.asarray(result.vv_normalized, dtype=np.float32)
            bands["VV_dB_norm"] = bands["VV_normalized"]
        if hasattr(result, "vh_normalized") and result.vh_normalized is not None:
            bands["VH_normalized"] = np.asarray(result.vh_normalized, dtype=np.float32)
            bands["VH_dB_norm"] = bands["VH_normalized"]
        if hasattr(result, "ratio_normalized") and result.ratio_normalized is not None:
            bands["ratio_normalized"] = np.asarray(result.ratio_normalized, dtype=np.float32)
            bands["ratio_dB_norm"] = bands["ratio_normalized"]

        return cls(
            scene_id=scene_id,
            acquisition_time=acquisition_time,
            crs="EPSG:4326",
            bbox=bbox,
            shape=shape,
            pixel_spacing=pixel_spacing,
            bands=bands,
            metadata=metadata,
            ground_truth=ground_truth,
            is_simulated=is_simulated,
            extra_properties=extra_properties or {},
        )

    def to_rgb_array(self, **kwargs: Any) -> np.ndarray:
        """Generate an 8-bit false-color RGB preview array using SARPreviewGenerator."""
        from core.sar.preview import SARPreviewGenerator
        return SARPreviewGenerator.generate_rgb_array(self, **kwargs)

    def save_preview(self, output_path: Union[str, Path], **kwargs: Any) -> Path:
        """Save an 8-bit false-color preview PNG using SARPreviewGenerator."""
        from core.sar.preview import SARPreviewGenerator
        return SARPreviewGenerator.save_preview_png(self, output_path=output_path, **kwargs)
