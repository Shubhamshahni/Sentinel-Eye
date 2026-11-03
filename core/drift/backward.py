"""Deterministic reverse-time Lagrangian ocean drift advection and source origin reconstruction.

Implements:
1. Deterministic reverse-time particle advection using negative time stepping (-dt).
2. Stochastic diffusion strictly disabled during reverse integration.
3. Separately calculated expanding origin uncertainty cone (sigma_origin(t) = sqrt(sigma_0^2 + 2 * D_eff * t)).
4. Origin snapshots at discrete lookback intervals labeled as POSSIBLE_SOURCE_ORIGIN_REGION.
5. Ingestion of Phase 3 OilSpillPolygon and SARSceneDetections.
6. Automatic fallback to synthetic current grids for missing or disjoint environmental observations.
"""

from datetime import datetime, timedelta, timezone
import math
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union
import numpy as np

from core.cmems.reader import LocalCMEMSReader
from core.contracts.detection_contract import OilSpillPolygon, SARSceneDetections
from core.contracts.drift_contract import (
    BackwardSimulationResult,
    DriftSimulationConfig,
    DriftTrajectory,
    IntegrationMethodEnum,
    OriginZoneSlice,
    TrajectoryStep,
)
from core.contracts.types import BoundingBox, GeoPoint
from core.drift.advection import LagrangianAdvectionEngine
from core.drift.environment import EnvironmentalFieldProvider
from core.utils.geo import EARTH_RADIUS_M


class BackwardTrajectorySimulator:
    """Simulator for reconstructing probable oil spill source-origin corridors backward in time."""

    DEFAULT_LOOKBACK_HOURS = [1.0, 2.0, 4.0, 6.0, 12.0, 24.0]

    def __init__(
        self,
        env: EnvironmentalFieldProvider,
        config: Optional[DriftSimulationConfig] = None,
        reader: Optional[LocalCMEMSReader] = None,
    ) -> None:
        """Initialize backward trajectory simulator.

        Args:
            env: EnvironmentalFieldProvider supplying hydrodynamic current and wind fields.
            config: Optional simulation configuration (forces enable_diffusion=False for deterministic path).
            reader: Optional LocalCMEMSReader for offline synthetic current generation fallbacks.
        """
        self.env = env
        self.reader = reader or LocalCMEMSReader()

        # Enforce deterministic reverse advection: stochastic diffusion is strictly disabled
        if config is not None:
            self.config = config.model_copy(update={"enable_diffusion": False})
        else:
            self.config = DriftSimulationConfig(
                start_time=datetime.now(timezone.utc),
                duration_hours=24.0,
                timestep_seconds=600,
                integration_method=IntegrationMethodEnum.RK2,
                enable_diffusion=False,
            )

        self._advection_engine = LagrangianAdvectionEngine(env=self.env, config=self.config)

    @staticmethod
    def create_origin_boundary_polygon(
        center: GeoPoint, radius_m: float, num_points: int = 24
    ) -> List[List[float]]:
        """Generate a closed geodesic circular polygon ring [lon, lat] enclosing uncertainty radius in meters.

        Args:
            center: Reconstructed origin centroid.
            radius_m: Origin uncertainty radius in meters.
            num_points: Number of perimeter vertices.

        Returns:
            GeoJSON polygon coordinate ring [[lon, lat], ...].
        """
        coords: List[List[float]] = []
        lat_c = float(center.lat)
        lon_c = float(center.lon)

        cos_lat = max(1e-6, math.cos(math.radians(lat_c)))
        rad_to_deg = 180.0 / math.pi

        for idx in range(num_points):
            angle = (2.0 * math.pi * idx) / num_points
            dx = radius_m * math.cos(angle)
            dy = radius_m * math.sin(angle)

            d_lat = (dy / EARTH_RADIUS_M) * rad_to_deg
            d_lon = (dx / (EARTH_RADIUS_M * cos_lat)) * rad_to_deg

            p_lat = max(-90.0, min(90.0, lat_c + d_lat))
            p_lon = lon_c + d_lon
            if p_lon > 180.0:
                p_lon -= 360.0
            elif p_lon < -180.0:
                p_lon += 360.0

            coords.append([round(float(p_lon), 6), round(float(p_lat), 6)])

        # Close ring
        if coords:
            coords.append(coords[0])

        return coords

    def simulate_backward(
        self,
        spill: Union[OilSpillPolygon, GeoPoint, Dict[str, Any]],
        detection_time: Optional[datetime] = None,
        lookback_hours: float = 24.0,
        initial_radius_m: Optional[float] = None,
        lookback_snapshots: Optional[Sequence[float]] = None,
        particle_count: Optional[int] = None,
    ) -> BackwardSimulationResult:
        """Execute deterministic reverse-time particle advection from detected spill location.

        Reconstructs the possible source-origin trajectory and expanding uncertainty corridor.

        Args:
            spill: Source spill (OilSpillPolygon, GeoPoint, or dict).
            detection_time: Time of radar observation T_sar (defaults to now/config.start_time).
            lookback_hours: Total backward forecast duration in hours.
            initial_radius_m: Initial slick equivalent radius in meters (derived from area if omitted).
            lookback_snapshots: Discrete hours at which origin snapshots are generated.
            particle_count: Number of deterministic particles seeded across initial footprint.

        Returns:
            BackwardSimulationResult with backward trajectory and origin zone slices.
        """
        # 1. Parse spill inputs and determine initial footprint
        spill_id, centroid, sigma_0 = self._parse_spill_input(spill, initial_radius_m)

        # 2. Determine detection time T_sar
        if detection_time is not None:
            t_sar = detection_time
        elif isinstance(spill, OilSpillPolygon):
            t_sar = spill.detection_time
        elif isinstance(spill, dict) and "detection_time" in spill:
            dt_val = spill["detection_time"]
            t_sar = dt_val if isinstance(dt_val, datetime) else datetime.fromisoformat(str(dt_val))
        else:
            t_sar = self.config.start_time

        if t_sar.tzinfo is None:
            t_sar = t_sar.replace(tzinfo=timezone.utc)
        else:
            t_sar = t_sar.astimezone(timezone.utc)

        # 3. Handle missing or spatially disjoint CMEMS data with explicitly labeled fallback
        active_env, fallback_used = self._ensure_environmental_coverage(centroid, t_sar)
        active_engine = (
            self._advection_engine
            if not fallback_used
            else LagrangianAdvectionEngine(env=active_env, config=self.config)
        )

        # 4. Multi-particle seeding across initial slick footprint (Objective 4)
        n_particles = particle_count or self.config.particle_count
        dt = float(self.config.timestep_seconds)
        total_steps = int(round((lookback_hours * 3600.0) / dt))

        rng = np.random.default_rng(self.config.random_seed or 42)
        lats = np.full(n_particles, float(centroid.lat), dtype=np.float64)
        lons = np.full(n_particles, float(centroid.lon), dtype=np.float64)
        active_mask = np.ones(n_particles, dtype=bool)

        # Disperse particles deterministically across initial slick area sigma_0
        # Particle 0 is pinned as the exact unperturbed centroid
        if n_particles > 1 and sigma_0 > 0.0:
            angles = rng.uniform(0.0, 2.0 * math.pi, size=n_particles - 1)
            radii = rng.uniform(0.0, float(sigma_0), size=n_particles - 1)
            dx = radii * np.cos(angles)
            dy = radii * np.sin(angles)
            d_lons, d_lats = LagrangianAdvectionEngine.velocity_to_geo_rate_batch(lats[1:], dx, dy)
            lats[1:] = np.clip(lats[1:] + d_lats, -90.0, 90.0)
            lons[1:] = lons[1:] + d_lons

        trajectory_steps: List[TrajectoryStep] = []
        current_time = t_sar

        # Step 0: Observation condition at T_sar (elapsed = 0)
        u_curr, v_curr, _ = active_env.sample_current(centroid)
        u_w, v_w = (active_env.wind.u_wind, active_env.wind.v_wind) if active_env.wind else (0.0, 0.0)

        trajectory_steps.append(
            TrajectoryStep(
                timestamp=current_time,
                elapsed_seconds=0.0,
                centroid=centroid,
                uncertainty_radius_m=round(float(sigma_0), 2),
                current_u_mps=u_curr,
                current_v_mps=v_curr,
                wind_u_mps=u_w,
                wind_v_mps=v_w,
                active_particle_count=n_particles,
            )
        )

        d_eff = float(self.config.horizontal_diffusivity_m2s)
        use_rk2 = (self.config.integration_method != IntegrationMethodEnum.EULER)

        # 5. Deterministic Reverse-Time Advection Loop (-dt)
        # Stochastic diffusion is STRICTLY DISABLED in reverse time
        for step_idx in range(1, total_steps + 1):
            elapsed_s = step_idx * dt
            current_time = t_sar - timedelta(seconds=elapsed_s)

            n_active = int(np.sum(active_mask))
            if n_active == 0:
                break

            act_lats = lats[active_mask]
            act_lons = lons[active_mask]

            # Invert time step: dt_rev = -dt
            neg_dt = -dt

            if use_rk2:
                # Step 1: k1
                u1, v1, in_b1 = active_env.get_total_drift_velocity_batch(act_lats, act_lons)
                d_lon1, d_lat1 = LagrangianAdvectionEngine.velocity_to_geo_rate_batch(act_lats, u1, v1)

                mid_lats = np.clip(act_lats + d_lat1 * (neg_dt * 0.5), -90.0, 90.0)
                mid_lons = act_lons + d_lon1 * (neg_dt * 0.5)

                # Step 2: k2
                u2, v2, in_b2 = active_env.get_total_drift_velocity_batch(mid_lats, mid_lons)
                u2 = np.where(in_b2, u2, u1)
                v2 = np.where(in_b2, v2, v1)
                d_lon2, d_lat2 = LagrangianAdvectionEngine.velocity_to_geo_rate_batch(mid_lats, u2, v2)

                new_lats = np.clip(act_lats + d_lat2 * neg_dt, -90.0, 90.0)
                new_lons = act_lons + d_lon2 * neg_dt
            else:
                u, v, in_b = active_env.get_total_drift_velocity_batch(act_lats, act_lons)
                d_lon, d_lat = LagrangianAdvectionEngine.velocity_to_geo_rate_batch(act_lats, u, v)

                new_lats = np.clip(act_lats + d_lat * neg_dt, -90.0, 90.0)
                new_lons = act_lons + d_lon * neg_dt

            # Wrap longitude (-180, 180)
            new_lons = np.where(new_lons > 180.0, new_lons - 360.0, new_lons)
            new_lons = np.where(new_lons < -180.0, new_lons + 360.0, new_lons)

            # Check domain boundaries
            valid_mask = active_env.is_in_bounds_batch(new_lats, new_lons)

            act_indices = np.flatnonzero(active_mask)
            lats[act_indices] = new_lats
            lons[act_indices] = new_lons

            out_indices = act_indices[~valid_mask]
            if len(out_indices) > 0:
                active_mask[out_indices] = False

            still_active_lats = lats[active_mask]
            still_active_lons = lons[active_mask]

            if len(still_active_lats) > 0:
                mean_lat = float(np.mean(still_active_lats))
                mean_lon = float(np.mean(still_active_lons))
                if active_mask[0]:
                    step_centroid = GeoPoint(lat=round(float(lats[0]), 6), lon=round(float(lons[0]), 6))
                else:
                    step_centroid = GeoPoint(lat=round(mean_lat, 6), lon=round(mean_lon, 6))

                # Approved formulation: sigma_origin(t) = sqrt(sigma_0^2 + 2 * D_eff * t_elapsed)
                sigma_origin = math.sqrt(sigma_0 ** 2 + 2.0 * d_eff * elapsed_s)

                if len(still_active_lats) > 1:
                    rad_lat = np.radians(still_active_lats)
                    rad_lon = np.radians(still_active_lons)
                    cos_mean_lat = math.cos(math.radians(mean_lat))

                    var_y = float(np.var(rad_lat) * (EARTH_RADIUS_M ** 2))
                    var_x = float(np.var(rad_lon) * ((EARTH_RADIUS_M * cos_mean_lat) ** 2))
                    sigma_spread = math.sqrt(max(0.0, var_x + var_y))
                    uncertainty_m = max(sigma_origin, sigma_spread)
                else:
                    uncertainty_m = sigma_origin

                unc_u, unc_v, _ = active_env.sample_current(step_centroid)

                trajectory_steps.append(
                    TrajectoryStep(
                        timestamp=current_time,
                        elapsed_seconds=round(elapsed_s, 1),
                        centroid=step_centroid,
                        uncertainty_radius_m=round(float(uncertainty_m), 2),
                        current_u_mps=unc_u,
                        current_v_mps=unc_v,
                        wind_u_mps=u_w,
                        wind_v_mps=v_w,
                        active_particle_count=len(still_active_lats),
                    )
                )
            else:
                break

        # 6. Generate origin snapshots at configured lookback intervals
        snapshot_hours = lookback_snapshots or [
            h for h in self.DEFAULT_LOOKBACK_HOURS if h <= lookback_hours
        ]
        origin_zones = self._generate_origin_snapshots(trajectory_steps, snapshot_hours, t_sar)

        # 7. Assemble DriftTrajectory
        traj_id = f"traj_bwd_{spill_id}_{int(t_sar.timestamp())}"
        data_source = "SYNTHETIC_OFFLINE_FALLBACK" if fallback_used else active_env.data_source

        drift_traj = DriftTrajectory(
            trajectory_id=traj_id,
            spill_id=spill_id,
            direction="BACKWARD",
            steps=trajectory_steps,
            fallback_synthetic_used=fallback_used,
            data_source=data_source,
            is_synthetic=True,
            provenance="SYNTHETIC_SIMULATION",
            disclaimer=(
                "SCIENTIFIC NOTICE: Reconstructed positions represent mathematically projected possible source-origin regions "
                "based on deterministic numerical advection. They do not constitute verified historical locations or evidence "
                "of deliberate discharge. Time-reversal of chaotic hydrodynamic fields cannot recover unobserved sub-grid turbulence."
            ),
        )

        return BackwardSimulationResult(
            spill_id=spill_id,
            detection_time=t_sar,
            lookback_hours=lookback_hours,
            trajectory=drift_traj,
            origin_zones=origin_zones,
            initial_slick_radius_m=round(float(sigma_0), 2),
            effective_diffusivity_m2s=d_eff,
            fallback_synthetic_used=fallback_used,
            data_source=data_source,
            is_synthetic=True,
            provenance="SYNTHETIC_SIMULATION",
        )

    def _parse_spill_input(
        self,
        spill: Union[OilSpillPolygon, GeoPoint, Dict[str, Any]],
        initial_radius_m: Optional[float],
    ) -> Tuple[str, GeoPoint, float]:
        """Extract spill identifier, origin centroid, and equivalent radius."""
        if isinstance(spill, OilSpillPolygon):
            spill_id = spill.spill_id
            centroid = spill.centroid_geo
            area_m2 = spill.area_sq_km * 1e6
            geom_radius = (
                float(spill.major_axis_m)
                if spill.major_axis_m and spill.major_axis_m > 0.0
                else math.sqrt(area_m2 / math.pi)
            )
            sigma_0 = (
                initial_radius_m
                if initial_radius_m is not None
                else max(200.0, min(5000.0, geom_radius))
            )
        elif isinstance(spill, GeoPoint):
            spill_id = "SPILL_001"
            centroid = spill
            sigma_0 = initial_radius_m or 500.0
        elif isinstance(spill, dict):
            spill_id = spill.get("spill_id", "SPILL_001")
            lat = spill.get("lat") or spill.get("latitude")
            lon = spill.get("lon") or spill.get("longitude")
            centroid = GeoPoint(lat=float(lat), lon=float(lon))
            sigma_0 = initial_radius_m or float(spill.get("initial_radius_m", 500.0))
        else:
            raise ValueError(f"Unsupported spill input type: {type(spill)}")

        return (spill_id, centroid, float(sigma_0))

    def _ensure_environmental_coverage(
        self, centroid: GeoPoint, timestamp: datetime
    ) -> Tuple[EnvironmentalFieldProvider, bool]:
        """Verify whether current environmental grid covers the centroid; generate synthetic fallback if disjoint."""
        if self.env.is_in_bounds(centroid):
            return (self.env, False)

        # Disjoint or out of bounds -> generate synthetic grid around centroid
        span_deg = 1.0
        fallback_bbox = BoundingBox(
            min_lat=round(centroid.lat - span_deg, 4),
            min_lon=round(centroid.lon - span_deg, 4),
            max_lat=round(centroid.lat + span_deg, 4),
            max_lon=round(centroid.lon + span_deg, 4),
        )

        fallback_grid = self.reader.generate_synthetic_grid(
            bbox=fallback_bbox,
            resolution_deg=0.1,
            timestamp=timestamp,
            mean_u=0.20,
            mean_v=-0.10,
        )

        fallback_env = EnvironmentalFieldProvider(
            grid=fallback_grid,
            wind=self.env.wind,
            stokes=self.env.stokes,
            leeway_factor=self.env.leeway_factor,
            leeway_deflection_deg=self.env.leeway_deflection_deg,
            stokes_factor=self.env.stokes_factor,
        )

        return (fallback_env, True)

    def _generate_origin_snapshots(
        self,
        steps: List[TrajectoryStep],
        snapshot_hours: Sequence[float],
        t_sar: datetime,
    ) -> List[OriginZoneSlice]:
        """Extract origin zone slices at requested lookback duration intervals."""
        if not steps:
            return []

        slices: List[OriginZoneSlice] = []

        for h in snapshot_hours:
            target_elapsed_s = h * 3600.0
            # Find step with elapsed_seconds closest to target
            closest_step = min(steps, key=lambda s: abs(s.elapsed_seconds - target_elapsed_s))
            actual_lookback = round(closest_step.elapsed_seconds / 3600.0, 2)

            poly_coords = self.create_origin_boundary_polygon(
                center=closest_step.centroid,
                radius_m=closest_step.uncertainty_radius_m,
                num_points=24,
            )

            slices.append(
                OriginZoneSlice(
                    lookback_hours=actual_lookback,
                    timestamp=closest_step.timestamp,
                    centroid=closest_step.centroid,
                    uncertainty_radius_m=closest_step.uncertainty_radius_m,
                    boundary_polygon_coords=poly_coords,
                    label="POSSIBLE_SOURCE_ORIGIN_REGION",
                )
            )

        return slices
