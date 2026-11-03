"""Validation routines for Sentinel-1 SAR scene structures and metadata."""

import os
import re
from pathlib import Path
from typing import Any, Dict, Sequence, Union

from core.contracts.sar_contract import PolarizationEnum, SARSceneMetadata
from core.errors import ValidationError


class SARValidator:
    """Validator for Sentinel-1 SAR directory structures, polarizations, and metadata schemas."""

    # Standard Sentinel-1 naming convention regex
    # Example: S1A_IW_GRDH_1SDV_20231015T061214_20231015T061239_050772_061E2E_1234
    S1_SCENE_REGEX = re.compile(
        r"^S1[AB]_(IW|EW|SM|WV)_(GRDH|GRDM|SLC)_[0-9A-Z]{4}_[0-9]{8}T[0-9]{6}_[0-9]{8}T[0-9]{6}_[0-9]{6}_[0-9A-Fa-f]{6}_[0-9A-Za-z]{4}(\.SAFE)?$",
        re.IGNORECASE,
    )

    @classmethod
    def validate_scene_structure(
        cls, scene_path: Union[Path, str], raise_error: bool = False
    ) -> bool:
        """Verify whether scene path conforms to Sentinel-1 archive structure or metadata file.

        Args:
            scene_path: Directory or file path of SAR scene.
            raise_error: If True, raises ValidationError instead of returning False.

        Returns:
            True if path conforms to accepted SAR formats, False otherwise.
        """
        path = Path(scene_path)
        if not path.exists():
            if raise_error:
                raise ValidationError(f"SAR scene path does not exist: {path}")
            return False

        if path.is_dir():
            # Check for standard Sentinel-1 SAFE directory indicators
            has_manifest = (path / "manifest.safe").exists()
            has_measurement = (path / "measurement").is_dir()
            has_metadata_json = (path / "metadata.json").exists()
            matches_s1_name = bool(cls.S1_SCENE_REGEX.match(path.name))

            # Also check if it contains tiff/nc raster files or sub-granules
            raster_files = list(path.glob("*.tif*")) + list(path.glob("*.nc"))

            if has_manifest or has_measurement or has_metadata_json or matches_s1_name or raster_files:
                return True

            if raise_error:
                raise ValidationError(
                    f"Directory '{path.name}' lacks Sentinel-1 components (manifest.safe, measurement/, or metadata.json)"
                )
            return False

        elif path.is_file():
            # Check valid file extensions
            valid_extensions = {".safe", ".zip", ".nc", ".tiff", ".tif", ".json"}
            if path.suffix.lower() in valid_extensions:
                return True

            if raise_error:
                raise ValidationError(
                    f"File '{path.name}' has invalid extension. Expected one of: {valid_extensions}"
                )
            return False

        return False

    @classmethod
    def validate_polarizations(
        cls,
        polarizations: Sequence[Union[str, PolarizationEnum]],
        require_dual_pol: bool = False,
        raise_error: bool = False,
    ) -> bool:
        """Validate list of radar polarization channels (e.g. VV, VH).

        Args:
            polarizations: Sequence of polarization strings or enums.
            require_dual_pol: If True, enforces presence of dual-pol channels (e.g. VV and VH).
            raise_error: If True, raises ValidationError on failure.

        Returns:
            True if valid, False otherwise.
        """
        if not polarizations:
            if raise_error:
                raise ValidationError("Polarizations list cannot be empty")
            return False

        resolved: list[PolarizationEnum] = []
        for pol in polarizations:
            try:
                if isinstance(pol, PolarizationEnum):
                    resolved.append(pol)
                else:
                    resolved.append(PolarizationEnum(str(pol).upper()))
            except ValueError:
                if raise_error:
                    raise ValidationError(f"Invalid polarization '{pol}'. Must be VV, VH, HH, or HV.")
                return False

        if require_dual_pol:
            has_vv_vh = PolarizationEnum.VV in resolved and PolarizationEnum.VH in resolved
            has_hh_hv = PolarizationEnum.HH in resolved and PolarizationEnum.HV in resolved
            if not (has_vv_vh or has_hh_hv):
                if raise_error:
                    raise ValidationError(
                        f"Dual polarization requirement not met. Expected (VV, VH) or (HH, HV), got: {[p.value for p in resolved]}"
                    )
                return False

        return True

    @classmethod
    def validate_metadata(
        cls, metadata: SARSceneMetadata, raise_error: bool = False
    ) -> bool:
        """Validate integrity and geographic plausibility of SARSceneMetadata instance."""
        try:
            if not metadata.scene_id.strip():
                raise ValueError("scene_id cannot be blank")

            if metadata.pixel_spacing <= 0.0:
                raise ValueError(f"pixel_spacing must be positive, got {metadata.pixel_spacing}")

            footprint = metadata.footprint
            if not isinstance(footprint, dict) or "type" not in footprint or "coordinates" not in footprint:
                raise ValueError("footprint must be a valid GeoJSON geometry dictionary")

            cls.validate_polarizations(metadata.polarizations, raise_error=True)
            return True
        except (ValueError, ValidationError) as exc:
            if raise_error:
                raise ValidationError(f"SARSceneMetadata validation failed: {str(exc)}") from exc
            return False
