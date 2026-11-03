"""Copernicus Marine (CMEMS) Ocean Current Ingestion Module (Track C Foundation).

Independent module responsible for ocean current NetCDF variable and unit validation,
spatial grid reading, synthetic 2D surface current vector field generation, and Copernicus Marine
API client interfaces.
"""

from core.cmems.client import CopernicusMarineClient
from core.cmems.reader import LocalCMEMSReader
from core.cmems.validator import CMEMSValidator

__all__ = [
    "CMEMSValidator",
    "LocalCMEMSReader",
    "CopernicusMarineClient",
]
