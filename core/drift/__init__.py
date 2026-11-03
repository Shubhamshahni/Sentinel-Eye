"""Ocean drift trajectory simulation module.

Provides hydrodynamic velocity interpolation, wind-leeway and Stokes drift modeling,
Lagrangian particle tracking, and numerical advection algorithms.
"""

from core.drift.environment import EnvironmentalFieldProvider
from core.drift.advection import LagrangianAdvectionEngine

__all__ = [
    "EnvironmentalFieldProvider",
    "LagrangianAdvectionEngine",
]
