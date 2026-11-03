"""Lagrangian numerical particle advection engine for 2D surface ocean drift.

Implements:
1. Metric velocity to geographic angular rate conversion.
2. Forward Euler and 2nd-order Runge-Kutta (RK2) numerical advection.
3. Forward-only stochastic random-walk horizontal diffusion.
4. High-performance vectorized particle ensemble tracking with uncertainty spread.
"""

from datetime import datetime, timedelta, timezone
import math
from typing import List, Optional, Tuple
import numpy as np

from core.contracts.drift_contract import (
    DriftSimulationConfig,
    DriftTrajectory,
    IntegrationMethodEnum,
    ParticleState,
    ParticleStatusEnum,
    TrajectoryStep,
)
from core.contracts.types import GeoPoint
from core.drift.environment import EnvironmentalFieldProvider
from core.utils.geo import EARTH_RADIUS_M


class LagrangianAdvectionEngine:
    """Numerical advection simulator for Lagrangian ocean surface transport."""

    def __init__(
        self,
        env: EnvironmentalFieldProvider,
        config: DriftSimulationConfig,
    ) -> None:
        """Initialize advection engine with environment and simulation configuration.

        Args:
            env: EnvironmentalFieldProvider instance providing current and wind velocities.
            config: DriftSimulationConfig detailing timesteps, integration scheme, and diffusivity.
        """
        self.env = env
        self.config = config
        self._rng = np.random.default_rng(config.random_seed)

    @staticmethod
    def velocity_to_geo_rate(point: GeoPoint, u_mps: float, v_mps: float) -> Tuple[float, float]:
        """Convert metric velocity components (m/s) to geographic angular rates (deg/s).

        Args:
            point: Geographic coordinate (lat, lon).
            u_mps: Eastward velocity in m/s.
            v_mps: Northward velocity in m/s.

        Returns:
            Tuple of (d_lon_dt, d_lat_dt) in degrees per second.
        """
        lat_rad = math.radians(point.lat)
        cos_lat = max(1e-6, math.cos(lat_rad))

        rad_to_deg = 180.0 / math.pi
        d_lat_dt = (v_mps / EARTH_RADIUS_M) * rad_to_deg
        d_lon_dt = (u_mps / (EARTH_RADIUS_M * cos_lat)) * rad_to_deg

        return (d_lon_dt, d_lat_dt)

    @staticmethod
    def velocity_to_geo_rate_batch(
        lats: np.ndarray, u_mps: np.ndarray, v_mps: np.ndarray
    ) -> Tuple[np.ndarray, np.ndarray]:
        """Vectorized conversion of metric velocity components (m/s) to geographic rates (deg/s)."""
        lat_rad = np.radians(lats)
        cos_lat = np.maximum(1e-6, np.cos(lat_rad))

        rad_to_deg = 180.0 / math.pi
        d_lat_dt = (v_mps / EARTH_RADIUS_M) * rad_to_deg
        d_lon_dt = (u_mps / (EARTH_RADIUS_M * cos_lat)) * rad_to_deg

        return (d_lon_dt, d_lat_dt)

    def integrate_step_euler(self, point: GeoPoint, dt_seconds: float) -> Tuple[GeoPoint, bool]:
        """Advance a position by dt_seconds using 1st-order Forward Euler integration."""
        u_mps, v_mps, is_valid = self.env.get_total_drift_velocity(point)
        if not is_valid:
            return (point, False)

        d_lon_dt, d_lat_dt = self.velocity_to_geo_rate(point, u_mps, v_mps)

        new_lon = point.lon + d_lon_dt * dt_seconds
        new_lat = point.lat + d_lat_dt * dt_seconds

        if new_lon > 180.0:
            new_lon -= 360.0
        elif new_lon < -180.0:
            new_lon += 360.0
        new_lat = max(-90.0, min(90.0, new_lat))

        new_point = GeoPoint(lat=round(new_lat, 6), lon=round(new_lon, 6))
        return (new_point, self.env.is_in_bounds(new_point))

    def integrate_step_rk2(self, point: GeoPoint, dt_seconds: float) -> Tuple[GeoPoint, bool]:
        """Advance a position by dt_seconds using 2nd-order Runge-Kutta (Midpoint / Heun) integration."""
        u1, v1, is_valid1 = self.env.get_total_drift_velocity(point)
        if not is_valid1:
            return (point, False)

        d_lon1, d_lat1 = self.velocity_to_geo_rate(point, u1, v1)

        mid_lon = point.lon + d_lon1 * (dt_seconds * 0.5)
        mid_lat = point.lat + d_lat1 * (dt_seconds * 0.5)
        mid_lat = max(-90.0, min(90.0, mid_lat))
        mid_point = GeoPoint(lat=round(mid_lat, 6), lon=round(mid_lon, 6))

        u2, v2, is_valid2 = self.env.get_total_drift_velocity(mid_point)
        if not is_valid2:
            u2, v2 = u1, v1

        d_lon2, d_lat2 = self.velocity_to_geo_rate(mid_point, u2, v2)

        new_lon = point.lon + d_lon2 * dt_seconds
        new_lat = point.lat + d_lat2 * dt_seconds

        if new_lon > 180.0:
            new_lon -= 360.0
        elif new_lon < -180.0:
            new_lon += 360.0
        new_lat = max(-90.0, min(90.0, new_lat))

        new_point = GeoPoint(lat=round(new_lat, 6), lon=round(new_lon, 6))
        return (new_point, self.env.is_in_bounds(new_point))

    def integrate_step(self, point: GeoPoint, dt_seconds: float) -> Tuple[GeoPoint, bool]:
        """Advance point using configured integration algorithm (EULER or RK2)."""
        if self.config.integration_method == IntegrationMethodEnum.EULER:
            return self.integrate_step_euler(point, dt_seconds)
        else:
            return self.integrate_step_rk2(point, dt_seconds)

    def apply_diffusion(self, point: GeoPoint, dt_seconds: float) -> GeoPoint:
        """Apply forward horizontal stochastic random-walk displacement.

        In 2D isotropic diffusion, dx and dy each have variance D_h * dt so total radial variance is 2 * D_h * dt.
        """
        if not self.config.enable_diffusion or self.config.horizontal_diffusivity_m2s <= 0.0:
            return point

        zeta = self._rng.normal(0.0, 1.0, size=2)
        disp_scale = math.sqrt(self.config.horizontal_diffusivity_m2s * abs(dt_seconds))

        dx_m = float(zeta[0] * disp_scale)
        dy_m = float(zeta[1] * disp_scale)

        d_lon_deg, d_lat_deg = self.velocity_to_geo_rate(point, dx_m, dy_m)

        new_lon = point.lon + d_lon_deg
        new_lat = point.lat + d_lat_deg
        new_lat = max(-90.0, min(90.0, new_lat))

        return GeoPoint(lat=round(new_lat, 6), lon=round(new_lon, 6))

    def simulate_forward(
        self,
        origin: GeoPoint,
        spill_id: str = "SPILL_001",
        trajectory_id: Optional[str] = None,
        initial_uncertainty_radius_m: float = 200.0,
    ) -> DriftTrajectory:
        """Simulate forward Lagrangian particle dispersion over the configured forecast horizon.

        Utilizes high-performance vectorized NumPy array operations across the particle ensemble.

        Args:
            origin: Initial release origin coordinate (lat, lon).
            spill_id: Identifier of the source spill.
            trajectory_id: Optional identifier for the trajectory run.
            initial_uncertainty_radius_m: Initial uncertainty radius of the slick in meters.

        Returns:
            Validated DriftTrajectory instance with time steps and ensemble uncertainty radiuses.
        """
        traj_id = trajectory_id or f"traj_fwd_{spill_id}_{int(self.config.start_time.timestamp())}"
        n_particles = self.config.particle_count
        dt = float(self.config.timestep_seconds)
        total_steps = int(round((self.config.duration_hours * 3600.0) / dt))

        if self.config.random_seed is not None:
            self._rng = np.random.default_rng(self.config.random_seed)

        # Initialize particle coordinate arrays
        lats = np.full(n_particles, float(origin.lat), dtype=np.float64)
        lons = np.full(n_particles, float(origin.lon), dtype=np.float64)
        active_mask = np.ones(n_particles, dtype=bool)

        # Perturb initial particle positions within initial_uncertainty_radius_m if multi-particle
        if n_particles > 1 and initial_uncertainty_radius_m > 0.0:
            angles = self._rng.uniform(0.0, 2.0 * math.pi, size=n_particles)
            radii = self._rng.uniform(0.0, float(initial_uncertainty_radius_m), size=n_particles)
            dx = radii * np.cos(angles)
            dy = radii * np.sin(angles)
            d_lons, d_lats = self.velocity_to_geo_rate_batch(lats, dx, dy)
            lats = np.clip(lats + d_lats, -90.0, 90.0)
            lons = lons + d_lons

        trajectory_steps: List[TrajectoryStep] = []
        current_time = self.config.start_time

        # Step 0: Initial condition
        u_curr, v_curr, _ = self.env.sample_current(origin)
        u_w, v_w = (self.env.wind.u_wind, self.env.wind.v_wind) if self.env.wind else (0.0, 0.0)

        trajectory_steps.append(
            TrajectoryStep(
                timestamp=current_time,
                elapsed_seconds=0.0,
                centroid=origin,
                uncertainty_radius_m=float(initial_uncertainty_radius_m),
                current_u_mps=u_curr,
                current_v_mps=v_curr,
                wind_u_mps=u_w,
                wind_v_mps=v_w,
                active_particle_count=n_particles,
            )
        )

        d_h = float(self.config.horizontal_diffusivity_m2s)
        disp_scale = math.sqrt(d_h * dt) if (self.config.enable_diffusion and d_h > 0.0) else 0.0
        use_rk2 = (self.config.integration_method != IntegrationMethodEnum.EULER)

        # Vectorized time-stepping loop
        for step_idx in range(1, total_steps + 1):
            current_time = current_time + timedelta(seconds=dt)
            n_active = int(np.sum(active_mask))
            if n_active == 0:
                break

            act_lats = lats[active_mask]
            act_lons = lons[active_mask]

            if use_rk2:
                # Step 1: k1
                u1, v1, in_b1 = self.env.get_total_drift_velocity_batch(act_lats, act_lons)
                d_lon1, d_lat1 = self.velocity_to_geo_rate_batch(act_lats, u1, v1)

                mid_lats = np.clip(act_lats + d_lat1 * (dt * 0.5), -90.0, 90.0)
                mid_lons = act_lons + d_lon1 * (dt * 0.5)

                # Step 2: k2
                u2, v2, in_b2 = self.env.get_total_drift_velocity_batch(mid_lats, mid_lons)
                u2 = np.where(in_b2, u2, u1)
                v2 = np.where(in_b2, v2, v1)
                d_lon2, d_lat2 = self.velocity_to_geo_rate_batch(mid_lats, u2, v2)

                new_lats = np.clip(act_lats + d_lat2 * dt, -90.0, 90.0)
                new_lons = act_lons + d_lon2 * dt
            else:
                u, v, in_b = self.env.get_total_drift_velocity_batch(act_lats, act_lons)
                d_lon, d_lat = self.velocity_to_geo_rate_batch(act_lats, u, v)

                new_lats = np.clip(act_lats + d_lat * dt, -90.0, 90.0)
                new_lons = act_lons + d_lon * dt

            # Forward stochastic random-walk diffusion
            if disp_scale > 0.0:
                zeta = self._rng.normal(0.0, 1.0, size=(n_active, 2))
                dx_m = zeta[:, 0] * disp_scale
                dy_m = zeta[:, 1] * disp_scale
                diff_lons, diff_lats = self.velocity_to_geo_rate_batch(new_lats, dx_m, dy_m)
                new_lats = np.clip(new_lats + diff_lats, -90.0, 90.0)
                new_lons = new_lons + diff_lons

            # Wrap longitude (-180, 180)
            new_lons = np.where(new_lons > 180.0, new_lons - 360.0, new_lons)
            new_lons = np.where(new_lons < -180.0, new_lons + 360.0, new_lons)

            # Check boundary validity
            valid_mask = self.env.is_in_bounds_batch(new_lats, new_lons)

            # Update master arrays
            act_indices = np.flatnonzero(active_mask)
            lats[act_indices] = new_lats
            lons[act_indices] = new_lons

            # Deactivate particles that crossed boundary
            out_indices = act_indices[~valid_mask]
            if len(out_indices) > 0:
                active_mask[out_indices] = False

            still_active_lats = lats[active_mask]
            still_active_lons = lons[active_mask]

            if len(still_active_lats) > 0:
                mean_lat = float(np.mean(still_active_lats))
                mean_lon = float(np.mean(still_active_lons))
                centroid = GeoPoint(lat=round(mean_lat, 6), lon=round(mean_lon, 6))

                if len(still_active_lats) > 1:
                    rad_lat = np.radians(still_active_lats)
                    rad_lon = np.radians(still_active_lons)
                    cos_mean_lat = math.cos(math.radians(mean_lat))

                    var_y = float(np.var(rad_lat) * (EARTH_RADIUS_M ** 2))
                    var_x = float(np.var(rad_lon) * ((EARTH_RADIUS_M * cos_mean_lat) ** 2))
                    uncertainty_m = math.sqrt(max(0.0, var_x + var_y))
                else:
                    elapsed = step_idx * dt
                    uncertainty_m = math.sqrt(
                        initial_uncertainty_radius_m ** 2 + 2.0 * d_h * elapsed
                    )

                unc_u_curr, unc_v_curr, _ = self.env.sample_current(centroid)

                trajectory_steps.append(
                    TrajectoryStep(
                        timestamp=current_time,
                        elapsed_seconds=round(step_idx * dt, 1),
                        centroid=centroid,
                        uncertainty_radius_m=round(float(uncertainty_m), 2),
                        current_u_mps=unc_u_curr,
                        current_v_mps=unc_v_curr,
                        wind_u_mps=u_w,
                        wind_v_mps=v_w,
                        active_particle_count=len(still_active_lats),
                    )
                )
            else:
                break

        return DriftTrajectory(
            trajectory_id=traj_id,
            spill_id=spill_id,
            direction="FORWARD",
            steps=trajectory_steps,
            fallback_synthetic_used=getattr(self.env.grid, "fallback_synthetic_used", False),
            data_source=self.env.data_source,
            is_synthetic=self.env.is_synthetic,
            provenance="SYNTHETIC_SIMULATION",
        )
