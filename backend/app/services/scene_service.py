"""Scene service providing discovery, inspection, and loading for canonical SAR surveillance scenarios."""

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from backend.app.core.config import get_settings
from backend.app.core.errors import ResourceNotFoundError
from backend.app.core.logging import get_logger
from core.contracts.sar_contract import SyntheticSceneConfig
from core.sar.ard import AnalysisReadySARScene
from core.sar.synthetic.scenarios import (
    get_coastal_patrol_scenario,
    get_strait_of_malacca_scenario,
)

logger = get_logger("p_senti.backend.services.scene")


class SceneService:
    """Service discovering canonical SAR surveillance scenarios and loading ARD products."""

    def __init__(self, sar_base_dir: Optional[Path] = None) -> None:
        """Initialize SceneService with sample SAR directory."""
        settings = get_settings()
        self.sar_base_dir = Path(sar_base_dir) if sar_base_dir else (settings.sample_data_path / "sar")

    def _canonical_configs(self) -> Dict[str, SyntheticSceneConfig]:
        """Return the dictionary of canonical scenario configurations."""
        return {
            "strait_of_malacca_spill": get_strait_of_malacca_scenario(),
            "coastal_patrol": get_coastal_patrol_scenario(),
        }

    def _resolve_scenario_key(self, scene_identifier: str) -> str:
        """Resolve either a scenario key or a full scene_id to the directory key.

        Args:
            scene_identifier: e.g. 'strait_of_malacca_spill' or 'SYNTHETIC_S1_IW_GRDH_STRAIT_OF_MALACCA'.

        Returns:
            Canonical directory key (e.g. 'strait_of_malacca_spill').

        Raises:
            ResourceNotFoundError: If the identifier does not match any known scenario.
        """
        canonical = self._canonical_configs()
        # Direct match on scenario key
        if scene_identifier in canonical:
            return scene_identifier

        # Match on scene_id inside config
        for key, cfg in canonical.items():
            if cfg.scene_id == scene_identifier:
                return key

        # Case-insensitive or normalized check
        norm = scene_identifier.lower().replace("-", "_")
        for key in canonical:
            if key == norm:
                return key

        raise ResourceNotFoundError(
            f"SAR scene '{scene_identifier}' not found in canonical scenario catalog.",
            details={
                "provided_identifier": scene_identifier,
                "available_scenarios": list(canonical.keys()),
            },
        )

    def list_scenes(self) -> List[Dict[str, Any]]:
        """List all available canonical SAR surveillance scenarios with descriptive metadata.

        Returns:
            List of scenario summary dictionaries.
        """
        scenes: List[Dict[str, Any]] = []
        canonical = self._canonical_configs()

        titles = {
            "strait_of_malacca_spill": "Strait of Malacca Major Oil Discharge & Fleet Transit",
            "coastal_patrol": "Coastal Patrol Zone with Nearshore Slick & Landmass",
        }

        for key, cfg in canonical.items():
            scenario_dir = self.sar_base_dir / key
            preview_file = scenario_dir / "preview.png"
            metadata_file = scenario_dir / "metadata.json"

            meta: Dict[str, Any] = {}
            if metadata_file.exists():
                try:
                    meta = json.loads(metadata_file.read_text(encoding="utf-8"))
                except Exception as e:
                    logger.warning("Error reading metadata for scenario %s: %s", key, e)

            # Geographic bounding box estimate from dimensions and spacing
            delta_lat = (cfg.dimensions[0] * cfg.pixel_spacing) / 111320.0
            delta_lon = (cfg.dimensions[1] * cfg.pixel_spacing) / (111320.0 * 0.9)
            bbox = {
                "min_lat": round(cfg.center_lat - delta_lat / 2.0, 4),
                "min_lon": round(cfg.center_lon - delta_lon / 2.0, 4),
                "max_lat": round(cfg.center_lat + delta_lat / 2.0, 4),
                "max_lon": round(cfg.center_lon + delta_lon / 2.0, 4),
            }

            scenes.append({
                "scenario_key": key,
                "scene_id": cfg.scene_id,
                "name": titles.get(key, key.replace("_", " ").title()),
                "center_lat": cfg.center_lat,
                "center_lon": cfg.center_lon,
                "dimensions": list(cfg.dimensions),
                "pixel_spacing_m": cfg.pixel_spacing,
                "sea_state": cfg.sea_state,
                "has_land": cfg.has_land,
                "bbox": bbox,
                "preview_available": preview_file.exists(),
                "ard_materialized": (scenario_dir / "bands.npz").exists(),
                "is_synthetic": True,
                "provenance": "SYNTHETIC_SIMULATION",
                "preview_endpoint": f"/api/v1/scenes/{key}/preview",
            })

        return scenes

    def get_scene(self, scene_identifier: str) -> Dict[str, Any]:
        """Retrieve detailed scenario metadata for a specific scene identifier.

        Args:
            scene_identifier: Scenario key or full scene ID.

        Returns:
            Scenario detail dictionary.
        """
        key = self._resolve_scenario_key(scene_identifier)
        for s in self.list_scenes():
            if s["scenario_key"] == key:
                return s
        raise ResourceNotFoundError(f"Scenario '{scene_identifier}' not found.")

    def get_scene_preview_path(self, scene_identifier: str) -> Path:
        """Return the filesystem path to the 8-bit false-color preview PNG for a scenario.

        Raises:
            ResourceNotFoundError: If the scene or preview file does not exist.
        """
        key = self._resolve_scenario_key(scene_identifier)
        preview_path = self.sar_base_dir / key / "preview.png"
        if not preview_path.exists():
            raise ResourceNotFoundError(
                f"Preview image for scenario '{key}' does not exist on disk at {preview_path}."
            )
        return preview_path

    def load_ard_scene(self, scene_identifier: str) -> AnalysisReadySARScene:
        """Load the AnalysisReadySARScene product from disk for detection processing.

        Raises:
            ResourceNotFoundError: If the scene ARD files are not found.
        """
        key = self._resolve_scenario_key(scene_identifier)
        scene_dir = self.sar_base_dir / key
        bands_file = scene_dir / "bands.npz"

        if not bands_file.exists():
            raise ResourceNotFoundError(
                f"Analysis-Ready SAR bands file not found for scenario '{key}' at {bands_file}."
            )

        try:
            return AnalysisReadySARScene.load(scene_dir)
        except Exception as e:
            logger.error("Failed to load ARD scene from %s: %s", scene_dir, e)
            raise ResourceNotFoundError(f"Failed to load Analysis-Ready SAR scene '{key}': {e}") from e
