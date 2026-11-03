"""Ocean drift trajectory simulation module.

Provides hydrodynamic velocity interpolation, wind-leeway and Stokes drift modeling,
Lagrangian particle tracking, and numerical advection algorithms.
"""

from core.drift.environment import EnvironmentalFieldProvider
from core.drift.advection import LagrangianAdvectionEngine
from core.drift.backward import BackwardTrajectorySimulator

__all__ = [
    "EnvironmentalFieldProvider",
    "LagrangianAdvectionEngine",
    "BackwardTrajectorySimulator",
]
