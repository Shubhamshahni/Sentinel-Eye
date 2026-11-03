"""Copernicus Marine Service (CMEMS) API client interface stub."""

import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from core.contracts.types import BoundingBox, TimestampRange
from core.errors import ClientNotConfiguredError, ClientUnimplementedError


class CopernicusMarineClient:
    """Client interface stub for Copernicus Marine Service (CMEMS) toolbox & API.

    Provides explicit method signatures for querying and downloading hydrodynamic
    ocean current forecast and reanalysis products (e.g. GLOBAL_ANALYSISFORECAST_PHY_001_024).
    """

    def __init__(
        self,
        username: Optional[str] = None,
        password: Optional[str] = None,
    ) -> None:
        self.username = username or os.getenv("COPERNICUS_MARINE_USERNAME")
        self.password = password or os.getenv("COPERNICUS_MARINE_PASSWORD")

    @property
    def is_configured(self) -> bool:
        """Return True if both Copernicus Marine username and password are provided."""
        return bool(self.username and self.password)

    def search_datasets(
        self,
        bbox: BoundingBox,
        time_range: TimestampRange,
        raise_if_unconfigured: bool = False,
    ) -> List[Dict[str, Any]]:
        """Query Copernicus Marine catalog for hydrodynamic ocean physics datasets.

        Args:
            bbox: Spatial bounding box filter.
            time_range: Temporal window filter.
            raise_if_unconfigured: If True, raises error when credentials missing.

        Returns:
            List of matching dataset metadata entries (empty in offline mode).

        Raises:
            ClientNotConfiguredError: If credentials missing and raise_if_unconfigured is True.
            ClientUnimplementedError: Stubs are not functional remote network clients.
        """
        if not self.is_configured:
            if raise_if_unconfigured:
                raise ClientNotConfiguredError(
                    "Copernicus Marine client is not configured. Set COPERNICUS_MARINE_USERNAME and COPERNICUS_MARINE_PASSWORD."
                )
            return []

        raise ClientUnimplementedError(
            "Copernicus Marine catalog search is an external API stub requiring live network connectivity. "
            "Offline local mode must use LocalCMEMSReader with synthetic grids or local NetCDF files."
        )

    def download_current_subset(
        self,
        dataset_id: str,
        bbox: BoundingBox,
        time_range: TimestampRange,
        output_dir: Union[Path, str],
    ) -> Path:
        """Download localized ocean current NetCDF file using Copernicus Marine Toolbox.

        Raises:
            ClientNotConfiguredError: If credentials missing.
            ClientUnimplementedError: Unimplemented live network download stub.
        """
        if not self.is_configured:
            raise ClientNotConfiguredError(
                "Cannot download CMEMS dataset: Copernicus Marine credentials are not configured."
            )

        raise ClientUnimplementedError(
            f"Copernicus Marine download for dataset '{dataset_id}' is an external API stub. "
            "Local offline operation uses LocalCMEMSReader."
        )
