"""Local CMEMS ocean current dataset reader and synthetic current grid generator."""

import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

import numpy as np

from core.contracts.cmems_contract import OceanCurrentGrid
from core.contracts.types import BoundingBox
from core.errors import DataIngestionError
from core.cmems.validator import CMEMSValidator


class LocalCMEMSReader:
    """Reader for Copernicus Marine (CMEMS) hydrodynamic ocean current grids."""

    def __init__(self, base_directory: Optional[Union[Path, str]] = None) -> None:
        self.base_dir = Path(base_directory) if base_directory else Path.cwd()

    def read_dataset(
        self,
        file_path: Union[Path, str],
        bbox: Optional[BoundingBox] = None,
        timestamp: Optional[datetime] = None,
    ) -> OceanCurrentGrid:
        """Read ocean current velocities from a NetCDF (.nc) or structured JSON mock file.

        Args:
            file_path: Path to dataset file.
            bbox: Optional bounding box filter to subset the spatial grid.
            timestamp: Optional valid time filter.

        Returns:
            Validated OceanCurrentGrid instance.

        Raises:
            DataIngestionError: If file not found, missing required variables, or missing reader engine.
        """
        path = Path(file_path)
        if not path.is_absolute():
            path = self.base_dir / path

        if not path.exists():
            raise DataIngestionError(f"CMEMS dataset file does not exist: {path}")

        # Check file format
        if path.suffix.lower() == ".json":
            return self._read_json_dataset(path, bbox)

        if path.suffix.lower() in (".nc", ".nc4", ".netcdf"):
            return self._read_netcdf_file(path, bbox, timestamp)

        raise DataIngestionError(
            f"Unsupported CMEMS file extension '{path.suffix}'. Expected .nc or .json"
        )

    def _read_json_dataset(
        self, file_path: Path, bbox: Optional[BoundingBox] = None
    ) -> OceanCurrentGrid:
        """Parse OceanCurrentGrid from structured JSON mock file."""
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                data = json.load(f)

            if isinstance(data.get("timestamp"), str):
                data["timestamp"] = datetime.fromisoformat(data["timestamp"])

            # Validate variables and dimensions
            CMEMSValidator.validate_variables(list(data.keys()), raise_error=False)

            # Build grid
            grid = OceanCurrentGrid(**data)
            CMEMSValidator.validate_grid(grid, raise_error=True)

            if bbox is not None:
                grid = self._subset_grid(grid, bbox)

            return grid
        except Exception as exc:
            raise DataIngestionError(f"Failed to read CMEMS JSON dataset from {file_path}: {exc}") from exc

    def _read_netcdf_file(
        self,
        file_path: Path,
        bbox: Optional[BoundingBox] = None,
        timestamp: Optional[datetime] = None,
    ) -> OceanCurrentGrid:
        """Read binary NetCDF file using xarray or netCDF4 if available."""
        # Check if xarray or netCDF4 is available
        xarray_mod = None
        netcdf4_mod = None
        try:
            import xarray as xr  # type: ignore
            xarray_mod = xr
        except ImportError:
            pass

        if xarray_mod is not None:
            return self._read_with_xarray(xarray_mod, file_path, bbox, timestamp)

        try:
            import netCDF4 as nc  # type: ignore
            netcdf4_mod = nc
        except ImportError:
            pass

        if netcdf4_mod is not None:
            return self._read_with_netcdf4(netcdf4_mod, file_path, bbox, timestamp)

        raise DataIngestionError(
            "Reading binary NetCDF (.nc) files requires 'xarray' or 'netCDF4' library. "
            "For offline testing without binary NetCDF files, use generate_synthetic_grid() or JSON mock files."
        )

    def _read_with_xarray(
        self, xr: Any, file_path: Path, bbox: Optional[BoundingBox], timestamp: Optional[datetime]
    ) -> OceanCurrentGrid:
        """Parse NetCDF dataset using xarray."""
        try:
            ds = xr.open_dataset(file_path)

            var_names = list(ds.data_vars.keys())
            CMEMSValidator.validate_variables(var_names, raise_error=True)
            CMEMSValidator.validate_dimensions(list(ds.coords.keys()), raise_error=True)

            # Identify u and v variable names
            u_name = next(n for n in var_names if n.lower() in CMEMSValidator.EASTWARD_NAMES)
            v_name = next(n for n in var_names if n.lower() in CMEMSValidator.NORTHWARD_NAMES)

            # Identify lat and lon coordinate names
            coord_names = list(ds.coords.keys())
            lat_name = next(n for n in coord_names if n.lower() in CMEMSValidator.LAT_NAMES)
            lon_name = next(n for n in coord_names if n.lower() in CMEMSValidator.LON_NAMES)

            # Apply bbox subsetting if requested
            if bbox is not None:
                ds = ds.sel(
                    {
                        lat_name: slice(bbox.min_lat, bbox.max_lat),
                        lon_name: slice(bbox.min_lon, bbox.max_lon),
                    }
                )

            lats = [float(x) for x in ds[lat_name].values]
            lons = [float(x) for x in ds[lon_name].values]

            u_arr = ds[u_name].values
            v_arr = ds[v_name].values

            # Squeeze extra dimensions (time, depth) if present
            while u_arr.ndim > 2:
                u_arr = u_arr[0]
            while v_arr.ndim > 2:
                v_arr = v_arr[0]

            ds_time = timestamp or datetime.now(timezone.utc)
            calc_bbox = BoundingBox(
                min_lat=min(lats),
                min_lon=min(lons),
                max_lat=max(lats),
                max_lon=max(lons),
            )

            grid = OceanCurrentGrid(
                dataset_id=file_path.stem,
                timestamp=ds_time,
                bbox=calc_bbox,
                depth=0.0,
                latitudes=lats,
                longitudes=lons,
                u_velocity=u_arr.tolist(),
                v_velocity=v_arr.tolist(),
            )
            return grid
        except Exception as exc:
            raise DataIngestionError(f"Failed to read NetCDF dataset with xarray: {exc}") from exc

    def _read_with_netcdf4(
        self, nc: Any, file_path: Path, bbox: Optional[BoundingBox], timestamp: Optional[datetime]
    ) -> OceanCurrentGrid:
        """Parse NetCDF dataset using netCDF4 library."""
        try:
            with nc.Dataset(file_path, "r") as ds:
                var_names = list(ds.variables.keys())
                CMEMSValidator.validate_variables(var_names, raise_error=True)

                u_name = next(n for n in var_names if n.lower() in CMEMSValidator.EASTWARD_NAMES)
                v_name = next(n for n in var_names if n.lower() in CMEMSValidator.NORTHWARD_NAMES)
                lat_name = next(n for n in var_names if n.lower() in CMEMSValidator.LAT_NAMES)
                lon_name = next(n for n in var_names if n.lower() in CMEMSValidator.LON_NAMES)

                lats = [float(x) for x in ds.variables[lat_name][:]]
                lons = [float(x) for x in ds.variables[lon_name][:]]
                u_arr = np.array(ds.variables[u_name][:])
                v_arr = np.array(ds.variables[v_name][:])

                while u_arr.ndim > 2:
                    u_arr = u_arr[0]
                while v_arr.ndim > 2:
                    v_arr = v_arr[0]

                calc_bbox = BoundingBox(
                    min_lat=min(lats),
                    min_lon=min(lons),
                    max_lat=max(lats),
                    max_lon=max(lons),
                )

                grid = OceanCurrentGrid(
                    dataset_id=file_path.stem,
                    timestamp=timestamp or datetime.now(timezone.utc),
                    bbox=calc_bbox,
                    depth=0.0,
                    latitudes=lats,
                    longitudes=lons,
                    u_velocity=u_arr.tolist(),
                    v_velocity=v_arr.tolist(),
                )
                if bbox is not None:
                    grid = self._subset_grid(grid, bbox)
                return grid
        except Exception as exc:
            raise DataIngestionError(f"Failed to read NetCDF dataset with netCDF4: {exc}") from exc

    def _subset_grid(self, grid: OceanCurrentGrid, bbox: BoundingBox) -> OceanCurrentGrid:
        """Extract spatial sub-grid matching the bounding box."""
        lat_indices = [
            i for i, lat in enumerate(grid.latitudes) if bbox.min_lat <= lat <= bbox.max_lat
        ]
        lon_indices = [
            j for j, lon in enumerate(grid.longitudes) if bbox.min_lon <= lon <= bbox.max_lon
        ]

        if not lat_indices or not lon_indices:
            raise DataIngestionError(
                f"Subsetting bounding box {bbox.to_tuple()} does not overlap with grid coordinates"
            )

        sub_lats = [grid.latitudes[i] for i in lat_indices]
        sub_lons = [grid.longitudes[j] for j in lon_indices]

        sub_u = [
            [grid.u_velocity[i][j] for j in lon_indices]
            for i in lat_indices
        ]
        sub_v = [
            [grid.v_velocity[i][j] for j in lon_indices]
            for i in lat_indices
        ]

        sub_bbox = BoundingBox(
            min_lat=min(sub_lats),
            min_lon=min(sub_lons),
            max_lat=max(sub_lats),
            max_lon=max(sub_lons),
        )

        return OceanCurrentGrid(
            dataset_id=f"{grid.dataset_id}_subset",
            timestamp=grid.timestamp,
            bbox=sub_bbox,
            depth=grid.depth,
            latitudes=sub_lats,
            longitudes=sub_lons,
            u_velocity=sub_u,
            v_velocity=sub_v,
        )

    def generate_synthetic_grid(
        self,
        bbox: BoundingBox,
        resolution_deg: float = 0.1,
        timestamp: Optional[datetime] = None,
        mean_u: float = 0.25,
        mean_v: float = -0.15,
        vorticity_scale: float = 0.20,
    ) -> OceanCurrentGrid:
        """Generate a realistic synthetic 2D surface current vector field for testing and offline drift.

        Constructs an ocean vector field combining mean advection and rotational eddy gyres.

        Args:
            bbox: Geographic bounding box of current field.
            resolution_deg: Grid spacing in decimal degrees.
            timestamp: Valid timestamp for current simulation.
            mean_u: Mean eastward translation velocity (m/s).
            mean_v: Mean northward translation velocity (m/s).
            vorticity_scale: Amplitude of rotational eddy vortices.

        Returns:
            Validated OceanCurrentGrid instance.
        """
        lats = list(np.arange(bbox.min_lat, bbox.max_lat + resolution_deg * 0.5, resolution_deg))
        longs = list(np.arange(bbox.min_lon, bbox.max_lon + resolution_deg * 0.5, resolution_deg))

        # Ensure floating precision formatting
        lats = [round(float(lat), 4) for lat in lats]
        longs = [round(float(lon), 4) for lon in longs]

        center_lat = (bbox.min_lat + bbox.max_lat) / 2.0
        center_lon = (bbox.min_lon + bbox.max_lon) / 2.0

        u_mat: List[List[float]] = []
        v_mat: List[List[float]] = []

        for lat in lats:
            u_row: List[float] = []
            v_row: List[float] = []
            y_diff = (lat - center_lat) * 111.0  # approximate km
            for lon in longs:
                x_diff = (lon - center_lon) * 111.0 * math.cos(math.radians(center_lat))

                # Streamfunction psi = vorticity_scale * sin(kx)*cos(ky) creates smooth gyres
                kx = 2.0 * math.pi / max(10.0, (bbox.max_lon - bbox.min_lon) * 111.0)
                ky = 2.0 * math.pi / max(10.0, (bbox.max_lat - bbox.min_lat) * 111.0)

                # u = -d(psi)/dy + mean_u
                # v =  d(psi)/dx + mean_v
                u_eddy = vorticity_scale * math.sin(kx * x_diff) * math.sin(ky * y_diff)
                v_eddy = vorticity_scale * math.cos(kx * x_diff) * math.cos(ky * y_diff)

                u_val = round(float(mean_u + u_eddy), 4)
                v_val = round(float(mean_v + v_eddy), 4)

                u_row.append(u_val)
                v_row.append(v_val)

            u_mat.append(u_row)
            v_mat.append(v_row)

        return OceanCurrentGrid(
            dataset_id="synthetic_cmems_global_phy_001",
            timestamp=timestamp or datetime.now(timezone.utc),
            bbox=bbox,
            depth=0.0,
            latitudes=lats,
            longitudes=longs,
            u_velocity=u_mat,
            v_velocity=v_mat,
        )
