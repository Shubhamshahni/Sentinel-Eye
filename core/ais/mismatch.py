"""Temporal mismatch gate and dataset integrity defense for AIS-SAR correlation."""

from datetime import datetime, timedelta, timezone
import logging
from typing import Optional, Sequence, Union

from core.contracts.ais_contract import (
    AISRecord,
    AISTrack,
    TemporalMismatchReport,
    TemporalMismatchStatusEnum,
)
from core.errors import TemporalMismatchError

logger = logging.getLogger("p_senti.core.ais.mismatch")


class TemporalMismatchDetector:
    """Evaluates temporal alignment between an AIS dataset and a target SAR acquisition window.

    Guarantees scientific integrity by detecting disjoint time horizons (such as historical
    AIS from January 2025 vs. satellite SAR scenes from September 2026) and strictly blocking
    spurious vessel attribution.
    """

    @classmethod
    def check_temporal_overlap(
        cls,
        ais_data: Union[Sequence[AISRecord], Sequence[AISTrack]],
        sar_time: datetime,
        tolerance_minutes: float = 60.0,
        sar_scene_id: str = "UNKNOWN",
    ) -> TemporalMismatchReport:
        """Evaluate temporal coverage of AIS records against the target SAR scene acquisition.

        Args:
            ais_data: Sequence of AISRecord or AISTrack instances.
            sar_time: Target SAR scene acquisition timestamp.
            tolerance_minutes: Maximum temporal expansion envelope around sar_time in minutes (default 60m).
            sar_scene_id: Descriptive SAR scene identifier for logging and reporting.

        Returns:
            TemporalMismatchReport with attribution_permitted=True only if temporal overlap is verified.
        """
        # Ensure target SAR time is timezone-aware UTC
        if sar_time.tzinfo is None:
            sar_time = sar_time.replace(tzinfo=timezone.utc)
        else:
            sar_time = sar_time.astimezone(timezone.utc)

        # Flatten records if tracks were provided
        records: list[AISRecord] = []
        is_synthetic = False
        for item in ais_data:
            if isinstance(item, AISTrack):
                records.extend(item.records)
                if any(r.is_synthetic for r in item.records):
                    is_synthetic = True
            elif isinstance(item, AISRecord):
                records.append(item)
                if item.is_synthetic:
                    is_synthetic = True

        if not records:
            return TemporalMismatchReport(
                status=TemporalMismatchStatusEnum.DISJOINT_TEMPORAL_WINDOW,
                sar_scene_id=sar_scene_id,
                sar_acquisition_time=sar_time,
                ais_time_range=None,
                ais_record_count=0,
                temporal_gap_days=None,
                attribution_permitted=False,
                message=f"No AIS telemetry records available for scene '{sar_scene_id}'. Attribution blocked.",
                is_synthetic=is_synthetic,
            )

        # Standardize record timestamps to UTC
        standardized_timestamps: list[datetime] = []
        for r in records:
            ts = r.timestamp
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
            else:
                ts = ts.astimezone(timezone.utc)
            standardized_timestamps.append(ts)

        ais_min_time = min(standardized_timestamps)
        ais_max_time = max(standardized_timestamps)
        tolerance = timedelta(minutes=abs(tolerance_minutes))
        window_start = sar_time - tolerance
        window_end = sar_time + tolerance

        # Check for disjoint temporal window
        if ais_max_time < window_start:
            # AIS dataset is entirely in the past relative to SAR scene
            gap_seconds = (window_start - ais_max_time).total_seconds()
            gap_days = round(gap_seconds / 86400.0, 2)
            msg = (
                f"TEMPORAL MISMATCH DETECTED: AIS telemetry window [{ais_min_time.isoformat()} to "
                f"{ais_max_time.isoformat()}] is disjoint from SAR scene '{sar_scene_id}' "
                f"acquisition [{sar_time.isoformat()}] by {gap_days} days. "
                f"Attribution strictly blocked to prevent manufactured false correlations."
            )
            logger.warning(msg)
            return TemporalMismatchReport(
                status=TemporalMismatchStatusEnum.DISJOINT_TEMPORAL_WINDOW,
                sar_scene_id=sar_scene_id,
                sar_acquisition_time=sar_time,
                ais_time_range=(ais_min_time, ais_max_time),
                ais_record_count=len(records),
                temporal_gap_days=gap_days,
                attribution_permitted=False,
                message=msg,
                is_synthetic=is_synthetic,
            )

        if ais_min_time > window_end:
            # AIS dataset is entirely in the future relative to SAR scene
            gap_seconds = (ais_min_time - window_end).total_seconds()
            gap_days = round(gap_seconds / 86400.0, 2)
            msg = (
                f"TEMPORAL MISMATCH DETECTED: AIS telemetry begins at {ais_min_time.isoformat()}, "
                f"which is {gap_days} days after SAR scene '{sar_scene_id}' acquisition [{sar_time.isoformat()}]. "
                f"Attribution strictly blocked."
            )
            logger.warning(msg)
            return TemporalMismatchReport(
                status=TemporalMismatchStatusEnum.DISJOINT_TEMPORAL_WINDOW,
                sar_scene_id=sar_scene_id,
                sar_acquisition_time=sar_time,
                ais_time_range=(ais_min_time, ais_max_time),
                ais_record_count=len(records),
                temporal_gap_days=gap_days,
                attribution_permitted=False,
                message=msg,
                is_synthetic=is_synthetic,
            )

        # Overlapping temporal coverage confirmed
        half_tol = timedelta(minutes=abs(tolerance_minutes) / 2.0)
        if ais_min_time <= (sar_time - half_tol) and ais_max_time >= (sar_time + half_tol):
            status = TemporalMismatchStatusEnum.SYNCHRONIZED
            summary = "Telemetry fully brackets the SAR observation timestamp with high density."
        elif ais_min_time <= sar_time <= ais_max_time:
            status = TemporalMismatchStatusEnum.OVERLAPPING
            summary = "Telemetry overlaps the SAR observation timestamp."
        else:
            status = TemporalMismatchStatusEnum.PARTIAL_OVERLAP
            summary = "Telemetry partially overlaps the outer correlation tolerance envelope."

        msg = (
            f"TEMPORAL OVERLAP VERIFIED: [{status.value}] AIS telemetry covers target acquisition "
            f"for scene '{sar_scene_id}' ({sar_time.isoformat()}). {summary}"
        )
        logger.info(msg)

        return TemporalMismatchReport(
            status=status,
            sar_scene_id=sar_scene_id,
            sar_acquisition_time=sar_time,
            ais_time_range=(ais_min_time, ais_max_time),
            ais_record_count=len(records),
            temporal_gap_days=0.0,
            attribution_permitted=True,
            message=msg,
            is_synthetic=is_synthetic,
        )

    @classmethod
    def assert_attribution_allowed(cls, report: TemporalMismatchReport) -> None:
        """Enforce guardrail: raises TemporalMismatchError if report does not permit attribution.

        Args:
            report: The TemporalMismatchReport produced by check_temporal_overlap.

        Raises:
            TemporalMismatchError: When attribution_permitted is False.
        """
        if not report.attribution_permitted:
            raise TemporalMismatchError(
                f"Correlation aborted: {report.message}",
                details={
                    "status": report.status.value,
                    "gap_days": report.temporal_gap_days,
                    "sar_scene_id": report.sar_scene_id,
                    "sar_time": report.sar_acquisition_time.isoformat(),
                    "ais_range": (
                        [t.isoformat() for t in report.ais_time_range]
                        if report.ais_time_range
                        else None
                    ),
                },
            )
