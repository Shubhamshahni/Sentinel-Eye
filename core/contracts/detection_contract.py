"""Future-proofing data contracts for AI detections and dark vessel correlation."""

from datetime import datetime, timezone
from enum import Enum
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union
from pydantic import BaseModel, Field, field_validator

from core.contracts.ais_contract import AISRecord
from core.contracts.types import BoundingBox, GeoPoint
from core.utils.geo import haversine_distance


class OilSpillSeverityEnum(str, Enum):
    """Categorical severity levels for marine oil spill detections."""

    HEAVY = "HEAVY"                      # Thick crude oil discharge, extreme capillary wave damping (>= 9 dB)
    MODERATE = "MODERATE"                # Standard mineral/refined oil slick (6 - 9 dB damping)
    LIGHT_SHEEN = "LIGHT_SHEEN"          # Thin hydrocarbon sheen (4 - 6 dB damping)
    LOOK_ALIKE_SUSPECT = "LOOK_ALIKE_SUSPECT"  # Biogenic film / low-wind calm area (< 5.5 dB damping)
    UNCERTAIN = "UNCERTAIN"              # Marginal contrast or ambiguous polarimetric signature


class VesselDetection(BaseModel):
    """Deep learning and radar vessel candidate detection from SAR imagery."""

    detection_id: str = Field(..., description="Unique detection instance identifier")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Detection confidence probability [0.0 - 1.0]")
    bbox: Tuple[float, float, float, float] = Field(
        ...,
        description="Bounding box in image coordinates (ymin, xmin, ymax, xmax)",
    )
    location: GeoPoint = Field(..., description="Georeferenced geographic coordinate of vessel centroid")
    estimated_length_m: Optional[float] = Field(default=None, gt=0.0, description="Estimated vessel length in meters")
    estimated_width_m: Optional[float] = Field(default=None, gt=0.0, description="Estimated vessel width in meters")
    scene_id: Optional[str] = Field(default=None, description="Source SAR scene identifier")

    # Extended physical & explainability attributes (Plan 03-02)
    center_pixel: Optional[Tuple[float, float]] = Field(
        default=None,
        description="Sub-pixel centroid coordinates (row, col)",
    )
    estimated_heading_deg: Optional[float] = Field(
        default=None,
        ge=0.0,
        lt=360.0,
        description="Estimated vessel orientation in degrees [0, 360) from North",
    )
    peak_vv_db: Optional[float] = Field(
        default=None,
        description="Peak backscatter in co-pol VV channel in dB",
    )
    peak_vh_db: Optional[float] = Field(
        default=None,
        description="Peak backscatter in cross-pol VH channel in dB",
    )
    rcs_contrast_db: Optional[float] = Field(
        default=None,
        description="RCS contrast elevation above ambient ocean clutter in dB",
    )
    pixel_count: int = Field(
        default=1,
        ge=1,
        description="Number of connected pixels belonging to target cluster",
    )
    detection_time: Optional[datetime] = Field(
        default=None,
        description="UTC observation timestamp of detected vessel",
    )
    explainability_flags: List[str] = Field(
        default_factory=list,
        description="List of physical reasoning criteria justifying detection and confidence",
    )
    is_simulated_ground_truth: bool = Field(
        default=False,
        description="Flag explicitly distinguishing algorithmic detections (False) from ground truth (True)",
    )

    @field_validator("detection_id")
    @classmethod
    def validate_detection_id(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("detection_id cannot be empty")
        return v


class VesselDetectionResult(BaseModel):
    """Aggregate result container for vessel target detection on a SAR scene."""

    scene_id: str = Field(..., description="Source SAR scene granule identifier")
    vessels: List[VesselDetection] = Field(default_factory=list, description="List of detected vessel targets")
    total_vessels_detected: int = Field(default=0, ge=0, description="Total count of detected vessels")
    execution_time_ms: float = Field(default=0.0, ge=0.0, description="Pipeline processing latency in milliseconds")
    algorithm_name: str = Field(
        default="Adaptive-DualPol-CFAR-Detector",
        description="Name of the vessel detection algorithm employed",
    )
    ocean_clutter_stats: Dict[str, float] = Field(
        default_factory=dict,
        description="Estimated ambient sea clutter summary statistics (mean_vv_db, mean_vh_db, etc.)",
    )
    is_simulated_ground_truth: bool = Field(
        default=False,
        description="Explicit demarcation indicating algorithmic output vs synthetic ground truth",
    )


class OilSpillPolygon(BaseModel):
    """Segmented marine oil spill or slick polygon boundary."""

    spill_id: str = Field(..., description="Unique oil spill event identifier")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Segmentation mask confidence [0.0 - 1.0]")
    geometry: Dict[str, Any] = Field(..., description="GeoJSON Polygon or MultiPolygon geometry dictionary")
    area_sq_km: float = Field(..., ge=0.0, description="Estimated slick surface area in square kilometers")
    detection_time: datetime = Field(..., description="UTC acquisition timestamp of the detected spill")
    scene_id: Optional[str] = Field(default=None, description="Source SAR scene identifier")

    # Extended physical & explainability attributes (Plan 03-01)
    centroid_geo: Optional[GeoPoint] = Field(
        default=None,
        description="WGS-84 geographic coordinate of slick center of mass",
    )
    pixel_bbox: Optional[Tuple[int, int, int, int]] = Field(
        default=None,
        description="Pixel bounding box in raster coordinates (min_row, min_col, max_row, max_col)",
    )
    mean_damping_db: Optional[float] = Field(
        default=None,
        description="Estimated average wave damping in dB below ambient ocean clutter",
    )
    max_damping_db: Optional[float] = Field(
        default=None,
        description="Peak wave damping in dB below ambient ocean clutter",
    )
    severity: str = Field(
        default="MODERATE",
        description="Severity classification: HEAVY, MODERATE, LIGHT_SHEEN, LOOK_ALIKE_SUSPECT, UNCERTAIN",
    )
    major_axis_m: Optional[float] = Field(
        default=None,
        gt=0.0,
        description="Estimated equivalent ellipse major semi-axis in meters",
    )
    minor_axis_m: Optional[float] = Field(
        default=None,
        gt=0.0,
        description="Estimated equivalent ellipse minor semi-axis in meters",
    )
    orientation_deg: Optional[float] = Field(
        default=None,
        ge=0.0,
        lt=360.0,
        description="Slick orientation angle in degrees [0, 360)",
    )
    is_look_alike_suspect: bool = Field(
        default=False,
        description="True if feature shows shallow damping or biogenic look-alike characteristics",
    )
    explainability_flags: List[str] = Field(
        default_factory=list,
        description="List of physical reasoning criteria justifying detection and confidence",
    )
    is_simulated_ground_truth: bool = Field(
        default=False,
        description="Flag explicitly distinguishing algorithmic detections (False) from ground truth (True)",
    )

    @field_validator("spill_id")
    @classmethod
    def validate_spill_id(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("spill_id cannot be empty")
        return v

    @field_validator("geometry")
    @classmethod
    def validate_geometry(cls, v: Dict[str, Any]) -> Dict[str, Any]:
        if "type" not in v or "coordinates" not in v:
            raise ValueError("geometry must be a valid GeoJSON object with 'type' and 'coordinates'")
        if v["type"] not in ["Polygon", "MultiPolygon"]:
            raise ValueError(f"geometry type must be Polygon or MultiPolygon, got {v['type']}")
        return v


class OilSpillDetectionResult(BaseModel):
    """Aggregate result container for oil spill segmentation on a SAR scene."""

    scene_id: str = Field(..., description="Source SAR scene granule identifier")
    spills: List[OilSpillPolygon] = Field(default_factory=list, description="List of segmented oil spill polygons")
    total_spill_area_sq_km: float = Field(default=0.0, ge=0.0, description="Total detected spill area in km²")
    execution_time_ms: float = Field(default=0.0, ge=0.0, description="Pipeline processing latency in milliseconds")
    algorithm_name: str = Field(
        default="Adaptive-Polarimetric-Segmenter",
        description="Name of the segmentation algorithm employed",
    )
    ocean_clutter_stats: Dict[str, float] = Field(
        default_factory=dict,
        description="Estimated ambient sea clutter summary statistics (mean_vv_db, std_vv_db, etc.)",
    )
    is_simulated_ground_truth: bool = Field(
        default=False,
        description="Explicit demarcation indicating algorithmic output vs synthetic ground truth",
    )


class DarkVesselCandidate(BaseModel):
    """SAR vessel detection that lacks corresponding AIS broadcast telemetry (potential dark vessel)."""

    candidate_id: str = Field(..., description="Candidate event identifier")
    detection: VesselDetection = Field(..., description="Underlying SAR optical/radar detection")
    nearest_ais: Optional[AISRecord] = Field(default=None, description="Nearest spatio-temporal AIS match if any")
    distance_to_nearest_ais_km: Optional[float] = Field(
        default=None,
        ge=0.0,
        description="Distance to nearest AIS vessel in kilometers",
    )
    is_dark: bool = Field(default=True, description="True if no AIS transponder matched within search threshold")
    reasons: List[str] = Field(
        default_factory=list,
        description="Diagnostic explanations (e.g., 'No AIS broadcast within 5km and 30min window')",
    )


class SARSceneDetections(BaseModel):
    """Unified composite SAR scene detection result container.

    Integrates oil spill/slick segmentations and vessel target detections into a single,
    georeferenced, RFC 7946 GeoJSON-compatible contract. Preserves scene metadata,
    acquisition timestamp, geographic bounding extent, execution telemetry, and
    synthetic provenance. Serves as the primary handoff contract for Phase 4 AIS correlation.
    """

    scene_id: str = Field(..., description="Source SAR scene granule identifier")
    detection_time: datetime = Field(..., description="UTC acquisition timestamp of the detected SAR scene")
    vessels: List[VesselDetection] = Field(
        default_factory=list,
        description="List of detected and localized vessel targets",
    )
    oil_spills: List[OilSpillPolygon] = Field(
        default_factory=list,
        description="List of segmented marine oil spill and look-alike polygons",
    )
    total_vessels: int = Field(default=0, ge=0, description="Total count of detected vessels")
    total_spills: int = Field(default=0, ge=0, description="Total count of detected oil spills and look-alikes")
    total_spill_area_sq_km: float = Field(
        default=0.0,
        ge=0.0,
        description="Total detected slick area in square kilometers",
    )
    execution_time_ms: float = Field(
        default=0.0,
        ge=0.0,
        description="Total end-to-end detection pipeline processing latency in milliseconds",
    )
    bbox: Optional[BoundingBox] = Field(
        default=None,
        description="Geographic bounding box enclosing the scene extent",
    )
    is_simulated_ground_truth: bool = Field(
        default=False,
        description="Explicit demarcation indicating algorithmic output (False) vs synthetic ground truth (True)",
    )
    algorithm_metadata: Dict[str, Any] = Field(
        default_factory=dict,
        description="Detection algorithms employed, versioning, parameters, and environment metadata",
    )
    vessel_spill_correlations: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="Spatial proximity analysis between detected vessels and oil slicks (suspect polluter hints)",
    )

    def to_vessel_candidate_records(self) -> List[VesselDetection]:
        """Return list of detected vessels formatted for Phase 4 AIS correlation matching."""
        return list(self.vessels)

    def calculate_vessel_spill_distances(
        self,
        proximity_threshold_km: float = 5.0,
    ) -> List[Dict[str, Any]]:
        """Compute great-circle distances between all detected vessels and oil spill centroids.

        Provides spatial proximity ranking used to identify suspect polluter candidates.

        Args:
            proximity_threshold_km: Distance in km below which a vessel is flagged as
                                    suspect adjacent to a spill (default: 5.0 km).

        Returns:
            List of correlation records containing vessel ID, spill ID, distance in km and nm,
            and adjacency flag.
        """
        correlations: List[Dict[str, Any]] = []

        for vessel in self.vessels:
            v_loc = vessel.location
            for spill in self.oil_spills:
                s_loc = spill.centroid_geo
                if s_loc is None and "coordinates" in spill.geometry:
                    # Invert GeoJSON coordinates to calculate approximate centroid
                    coords = spill.geometry["coordinates"][0]
                    if coords:
                        mean_lon = sum(pt[0] for pt in coords) / len(coords)
                        mean_lat = sum(pt[1] for pt in coords) / len(coords)
                        s_loc = GeoPoint(lat=mean_lat, lon=mean_lon)

                if s_loc is not None:
                    dist_km = haversine_distance(v_loc, s_loc, unit="km")
                    dist_nm = haversine_distance(v_loc, s_loc, unit="nm")
                    correlations.append(
                        {
                            "vessel_id": vessel.detection_id,
                            "vessel_location": {"lat": v_loc.lat, "lon": v_loc.lon},
                            "spill_id": spill.spill_id,
                            "spill_location": {"lat": s_loc.lat, "lon": s_loc.lon},
                            "distance_km": round(dist_km, 3),
                            "distance_nm": round(dist_nm, 3),
                            "is_adjacent": dist_km <= proximity_threshold_km,
                            "spill_severity": spill.severity,
                            "is_look_alike": spill.is_look_alike_suspect,
                        }
                    )

        # Sort by distance ascending
        correlations.sort(key=lambda x: x["distance_km"])
        self.vessel_spill_correlations = correlations
        return correlations

    def to_geojson_feature_collection(self, layer: str = "all") -> Dict[str, Any]:
        """Convert detections to an RFC 7946-compliant GeoJSON FeatureCollection dictionary.

        Args:
            layer: Which detections to include: 'all', 'vessels', or 'spills'.

        Returns:
            GeoJSON FeatureCollection dictionary.
        """
        features: List[Dict[str, Any]] = []
        layer_lower = layer.lower().strip()

        if layer_lower in ("all", "vessels"):
            for v in self.vessels:
                features.append(
                    {
                        "type": "Feature",
                        "geometry": {
                            "type": "Point",
                            "coordinates": [v.location.lon, v.location.lat],
                        },
                        "properties": {
                            "feature_type": "vessel",
                            "detection_id": v.detection_id,
                            "confidence": v.confidence,
                            "scene_id": v.scene_id or self.scene_id,
                            "estimated_length_m": v.estimated_length_m,
                            "estimated_width_m": v.estimated_width_m,
                            "estimated_heading_deg": v.estimated_heading_deg,
                            "rcs_contrast_db": v.rcs_contrast_db,
                            "peak_vv_db": v.peak_vv_db,
                            "peak_vh_db": v.peak_vh_db,
                            "pixel_count": v.pixel_count,
                            "detection_time": v.detection_time.isoformat() if v.detection_time else None,
                            "bbox_raster": list(v.bbox),
                            "explainability_flags": v.explainability_flags,
                            "is_simulated_ground_truth": v.is_simulated_ground_truth,
                        },
                    }
                )

        if layer_lower in ("all", "spills"):
            for s in self.oil_spills:
                features.append(
                    {
                        "type": "Feature",
                        "geometry": s.geometry,
                        "properties": {
                            "feature_type": "oil_spill",
                            "spill_id": s.spill_id,
                            "confidence": s.confidence,
                            "scene_id": s.scene_id or self.scene_id,
                            "area_sq_km": s.area_sq_km,
                            "severity": s.severity,
                            "mean_damping_db": s.mean_damping_db,
                            "max_damping_db": s.max_damping_db,
                            "major_axis_m": s.major_axis_m,
                            "minor_axis_m": s.minor_axis_m,
                            "orientation_deg": s.orientation_deg,
                            "is_look_alike_suspect": s.is_look_alike_suspect,
                            "detection_time": s.detection_time.isoformat(),
                            "centroid_geo": (
                                {"lat": s.centroid_geo.lat, "lon": s.centroid_geo.lon}
                                if s.centroid_geo
                                else None
                            ),
                            "explainability_flags": s.explainability_flags,
                            "is_simulated_ground_truth": s.is_simulated_ground_truth,
                        },
                    }
                )

        return {
            "type": "FeatureCollection",
            "properties": {
                "scene_id": self.scene_id,
                "detection_time": self.detection_time.isoformat(),
                "total_vessels": len(self.vessels),
                "total_spills": len(self.oil_spills),
                "total_spill_area_sq_km": self.total_spill_area_sq_km,
                "is_simulated_ground_truth": self.is_simulated_ground_truth,
            },
            "features": features,
        }

    def save_detections(self, output_dir: Union[str, Path]) -> Path:
        """Serialize detections manifest and GeoJSON feature collections to an output directory.

        Produces:
        - `detections.json`: Full Pydantic contract state
        - `vessels.geojson`: Standalone GeoJSON of detected vessels
        - `spills.geojson`: Standalone GeoJSON of detected oil slicks
        - `all_detections.geojson`: Unified multi-layer GeoJSON

        Args:
            output_dir: Target folder to store detection artifacts.

        Returns:
            Path object pointing to the output directory.
        """
        out_p = Path(output_dir)
        out_p.mkdir(parents=True, exist_ok=True)

        # 1. Full Pydantic JSON manifest
        json_file = out_p / "detections.json"
        with open(json_file, "w", encoding="utf-8") as f:
            f.write(self.model_dump_json(indent=2))

        # 2. Vessels GeoJSON
        vessels_file = out_p / "vessels.geojson"
        with open(vessels_file, "w", encoding="utf-8") as f:
            json.dump(self.to_geojson_feature_collection(layer="vessels"), f, indent=2)

        # 3. Spills GeoJSON
        spills_file = out_p / "spills.geojson"
        with open(spills_file, "w", encoding="utf-8") as f:
            json.dump(self.to_geojson_feature_collection(layer="spills"), f, indent=2)

        # 4. Combined GeoJSON
        combined_file = out_p / "all_detections.geojson"
        with open(combined_file, "w", encoding="utf-8") as f:
            json.dump(self.to_geojson_feature_collection(layer="all"), f, indent=2)

        return out_p

    @classmethod
    def load_detections(cls, path: Union[str, Path]) -> "SARSceneDetections":
        """Reconstruct a SARSceneDetections instance from a file or directory.

        Args:
            path: Path to `detections.json` or directory containing `detections.json`.

        Returns:
            Reconstructed SARSceneDetections instance.
        """
        p = Path(path)
        if p.is_dir():
            target_file = p / "detections.json"
        else:
            target_file = p

        if not target_file.exists():
            raise FileNotFoundError(f"Detection manifest not found: {target_file}")

        with open(target_file, "r", encoding="utf-8") as f:
            return cls.model_validate_json(f.read())


class DetectionEvaluationReport(BaseModel):
    """Automated benchmark evaluation report comparing algorithmic detections against ground truth.

    Guarantees strict scientific integrity:
    - Never influences detection inference or threshold tuning.
    - Explicitly demarcates synthetic benchmark status (`is_simulated_benchmark=True`).
    """

    scene_id: str = Field(..., description="Source SAR scene granule identifier")
    evaluation_timestamp: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="UTC timestamp when the evaluation was computed",
    )
    slick_metrics: Dict[str, float] = Field(
        default_factory=dict,
        description="Quantitative oil spill segmentation metrics (IoU, precision, recall, area error)",
    )
    vessel_metrics: Dict[str, float] = Field(
        default_factory=dict,
        description="Quantitative vessel detection metrics (precision, recall, F1, localization error)",
    )
    evaluation_summary: str = Field(
        ...,
        description="Executive human-readable evaluation summary and benchmark verdict",
    )
    is_simulated_benchmark: bool = Field(
        default=True,
        description="Always True: explicitly demarcates synthetic benchmark provenance",
    )
    benchmark_disclaimer: str = Field(
        default=(
            "SYNTHETIC BENCHMARK EVALUATION: Metrics evaluated against synthetic ground truth. "
            "Does not represent real-world Sentinel-1 operational accuracy."
        ),
        description="Required academic scientific disclaimer",
    )

    def save_report(self, output_path: Union[str, Path]) -> Path:
        """Persist evaluation report to a JSON file.

        Args:
            output_path: Target JSON file path or directory.

        Returns:
            Path object to written report JSON.
        """
        out_p = Path(output_path)
        if out_p.is_dir() or not out_p.suffix:
            out_p.mkdir(parents=True, exist_ok=True)
            target = out_p / "evaluation_report.json"
        else:
            out_p.parent.mkdir(parents=True, exist_ok=True)
            target = out_p

        with open(target, "w", encoding="utf-8") as f:
            f.write(self.model_dump_json(indent=2))
        return target

    @classmethod
    def load_report(cls, path: Union[str, Path]) -> "DetectionEvaluationReport":
        """Load an evaluation report from JSON file.

        Args:
            path: Path to evaluation report JSON file or directory.

        Returns:
            Reconstructed DetectionEvaluationReport instance.
        """
        p = Path(path)
        if p.is_dir():
            target_file = p / "evaluation_report.json"
        else:
            target_file = p

        if not target_file.exists():
            raise FileNotFoundError(f"Evaluation report not found: {target_file}")

        with open(target_file, "r", encoding="utf-8") as f:
            return cls.model_validate_json(f.read())
