"""High-Visibility Visual Detection Overlay Generator for SAR Scenes.

Composites detected vessel bounding boxes, oil spill segmentation contours,
look-alike suspect areas, and radar target centroids directly atop 8-bit false-color
SAR preview images using Pillow.

Key Features:
- Preserves radiometric false-color context (open sea, damped slick, corner-reflector vessel).
- Semi-transparent polygon tinting for oil slick boundaries with high-contrast outlines.
- Distinct visual styling distinguishing confirmed crude slicks (Magenta) from look-alike suspects (Amber/Orange).
- Bright yellow bounding boxes, sub-pixel centroid crosshairs, and physical attribute annotations for vessels.
- Top operator summary banner and bottom legend key.
- Generates 8-bit RGB NumPy arrays of shape (H, W, 3) and persists PNG products with embedded metadata.
"""

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from PIL.PngImagePlugin import PngInfo

from core.contracts.detection_contract import SARSceneDetections
from core.sar.ard import AnalysisReadySARScene


class DetectionOverlayGenerator:
    """Renders high-visibility detection overlays atop false-color SAR previews."""

    # Color Palette (RGB / RGBA)
    COLOR_VESSEL_BOX: Tuple[int, int, int] = (255, 235, 20)          # Bright Electric Yellow
    COLOR_VESSEL_CROSSHAIR: Tuple[int, int, int] = (255, 255, 255)   # Crisp White
    COLOR_VESSEL_FILL: Tuple[int, int, int, int] = (255, 235, 20, 25) # Translucent Yellow tint

    COLOR_SPILL_CONFIRMED: Tuple[int, int, int] = (224, 36, 195)     # Vibrant Magenta / Hot Pink
    COLOR_SPILL_CONFIRMED_FILL: Tuple[int, int, int, int] = (224, 36, 195, 60)

    COLOR_SPILL_LOOKALIKE: Tuple[int, int, int] = (255, 145, 0)      # Warm Amber / Orange
    COLOR_SPILL_LOOKALIKE_FILL: Tuple[int, int, int, int] = (255, 145, 0, 45)

    COLOR_BANNER_BG: Tuple[int, int, int, int] = (14, 20, 30, 230)   # Deep Charcoal Navy
    COLOR_BANNER_TEXT: Tuple[int, int, int] = (240, 245, 252)        # Near White
    COLOR_PILL_BG: Tuple[int, int, int, int] = (10, 15, 22, 220)     # Opaque label backdrop

    @staticmethod
    def _get_font(size: int = 11) -> ImageFont.ImageFont:
        """Safely load a TrueType font or fallback gracefully to Pillow default font."""
        candidates = [
            "arial.ttf",
            "segoeui.ttf",
            "calibri.ttf",
            "DejaVuSans.ttf",
            "LiberationSans-Regular.ttf",
        ]
        for name in candidates:
            try:
                return ImageFont.truetype(name, size=size)
            except Exception:
                continue
        return ImageFont.load_default()

    @classmethod
    def render_overlay_image(
        cls,
        scene: AnalysisReadySARScene,
        detections: SARSceneDetections,
        include_banner: bool = True,
        include_legend: bool = True,
    ) -> Image.Image:
        """Render a PIL RGB Image containing detections composited over the false-color SAR preview.

        Args:
            scene: Source AnalysisReadySARScene instance.
            detections: SARSceneDetections container with detected vessels and slicks.
            include_banner: Whether to overlay top operator status banner.
            include_legend: Whether to overlay bottom color legend strip.

        Returns:
            Pillow RGB Image of dimensions (W, H).
        """
        # 1. Generate base 8-bit false-color RGB array (H, W, 3)
        base_rgb = scene.to_rgb_array()
        h, w, _ = base_rgb.shape

        base_img = Image.fromarray(base_rgb).convert("RGBA")
        overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)
        font = cls._get_font(size=11)
        font_small = cls._get_font(size=10)

        # 2. Render Oil Spill Polygons
        for spill in detections.oil_spills:
            coords = spill.geometry.get("coordinates", [[]])[0]
            if len(coords) < 3:
                continue

            # Convert (lon, lat) to (x, y) = (col, row)
            pixel_pts: List[Tuple[int, int]] = []
            for pt in coords:
                lon, lat = pt[0], pt[1]
                r, c = scene.geo_to_pixel(lat, lon, clamp=True)
                pixel_pts.append((int(c), int(r)))

            if len(pixel_pts) < 3:
                continue

            is_lookalike = spill.is_look_alike_suspect
            outline_col = cls.COLOR_SPILL_LOOKALIKE if is_lookalike else cls.COLOR_SPILL_CONFIRMED
            fill_col = cls.COLOR_SPILL_LOOKALIKE_FILL if is_lookalike else cls.COLOR_SPILL_CONFIRMED_FILL

            # Draw translucent polygon fill
            draw.polygon(pixel_pts, fill=fill_col)

            # Draw solid boundary contour
            draw.line(pixel_pts + [pixel_pts[0]], fill=outline_col + (255,), width=2)

            # Draw polygon vertices as subtle dots
            for px, py in pixel_pts[::4]:
                draw.ellipse([px - 2, py - 2, px + 2, py + 2], fill=outline_col + (255,))

            # Annotation Label
            min_x = min(p[0] for p in pixel_pts)
            min_y = min(p[1] for p in pixel_pts)
            tag = "LOOK-ALIKE" if is_lookalike else spill.severity
            label = f"{spill.spill_id} [{tag}] {spill.area_sq_km:.2f} km²"

            # Measure text width/height
            bbox_t = font_small.getbbox(label)
            tw = bbox_t[2] - bbox_t[0]
            th = bbox_t[3] - bbox_t[1]

            lx = max(4, min(min_x, w - tw - 8))
            ly = max(26 if include_banner else 4, min_y - th - 6)

            # Draw dark background pill
            draw.rectangle([lx - 3, ly - 2, lx + tw + 3, ly + th + 2], fill=cls.COLOR_PILL_BG)
            draw.text((lx, ly), label, fill=outline_col, font=font_small)

        # 3. Render Vessel Targets
        for vessel in detections.vessels:
            # Determine target center in pixel coordinates
            if vessel.center_pixel is not None:
                cr, cc = vessel.center_pixel
            else:
                cr, cc = scene.geo_to_pixel(vessel.location.lat, vessel.location.lon, clamp=True)

            cx = int(round(cc))
            cy = int(round(cr))

            # Bounding box in pixel coordinates (ymin, xmin, ymax, xmax)
            ymin, xmin, ymax, xmax = vessel.bbox
            bx0 = int(round(xmin))
            by0 = int(round(ymin))
            bx1 = int(round(xmax))
            by1 = int(round(ymax))

            # Ensure minimum visual bounding box size (at least 14x14 pixels)
            pad_x = max(0, (14 - (bx1 - bx0)) // 2)
            pad_y = max(0, (14 - (by1 - by0)) // 2)
            bx0 = max(0, bx0 - pad_x)
            by0 = max(0, by0 - pad_y)
            bx1 = min(w - 1, bx1 + pad_x)
            by1 = min(h - 1, by1 + pad_y)

            # Draw subtle box tint and bold yellow rectangle
            draw.rectangle([bx0, by0, bx1, by1], fill=cls.COLOR_VESSEL_FILL, outline=cls.COLOR_VESSEL_BOX + (255,), width=2)

            # Draw white center crosshair (+)
            cross_r = 5
            draw.line([(cx - cross_r, cy), (cx + cross_r, cy)], fill=cls.COLOR_VESSEL_CROSSHAIR + (255,), width=1)
            draw.line([(cx, cy - cross_r), (cx, cy + cross_r)], fill=cls.COLOR_VESSEL_CROSSHAIR + (255,), width=1)

            # Text label: ID, confidence, length
            pct = int(round(vessel.confidence * 100))
            v_label = f"{vessel.detection_id}: {pct}%"
            if vessel.estimated_length_m is not None:
                v_label += f" | {int(round(vessel.estimated_length_m))}m"

            bbox_v = font_small.getbbox(v_label)
            vtw = bbox_v[2] - bbox_v[0]
            vth = bbox_v[3] - bbox_v[1]

            vx = max(4, min(bx0, w - vtw - 8))
            vy = max(26 if include_banner else 4, by0 - vth - 5)
            if vy < 26 and include_banner:
                vy = min(h - 26, by1 + 4)

            # Draw dark pill background
            draw.rectangle([vx - 3, vy - 2, vx + vtw + 3, vy + vth + 2], fill=cls.COLOR_PILL_BG)
            draw.text((vx, vy), v_label, fill=cls.COLOR_VESSEL_BOX, font=font_small)

        # 4. Render Operator Header Banner
        if include_banner and h >= 120 and w >= 250:
            banner_h = 24
            draw.rectangle([0, 0, w, banner_h], fill=cls.COLOR_BANNER_BG)
            banner_text = (
                f"Sentinel Eye v1.0 | Scene: {scene.scene_id} | "
                f"Vessels: {detections.total_vessels} | Spills: {detections.total_spills} "
                f"({detections.total_spill_area_sq_km:.2f} km²)"
            )
            draw.text((8, 4), banner_text, fill=cls.COLOR_BANNER_TEXT, font=font)

        # 5. Render Legend Key Footer
        if include_legend and h >= 160 and w >= 360:
            legend_h = 22
            ly0 = h - legend_h
            draw.rectangle([0, ly0, w, h], fill=cls.COLOR_BANNER_BG)

            # Items: (color, label)
            legend_items = [
                (cls.COLOR_VESSEL_BOX, "Vessel"),
                (cls.COLOR_SPILL_CONFIRMED, "Oil Slick"),
                (cls.COLOR_SPILL_LOOKALIKE, "Look-Alike"),
                ((0, 180, 200), "Open Sea"),
                ((140, 110, 80), "Land Mask"),
            ]

            cur_x = 10
            for col, txt in legend_items:
                # Color swatch box
                draw.rectangle([cur_x, ly0 + 5, cur_x + 10, ly0 + 15], fill=col + (255,))
                cur_x += 14
                draw.text((cur_x, ly0 + 3), txt, fill=cls.COLOR_BANNER_TEXT, font=font_small)
                bbox_i = font_small.getbbox(txt)
                cur_x += (bbox_i[2] - bbox_i[0]) + 16

        # 6. Alpha composite over base image
        composite = Image.alpha_composite(base_img, overlay).convert("RGB")
        return composite

    @classmethod
    def render_overlay_array(
        cls,
        scene: AnalysisReadySARScene,
        detections: SARSceneDetections,
        include_banner: bool = True,
        include_legend: bool = True,
    ) -> np.ndarray:
        """Render detection overlay and return as an (H, W, 3) uint8 NumPy RGB array.

        Args:
            scene: Source AnalysisReadySARScene instance.
            detections: SARSceneDetections container.
            include_banner: Overlay top operator header banner.
            include_legend: Overlay bottom color legend strip.

        Returns:
            NumPy array of shape (H, W, 3) and dtype uint8.
        """
        img = cls.render_overlay_image(
            scene=scene,
            detections=detections,
            include_banner=include_banner,
            include_legend=include_legend,
        )
        return np.asarray(img, dtype=np.uint8)

    @classmethod
    def save_overlay_png(
        cls,
        scene: AnalysisReadySARScene,
        detections: SARSceneDetections,
        output_path: Union[str, Path],
        include_banner: bool = True,
        include_legend: bool = True,
    ) -> Path:
        """Render detection overlay and persist as an inspection PNG file with embedded metadata.

        Args:
            scene: Source AnalysisReadySARScene.
            detections: SARSceneDetections container.
            output_path: File path where the overlay PNG will be saved.
            include_banner: Overlay top operator header banner.
            include_legend: Overlay bottom color legend strip.

        Returns:
            Path object pointing to the written PNG file.
        """
        out_p = Path(output_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)

        img = cls.render_overlay_image(
            scene=scene,
            detections=detections,
            include_banner=include_banner,
            include_legend=include_legend,
        )

        # Embed contextual radar & detection metadata into PNG text chunks
        pnginfo = PngInfo()
        pnginfo.add_text("System", "Sentinel Eye v1.0 Detection Engine")
        pnginfo.add_text("SceneID", str(scene.scene_id))
        pnginfo.add_text("AcquisitionTime", scene.acquisition_time.isoformat())
        pnginfo.add_text("TotalVessels", str(detections.total_vessels))
        pnginfo.add_text("TotalSpills", str(detections.total_spills))
        pnginfo.add_text("TotalSpillAreaSqKm", str(detections.total_spill_area_sq_km))
        pnginfo.add_text("ExecutionTimeMs", str(detections.execution_time_ms))
        pnginfo.add_text("IsSimulatedGroundTruth", str(detections.is_simulated_ground_truth))

        img.save(out_p, format="PNG", pnginfo=pnginfo, optimize=True)
        return out_p
