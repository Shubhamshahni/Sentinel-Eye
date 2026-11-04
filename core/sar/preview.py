"""False-Color Visual Preview Generator for SAR Scenes.

Produces 8-bit false-color RGB preview images optimized for human analyst inspection,
dashboard tile rendering, and web visualization using Pillow.

RGB False-Color Channel Assignment:
    - Red: Normalized VV backscatter ([-25.0 dB, 0.0 dB] -> [0, 255])
    - Green: Normalized VH backscatter ([-32.0 dB, -5.0 dB] -> [0, 255])
    - Blue: Normalized polarimetric ratio VV_dB - VH_dB ([2.0 dB, 18.0 dB] -> [0, 255])

Visual Feature Signatures:
    - Open Sea: Moderate VV, low VH, high ratio -> Teal / Cyan marine tone
    - Oil Slicks: Severe wave damping across all channels -> Dark Navy / Black
    - Vessels: Strong corner-reflector returns in both VV and VH -> Bright Yellow / White
    - Land / Invalid: Earthy stone / ochre mask (when masked) or high intensity orange/red
"""

import json
from pathlib import Path
from typing import Any, Dict, Optional, Tuple, Union
import numpy as np
from PIL import Image
from PIL.PngImagePlugin import PngInfo


class SARPreviewGenerator:
    """False-color 8-bit RGB preview generator for Sentinel-1 SAR products."""

    # Standard marine dynamic ranges for visual false-color contrast (in dB)
    DEFAULT_VV_RANGE: Tuple[float, float] = (-25.0, 0.0)
    DEFAULT_VH_RANGE: Tuple[float, float] = (-32.0, -5.0)
    DEFAULT_RATIO_RANGE: Tuple[float, float] = (2.0, 18.0)

    # Distinctive warm earthy stone/ochre color for masked terrestrial land & invalid pixels
    # Clearly separates land from dark oil slicks (black) and open sea (teal)
    DEFAULT_LAND_COLOR: Tuple[int, int, int] = (140, 110, 80)

    @classmethod
    def extract_scene_components(
        cls,
        scene: Any,
    ) -> Tuple[np.ndarray, np.ndarray, np.ndarray, Optional[np.ndarray], Dict[str, Any]]:
        """Extract VV_dB, VH_dB, ratio_dB, valid_mask, and metadata dict from diverse scene types."""
        metadata_dict: Dict[str, Any] = {}

        # 1. AnalysisReadySARScene
        if hasattr(scene, "bands") and isinstance(scene.bands, dict):
            bands = scene.bands
            vv = np.asarray(bands["VV_dB"], dtype=np.float32)
            vh = np.asarray(bands["VH_dB"], dtype=np.float32)
            ratio = np.asarray(bands.get("ratio_dB", vv - vh), dtype=np.float32)
            valid_mask = bands.get("valid_mask")

            metadata_dict = {
                "scene_id": getattr(scene, "scene_id", "ARD_SCENE"),
                "acquisition_time": str(getattr(scene, "acquisition_time", "")),
                "crs": getattr(scene, "crs", "EPSG:4326"),
                "pixel_spacing": str(getattr(scene, "pixel_spacing", 10.0)),
                "is_simulated": str(getattr(scene, "is_simulated", True)),
            }
            if hasattr(scene, "bbox") and scene.bbox is not None:
                metadata_dict["bbox"] = json.dumps(
                    {
                        "min_lat": float(scene.bbox.min_lat),
                        "min_lon": float(scene.bbox.min_lon),
                        "max_lat": float(scene.bbox.max_lat),
                        "max_lon": float(scene.bbox.max_lon),
                    }
                )

        # 2. PreprocessedSARResult
        elif hasattr(scene, "vv_db") and hasattr(scene, "vh_db"):
            vv = np.asarray(scene.vv_db, dtype=np.float32)
            vh = np.asarray(scene.vh_db, dtype=np.float32)
            ratio = np.asarray(getattr(scene, "ratio_db", vv - vh), dtype=np.float32)
            valid_mask = getattr(scene, "valid_mask", None)

            if hasattr(scene, "metadata") and scene.metadata is not None:
                metadata_dict = {
                    "scene_id": scene.metadata.scene_id,
                    "acquisition_time": scene.metadata.acquisition_time.isoformat(),
                    "crs": "EPSG:4326",
                    "pixel_spacing": str(scene.metadata.pixel_spacing),
                    "is_simulated": str(scene.metadata.is_simulated),
                }

        # 3. Generic dictionary
        elif isinstance(scene, dict):
            vv = np.asarray(scene.get("VV_dB", scene.get("vv_db")), dtype=np.float32)
            vh = np.asarray(scene.get("VH_dB", scene.get("vh_db")), dtype=np.float32)
            ratio = scene.get("ratio_dB", scene.get("ratio_db"))
            if ratio is None:
                ratio = vv - vh
            else:
                ratio = np.asarray(ratio, dtype=np.float32)
            valid_mask = scene.get("valid_mask")
            metadata_dict = scene.get("metadata", {})

        else:
            raise TypeError(f"Unsupported scene type for preview generation: {type(scene)}")

        mask_arr = np.asarray(valid_mask, dtype=bool) if valid_mask is not None else None
        return vv, vh, ratio, mask_arr, metadata_dict

    @classmethod
    def generate_rgb_array(
        cls,
        scene: Any,
        vv_range: Tuple[float, float] = DEFAULT_VV_RANGE,
        vh_range: Tuple[float, float] = DEFAULT_VH_RANGE,
        ratio_range: Tuple[float, float] = DEFAULT_RATIO_RANGE,
        land_color: Tuple[int, int, int] = DEFAULT_LAND_COLOR,
        mask_land: bool = True,
    ) -> np.ndarray:
        """Generate an 8-bit false-color RGB NumPy array of shape (H, W, 3).

        Args:
            scene: AnalysisReadySARScene, PreprocessedSARResult, or dictionary.
            vv_range: Radiometric clipping bounds (min_dB, max_dB) for Red channel.
            vh_range: Radiometric clipping bounds (min_dB, max_dB) for Green channel.
            ratio_range: Radiometric clipping bounds (min_dB, max_dB) for Blue channel.
            land_color: RGB tuple (0-255) assigned to invalid/land pixels when masked.
            mask_land: Whether to apply land_color to masked/invalid/NaN regions.

        Returns:
            NumPy array of shape (H, W, 3) and dtype uint8.
        """
        vv, vh, ratio, valid_mask, _ = cls.extract_scene_components(scene)

        # Clean NaN/Inf values before linear stretch
        vv_clean = np.nan_to_num(vv, nan=vv_range[0], posinf=vv_range[1], neginf=vv_range[0])
        vh_clean = np.nan_to_num(vh, nan=vh_range[0], posinf=vh_range[1], neginf=vh_range[0])
        ratio_clean = np.nan_to_num(ratio, nan=ratio_range[0], posinf=ratio_range[1], neginf=ratio_range[0])

        # Red channel: VV normalized [-25, 0] dB -> [0, 255]
        r_norm = (vv_clean - vv_range[0]) / (vv_range[1] - vv_range[0]) * 255.0
        r_uint8 = np.clip(r_norm, 0.0, 255.0).astype(np.uint8)

        # Green channel: VH normalized [-32, -5] dB -> [0, 255]
        g_norm = (vh_clean - vh_range[0]) / (vh_range[1] - vh_range[0]) * 255.0
        g_uint8 = np.clip(g_norm, 0.0, 255.0).astype(np.uint8)

        # Blue channel: ratio normalized [2, 18] dB -> [0, 255]
        b_norm = (ratio_clean - ratio_range[0]) / (ratio_range[1] - ratio_range[0]) * 255.0
        b_uint8 = np.clip(b_norm, 0.0, 255.0).astype(np.uint8)

        # Stack into (H, W, 3) RGB matrix
        rgb = np.stack([r_uint8, g_uint8, b_uint8], axis=-1)

        # Apply distinct color to land and invalid data pixels
        if mask_land:
            invalid_mask = np.zeros(vv.shape, dtype=bool)
            if valid_mask is not None:
                invalid_mask = invalid_mask | (~valid_mask)

            # Also flag any NaNs that were present in original inputs
            invalid_mask = invalid_mask | np.isnan(vv) | np.isnan(vh) | np.isnan(ratio)

            if np.any(invalid_mask):
                rgb[invalid_mask] = np.array(land_color, dtype=np.uint8)

        return rgb

    @classmethod
    def save_preview_png(
        cls,
        scene: Any,
        output_path: Union[str, Path],
        vv_range: Tuple[float, float] = DEFAULT_VV_RANGE,
        vh_range: Tuple[float, float] = DEFAULT_VH_RANGE,
        ratio_range: Tuple[float, float] = DEFAULT_RATIO_RANGE,
        land_color: Tuple[int, int, int] = DEFAULT_LAND_COLOR,
        mask_land: bool = True,
    ) -> Path:
        """Render and save an 8-bit false-color preview PNG file with embedded metadata.

        Args:
            scene: AnalysisReadySARScene, PreprocessedSARResult, or dictionary.
            output_path: File path where the PNG will be written.
            vv_range: Radiometric clipping bounds for Red channel.
            vh_range: Radiometric clipping bounds for Green channel.
            ratio_range: Radiometric clipping bounds for Blue channel.
            land_color: RGB tuple for land/invalid mask pixels.
            mask_land: Whether to apply land_color to invalid pixels.

        Returns:
            Path object pointing to the written PNG file.
        """
        out_p = Path(output_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)

        _, _, _, _, metadata_dict = cls.extract_scene_components(scene)

        rgb_array = cls.generate_rgb_array(
            scene=scene,
            vv_range=vv_range,
            vh_range=vh_range,
            ratio_range=ratio_range,
            land_color=land_color,
            mask_land=mask_land,
        )

        image = Image.fromarray(rgb_array, mode="RGB")

        # Embed geographic and simulation metadata directly into PNG chunks
        pnginfo = PngInfo()
        pnginfo.add_text("Software", "P-Senti SAR Preprocessing Engine (Plan 02-03)")
        for key, val in metadata_dict.items():
            if val is not None:
                # Rename 'bbox' to avoid colliding with Pillow's internal APNG tile extents keyword
                key_name = "geo_bbox" if key == "bbox" else key
                pnginfo.add_text(key_name, str(val))

        if metadata_dict.get("is_simulated", "True").lower() == "true":
            pnginfo.add_text(
                "Notice",
                "SYNTHETIC RADAR DATA: Produced for maritime surveillance algorithmic validation.",
            )

        image.save(out_p, format="PNG", pnginfo=pnginfo)
        return out_p


# Functional convenience aliases
def generate_rgb_array(
    scene: Any,
    vv_range: Tuple[float, float] = SARPreviewGenerator.DEFAULT_VV_RANGE,
    vh_range: Tuple[float, float] = SARPreviewGenerator.DEFAULT_VH_RANGE,
    ratio_range: Tuple[float, float] = SARPreviewGenerator.DEFAULT_RATIO_RANGE,
    land_color: Tuple[int, int, int] = SARPreviewGenerator.DEFAULT_LAND_COLOR,
    mask_land: bool = True,
) -> np.ndarray:
    """Convenience alias for SARPreviewGenerator.generate_rgb_array."""
    return SARPreviewGenerator.generate_rgb_array(
        scene=scene,
        vv_range=vv_range,
        vh_range=vh_range,
        ratio_range=ratio_range,
        land_color=land_color,
        mask_land=mask_land,
    )


def save_preview_png(
    scene: Any,
    output_path: Union[str, Path],
    vv_range: Tuple[float, float] = SARPreviewGenerator.DEFAULT_VV_RANGE,
    vh_range: Tuple[float, float] = SARPreviewGenerator.DEFAULT_VH_RANGE,
    ratio_range: Tuple[float, float] = SARPreviewGenerator.DEFAULT_RATIO_RANGE,
    land_color: Tuple[int, int, int] = SARPreviewGenerator.DEFAULT_LAND_COLOR,
    mask_land: bool = True,
) -> Path:
    """Convenience alias for SARPreviewGenerator.save_preview_png."""
    return SARPreviewGenerator.save_preview_png(
        scene=scene,
        output_path=output_path,
        vv_range=vv_range,
        vh_range=vh_range,
        ratio_range=ratio_range,
        land_color=land_color,
        mask_land=mask_land,
    )
