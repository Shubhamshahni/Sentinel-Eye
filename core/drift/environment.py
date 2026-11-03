"""Hydrodynamic environmental field provider and multi-component surface drift calculator.

Ingests OceanCurrentGrid data and provides:
1. Bilinear spatial interpolation of eastward (u) and northward (v) water velocities.
2. Configurable wind-driven leeway drift with Coriolis deflection.
3. Wave-induced surface Stokes drift.
4. Spatial boundary validation and graceful missing-data fallbacks.
5. High-performance vectorized batch evaluation for particle ensembles.
"""

import math
from typing import Any, Dict, Optional, Tuple, Union
import numpy as np

from core.contracts.cmems_contract import OceanCurrentGrid
from core.contracts.drift_contract import StokesDriftVector, WindVector
from core.contracts.types import GeoPoint


class EnvironmentalFieldProvider:
    """Hydrodynamic velocity sampler and multi-component surface drift evaluator."""

    def __init__(
        self,
        grid: OceanCurrentGrid,
        wind: Optional[WindVector] = None,
        stokes: Optional[StokesDriftVector] = None,
        leeway_factor: float = 0.03,
        leeway_deflection_deg: float = 5.0,
        stokes_factor: float = 0.012,
    ) -> None:
        """Initialize environmental provider.

        Args:
            grid: Copernicus Marine / synthetic ocean surface velocity grid.
            wind: Optional 10-meter surface wind vector.
            stokes: Optional explicit wave-induced surface Stokes drift vector.
            leeway_factor: Leeway scaling coefficient (alpha_wind, default 0.030 = 3% of wind speed).
            leeway_deflection_deg: Leeway Coriolis deflection angle (+clockwise in NH, -counterclockwise in SH).
            stokes_factor: Empirical Stokes drift scaling coefficient relative to wind speed (default 0.012 = 1.2%).
        """
        self.grid = grid
        self.wind = wind
        self.stokes = stokes
        self.leeway_factor = float(leeway_factor)
        self.leeway_deflection_deg = float(leeway_deflection_deg)
        self.stokes_factor = float(stokes_factor)

        # Pre-convert coordinate arrays for fast search
        self._lats = np.array(grid.latitudes, dtype=np.float64)
        self._lons = np.array(grid.longitudes, dtype=np.float64)
        self._u_mat = np.array(grid.u_velocity, dtype=np.float64)
        self._v_mat = np.array(grid.v_velocity, dtype=np.float64)

        # Operational status flags
        self.wind_applied = self.wind is not None
        self.stokes_applied = self.stokes is not None or (self.wind is not None and self.stokes_factor > 0.0)
        self.is_synthetic = bool(
            getattr(grid, "is_synthetic", True)
            or (self.wind and self.wind.is_synthetic)
            or (self.stokes and self.stokes.is_synthetic)
        )
        self.data_source = grid.dataset_id

    def is_in_bounds(self, point: GeoPoint) -> bool:
        """Check whether a geographic point lies strictly within current grid bounds."""
        return (
            self.grid.bbox.min_lat <= point.lat <= self.grid.bbox.max_lat
            and self.grid.bbox.min_lon <= point.lon <= self.grid.bbox.max_lon
        )

    def is_in_bounds_batch(self, lats: np.ndarray, lons: np.ndarray) -> np.ndarray:
        """Vectorized boundary check for coordinate arrays."""
        return (
            (self.grid.bbox.min_lat <= lats)
            & (lats <= self.grid.bbox.max_lat)
            & (self.grid.bbox.min_lon <= lons)
            & (lons <= self.grid.bbox.max_lon)
        )

    def sample_current(self, point: GeoPoint) -> Tuple[float, float, bool]:
        """Sample ocean current velocity (u, v) in m/s at point via 2D bilinear interpolation.

        Args:
            point: Geographic query coordinate (lat, lon).

        Returns:
            Tuple of (u_mps, v_mps, is_valid). If point is out of bounds, returns (0.0, 0.0, False).
        """
        if not self.is_in_bounds(point):
            return (0.0, 0.0, False)

        lat = float(point.lat)
        lon = float(point.lon)

        n_lat = len(self._lats)
        n_lon = len(self._lons)

        if n_lat == 1 and n_lon == 1:
            return (float(self._u_mat[0, 0]), float(self._v_mat[0, 0]), True)

        i = int(np.searchsorted(self._lats, lat) - 1)
        i = max(0, min(i, n_lat - 2))

        j = int(np.searchsorted(self._lons, lon) - 1)
        j = max(0, min(j, n_lon - 2))

        lat0, lat1 = self._lats[i], self._lats[i + 1]
        lon0, lon1 = self._lons[j], self._lons[j + 1]

        t = (lat - lat0) / (lat1 - lat0) if lat1 != lat0 else 0.0
        s = (lon - lon0) / (lon1 - lon0) if lon1 != lon0 else 0.0

        t = max(0.0, min(1.0, t))
        s = max(0.0, min(1.0, s))

        u00 = self._u_mat[i, j]
        u10 = self._u_mat[i + 1, j]
        u01 = self._u_mat[i, j + 1]
        u11 = self._u_mat[i + 1, j + 1]

        v00 = self._v_mat[i, j]
        v10 = self._v_mat[i + 1, j]
        v01 = self._v_mat[i, j + 1]
        v11 = self._v_mat[i + 1, j + 1]

        u_interp = (1.0 - t) * (1.0 - s) * u00 + t * (1.0 - s) * u10 + (1.0 - t) * s * u01 + t * s * u11
        v_interp = (1.0 - t) * (1.0 - s) * v00 + t * (1.0 - s) * v10 + (1.0 - t) * s * v01 + t * s * v11

        return (round(float(u_interp), 4), round(float(v_interp), 4), True)

    def sample_current_batch(
        self, lats: np.ndarray, lons: np.ndarray
    ) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Vectorized 2D bilinear interpolation of ocean currents across coordinate arrays."""
        in_bounds = self.is_in_bounds_batch(lats, lons)
        n_lat = len(self._lats)
        n_lon = len(self._lons)

        if n_lat == 1 and n_lon == 1:
            u_res = np.full_like(lats, float(self._u_mat[0, 0]))
            v_res = np.full_like(lats, float(self._v_mat[0, 0]))
            return (u_res, v_res, in_bounds)

        # Clip search indices
        i = np.clip(np.searchsorted(self._lats, lats) - 1, 0, n_lat - 2)
        j = np.clip(np.searchsorted(self._lons, lons) - 1, 0, n_lon - 2)

        lat0 = self._lats[i]
        lat1 = self._lats[i + 1]
        lon0 = self._lons[j]
        lon1 = self._lons[j + 1]

        d_lat = lat1 - lat0
        d_lon = lon1 - lon0
        d_lat_safe = np.where(d_lat == 0.0, 1.0, d_lat)
        d_lon_safe = np.where(d_lon == 0.0, 1.0, d_lon)

        t = np.clip((lats - lat0) / d_lat_safe, 0.0, 1.0)
        s = np.clip((lons - lon0) / d_lon_safe, 0.0, 1.0)

        u00 = self._u_mat[i, j]
        u10 = self._u_mat[i + 1, j]
        u01 = self._u_mat[i, j + 1]
        u11 = self._u_mat[i + 1, j + 1]

        v00 = self._v_mat[i, j]
        v10 = self._v_mat[i + 1, j]
        v01 = self._v_mat[i, j + 1]
        v11 = self._v_mat[i + 1, j + 1]

        u_interp = (1.0 - t) * (1.0 - s) * u00 + t * (1.0 - s) * u10 + (1.0 - t) * s * u01 + t * s * u11
        v_interp = (1.0 - t) * (1.0 - s) * v00 + t * (1.0 - s) * v10 + (1.0 - t) * s * v01 + t * s * v11

        u_out = np.where(in_bounds, u_interp, 0.0)
        v_out = np.where(in_bounds, v_interp, 0.0)

        return (u_out, v_out, in_bounds)

    def compute_wind_drift(self, point: GeoPoint) -> Tuple[float, float]:
        """Compute wind-driven leeway surface drift velocity (u, v) in m/s with Coriolis deflection."""
        if self.wind is None or self.wind.speed_mps == 0.0:
            return (0.0, 0.0)

        deflection_deg = self.leeway_deflection_deg
        if point.lat < 0.0 and deflection_deg > 0.0:
            deflection_deg = -deflection_deg

        theta = math.radians(deflection_deg)
        cos_t = math.cos(theta)
        sin_t = math.sin(theta)

        u_rot = self.wind.u_wind * cos_t + self.wind.v_wind * sin_t
        v_rot = -self.wind.u_wind * sin_t + self.wind.v_wind * cos_t

        u_leeway = self.leeway_factor * u_rot
        v_leeway = self.leeway_factor * v_rot

        return (round(float(u_leeway), 4), round(float(v_leeway), 4))

    def compute_wind_drift_batch(self, lats: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        """Vectorized computation of wind leeway for latitude arrays."""
        if self.wind is None or self.wind.speed_mps == 0.0:
            zeros = np.zeros_like(lats)
            return (zeros, zeros)

        deflection = np.where(lats < 0.0, -abs(self.leeway_deflection_deg), abs(self.leeway_deflection_deg))
        theta = np.radians(deflection)
        cos_t = np.cos(theta)
        sin_t = np.sin(theta)

        u_rot = self.wind.u_wind * cos_t + self.wind.v_wind * sin_t
        v_rot = -self.wind.u_wind * sin_t + self.wind.v_wind * cos_t

        u_leeway = self.leeway_factor * u_rot
        v_leeway = self.leeway_factor * v_rot

        return (u_leeway, v_leeway)

    def compute_stokes_drift(self, point: GeoPoint) -> Tuple[float, float]:
        """Compute wave-induced Stokes drift surface velocity (u, v) in m/s."""
        if self.stokes is not None:
            return (round(float(self.stokes.u_stokes), 4), round(float(self.stokes.v_stokes), 4))

        if self.wind is not None and self.stokes_factor > 0.0 and self.wind.speed_mps > 0.0:
            u_stokes = self.stokes_factor * self.wind.u_wind
            v_stokes = self.stokes_factor * self.wind.v_wind
            return (round(float(u_stokes), 4), round(float(v_stokes), 4))

        return (0.0, 0.0)

    def compute_stokes_drift_batch(self, shape: Tuple[int, ...]) -> Tuple[np.ndarray, np.ndarray]:
        """Vectorized Stokes drift velocity."""
        if self.stokes is not None:
            u_s = np.full(shape, float(self.stokes.u_stokes))
            v_s = np.full(shape, float(self.stokes.v_stokes))
            return (u_s, v_s)

        if self.wind is not None and self.stokes_factor > 0.0 and self.wind.speed_mps > 0.0:
            u_s = np.full(shape, float(self.stokes_factor * self.wind.u_wind))
            v_s = np.full(shape, float(self.stokes_factor * self.wind.v_wind))
            return (u_s, v_s)

        return (np.zeros(shape), np.zeros(shape))

    def get_total_drift_velocity(self, point: GeoPoint) -> Tuple[float, float, bool]:
        """Compute vector sum of ocean current, wind leeway, and Stokes drift at given coordinate."""
        u_curr, v_curr, is_valid = self.sample_current(point)
        if not is_valid:
            return (0.0, 0.0, False)

        u_wind, v_wind = self.compute_wind_drift(point)
        u_stokes, v_stokes = self.compute_stokes_drift(point)

        total_u = round(float(u_curr + u_wind + u_stokes), 4)
        total_v = round(float(v_curr + v_wind + v_stokes), 4)

        return (total_u, total_v, True)

    def get_total_drift_velocity_batch(
        self, lats: np.ndarray, lons: np.ndarray
    ) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Vectorized calculation of total drift velocity across coordinate arrays."""
        u_curr, v_curr, in_bounds = self.sample_current_batch(lats, lons)
        u_wind, v_wind = self.compute_wind_drift_batch(lats)
        u_stokes, v_stokes = self.compute_stokes_drift_batch(lats.shape)

        u_tot = np.where(in_bounds, u_curr + u_wind + u_stokes, 0.0)
        v_tot = np.where(in_bounds, v_curr + v_wind + v_stokes, 0.0)

        return (u_tot, v_tot, in_bounds)

    def inspect_drift_components(self, point: GeoPoint) -> Dict[str, Any]:
        """Return transparent breakdown of all individual drift components for explainability."""
        u_curr, v_curr, is_valid = self.sample_current(point)
        u_wind, v_wind = self.compute_wind_drift(point)
        u_stokes, v_stokes = self.compute_stokes_drift(point)
        u_tot, v_tot, _ = self.get_total_drift_velocity(point)

        return {
            "point": {"lat": point.lat, "lon": point.lon},
            "is_in_bounds": is_valid,
            "current_velocity_mps": {"u": u_curr, "v": v_curr, "speed": round(math.hypot(u_curr, v_curr), 4)},
            "wind_leeway_mps": {"u": u_wind, "v": v_wind, "speed": round(math.hypot(u_wind, v_wind), 4)},
            "stokes_drift_mps": {"u": u_stokes, "v": v_stokes, "speed": round(math.hypot(u_stokes, v_stokes), 4)},
            "total_drift_velocity_mps": {"u": u_tot, "v": v_tot, "speed": round(math.hypot(u_tot, v_tot), 4)},
            "wind_applied": self.wind_applied,
            "stokes_applied": self.stokes_applied,
            "is_synthetic": self.is_synthetic,
            "data_source": self.data_source,
        }
