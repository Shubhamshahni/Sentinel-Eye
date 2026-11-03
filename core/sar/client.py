"""Copernicus Data Space Ecosystem (CDSE) client interface stub."""

import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from core.contracts.sar_contract import SARProductType
from core.contracts.types import BoundingBox, TimestampRange
from core.errors import ClientNotConfiguredError, ClientUnimplementedError


class CopernicusDataSpaceClient:
    """Client interface for ESA Copernicus Data Space Ecosystem (OData & STAC APIs).

    Provides an explicit contract for querying and downloading Sentinel-1 SAR imagery.
    Offline safe: Clearly flags unconfigured credentials or stubbed remote operations.
    """

    DEFAULT_BASE_URL = "https://catalogue.dataspace.copernicus.eu"

    def __init__(
        self,
        client_id: Optional[str] = None,
        client_secret: Optional[str] = None,
        base_url: Optional[str] = None,
    ) -> None:
        self.client_id = client_id or os.getenv("CDSE_CLIENT_ID")
        self.client_secret = client_secret or os.getenv("CDSE_CLIENT_SECRET")
        self.base_url = base_url or os.getenv("CDSE_BASE_URL", self.DEFAULT_BASE_URL)

    @property
    def is_configured(self) -> bool:
        """Return True if both client_id and client_secret credentials are provided."""
        return bool(self.client_id and self.client_secret)

    def search_scenes(
        self,
        bbox: BoundingBox,
        time_range: TimestampRange,
        product_type: SARProductType = SARProductType.GRD,
        raise_if_unconfigured: bool = False,
    ) -> List[Dict[str, Any]]:
        """Query Copernicus Data Space catalog for Sentinel-1 scenes.

        Args:
            bbox: Spatial search bounding box.
            time_range: Temporal search interval.
            product_type: Desired SAR product type (GRD or SLC).
            raise_if_unconfigured: If True, raises ClientNotConfiguredError when credentials are missing.

        Returns:
            List of scene summary records (empty in unconfigured/offline mode).

        Raises:
            ClientNotConfiguredError: If credentials missing and raise_if_unconfigured is True.
            ClientUnimplementedError: When invoked in online mode (remote integration stub).
        """
        if not self.is_configured:
            if raise_if_unconfigured:
                raise ClientNotConfiguredError(
                    "Copernicus Data Space Ecosystem client is not configured. Set CDSE_CLIENT_ID and CDSE_CLIENT_SECRET."
                )
            # Return empty list in local/offline environment
            return []

        # Explicitly inform developer/operator that remote network fetch is an API stub
        raise ClientUnimplementedError(
            "Copernicus Data Space Ecosystem search is an external API stub requiring live internet connectivity. "
            f"Target: {self.base_url}/odata/v1/Products"
        )

    def download_scene(self, scene_id: str, output_dir: Union[Path, str]) -> Path:
        """Download Sentinel-1 SAFE archive or GeoTIFF from Copernicus Data Space.

        Raises:
            ClientNotConfiguredError: If credentials are not configured.
            ClientUnimplementedError: Stubs are not functional remote network clients.
        """
        if not self.is_configured:
            raise ClientNotConfiguredError(
                "Cannot download SAR scene: CDSE credentials are not configured."
            )

        raise ClientUnimplementedError(
            f"Copernicus Data Space download for scene '{scene_id}' is an external API stub. "
            "Offline local mode must use synthetic patches or pre-downloaded local granules."
        )
