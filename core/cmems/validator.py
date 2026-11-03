"""Validation routines for Copernicus Marine (CMEMS) ocean current variables and grids."""

import re
from typing import Any, Dict, Sequence, Union

from core.contracts.cmems_contract import OceanCurrentGrid
from core.errors import ValidationError


class CMEMSValidator:
    """Validator for CMEMS NetCDF variables, dimension coordinates, units, and vector fields."""

    # Accepted CF-compliant variable names for horizontal surface current velocity
    EASTWARD_NAMES = {"uo", "u", "eastward_sea_water_velocity", "u_velocity", "ewct"}
    NORTHWARD_NAMES = {"vo", "v", "northward_sea_water_velocity", "v_velocity", "nsct"}

    # Accepted dimension names
    LAT_NAMES = {"latitude", "lat", "y", "nav_lat"}
    LON_NAMES = {"longitude", "lon", "x", "nav_lon"}

    # Accepted velocity units
    VALID_UNITS = {"m/s", "m s-1", "m.s-1", "m * s-1", "meters/second", "mps", "meter / second"}

    @classmethod
    def validate_variables(
        cls, var_names: Sequence[str], raise_error: bool = False
    ) -> bool:
        """Verify that both eastward and northward velocity variables exist in dataset.

        Args:
            var_names: Sequence of variable names present in NetCDF or data dictionary.
            raise_error: If True, raises ValidationError on missing components.

        Returns:
            True if both components are present, False otherwise.
        """
        names_lower = {str(name).lower().strip() for name in var_names}

        has_u = bool(names_lower.intersection(cls.EASTWARD_NAMES))
        has_v = bool(names_lower.intersection(cls.NORTHWARD_NAMES))

        if has_u and has_v:
            return True

        missing = []
        if not has_u:
            missing.append(f"eastward current (one of {sorted(cls.EASTWARD_NAMES)})")
        if not has_v:
            missing.append(f"northward current (one of {sorted(cls.NORTHWARD_NAMES)})")

        reason = f"CMEMS dataset is missing required velocity variables: {', '.join(missing)}"
        if raise_error:
            raise ValidationError(reason)
        return False

    @classmethod
    def validate_dimensions(
        cls, dim_names: Sequence[str], raise_error: bool = False
    ) -> bool:
        """Verify that horizontal spatial coordinate dimensions exist."""
        dims_lower = {str(d).lower().strip() for d in dim_names}

        has_lat = bool(dims_lower.intersection(cls.LAT_NAMES))
        has_lon = bool(dims_lower.intersection(cls.LON_NAMES))

        if has_lat and has_lon:
            return True

        missing = []
        if not has_lat:
            missing.append(f"latitude dimension (one of {sorted(cls.LAT_NAMES)})")
        if not has_lon:
            missing.append(f"longitude dimension (one of {sorted(cls.LON_NAMES)})")

        reason = f"CMEMS dataset is missing required coordinate dimensions: {', '.join(missing)}"
        if raise_error:
            raise ValidationError(reason)
        return False

    @classmethod
    def validate_units(
        cls, uo_unit: str, vo_unit: str, raise_error: bool = False
    ) -> bool:
        """Verify that current velocity units conform to SI meters per second (m/s)."""
        u_norm = str(uo_unit).lower().strip()
        v_norm = str(vo_unit).lower().strip()

        u_valid = u_norm in cls.VALID_UNITS
        v_valid = v_norm in cls.VALID_UNITS

        if u_valid and v_valid:
            return True

        reason = f"Invalid velocity units: u='{uo_unit}', v='{vo_unit}'. Expected standard SI format like 'm/s'."
        if raise_error:
            raise ValidationError(reason)
        return False

    @classmethod
    def validate_grid(
        cls, grid: OceanCurrentGrid, raise_error: bool = False
    ) -> bool:
        """Validate an instantiated OceanCurrentGrid for physical realism and structural consistency."""
        try:
            # Check coordinate bounds
            for lat in grid.latitudes:
                if not (-90.0 <= lat <= 90.0):
                    raise ValueError(f"Latitude coordinate {lat} out of bounds [-90, 90]")
            for lon in grid.longitudes:
                if not (-180.0 <= lon <= 180.0):
                    raise ValueError(f"Longitude coordinate {lon} out of bounds [-180, 180]")

            # Check physical realism: typical oceanic surface currents do not exceed 10 m/s (even Gulf Stream < 3 m/s)
            MAX_REALISTIC_SPEED = 10.0  # m/s
            for r_idx, row in enumerate(grid.u_velocity):
                for c_idx, u in enumerate(row):
                    if abs(u) > MAX_REALISTIC_SPEED:
                        raise ValueError(
                            f"Unphysical eastward velocity u={u} m/s at index ({r_idx}, {c_idx})"
                        )

            for r_idx, row in enumerate(grid.v_velocity):
                for c_idx, v in enumerate(row):
                    if abs(v) > MAX_REALISTIC_SPEED:
                        raise ValueError(
                            f"Unphysical northward velocity v={v} m/s at index ({r_idx}, {c_idx})"
                        )

            return True
        except (ValueError, ValidationError) as exc:
            if raise_error:
                raise ValidationError(f"OceanCurrentGrid validation failed: {exc}") from exc
            return False
