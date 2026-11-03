"""Synthetic SAR Scene & Feature Generation System (Sentinel Eye Phase 2)."""

from core.sar.synthetic.clutter import generate_sea_clutter, get_sea_state_means
from core.sar.synthetic.features import (
    create_slick_mask,
    inject_coastal_land,
    inject_oil_slicks,
    inject_vessel_targets,
)
from core.sar.synthetic.generator import SyntheticSARSceneGenerator
from core.sar.synthetic.scenarios import (
    get_coastal_patrol_scenario,
    get_strait_of_malacca_scenario,
    materialize_canonical_scenarios,
)

__all__ = [
    "generate_sea_clutter",
    "get_sea_state_means",
    "create_slick_mask",
    "inject_oil_slicks",
    "inject_vessel_targets",
    "inject_coastal_land",
    "SyntheticSARSceneGenerator",
    "get_strait_of_malacca_scenario",
    "get_coastal_patrol_scenario",
    "materialize_canonical_scenarios",
]
