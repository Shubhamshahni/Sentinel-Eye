"""Sentinel-1 SAR Ingestion Module (Track A Foundation).

Independent module responsible for SAR structure validation, local granule/metadata loading,
synthetic radar patch synthesis, and external Copernicus Data Space client contracts.
"""

from core.sar.ard import AnalysisReadySARScene
from core.sar.client import CopernicusDataSpaceClient
from core.sar.loader import LocalSARLoader
from core.sar.preprocessing.base import (
    PreprocessedSARResult,
    SARPreprocessorConfig,
    SARPreprocessorProtocol,
    Sentinel1SafeAdapterStub,
)
from core.sar.preprocessing.pipeline import SyntheticSARPreprocessor
from core.sar.preview import (
    SARPreviewGenerator,
    generate_rgb_array,
    save_preview_png,
)
from core.sar.synthetic.generator import SyntheticSARSceneGenerator
from core.sar.validator import SARValidator

__all__ = [
    "SARValidator",
    "LocalSARLoader",
    "CopernicusDataSpaceClient",
    "SyntheticSARSceneGenerator",
    "SyntheticSARPreprocessor",
    "SARPreprocessorConfig",
    "SARPreprocessorProtocol",
    "Sentinel1SafeAdapterStub",
    "PreprocessedSARResult",
    "AnalysisReadySARScene",
    "SARPreviewGenerator",
    "generate_rgb_array",
    "save_preview_png",
]
