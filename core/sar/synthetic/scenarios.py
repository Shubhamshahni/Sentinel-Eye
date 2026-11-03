"""Canonical synthetic SAR surveillance scenarios for testing and evaluation."""

from core.contracts.sar_contract import (
    OilSlickFeatureConfig,
    SyntheticSceneConfig,
    VesselFeatureConfig,
)


def get_strait_of_malacca_scenario() -> SyntheticSceneConfig:
    """Canonical Scenario 1: Shipping Strait Oil Spill with Mixed Commercial Fleet.

    Simulates high-traffic maritime transit (e.g., Strait of Malacca / Singapore)
    containing:
    - 1 major crude oil discharge (damping = 11.0 dB)
    - 1 biogenic look-alike slick (damping = 4.5 dB)
    - 6 vessels of various classes (tanker, container ship, bulk carrier, small craft)
    - Moderate sea state
    """
    return SyntheticSceneConfig(
        scene_id="SYNTHETIC_S1_IW_GRDH_STRAIT_OF_MALACCA",
        dimensions=(512, 512),
        pixel_spacing=10.0,
        center_lat=1.25,
        center_lon=103.85,
        sea_state="moderate",
        vessels=[
            VesselFeatureConfig(
                row=120, col=220, length_m=280.0, beam_m=45.0, heading_deg=65.0, rcs_multiplier=35.0
            ),
            VesselFeatureConfig(
                row=280, col=150, length_m=200.0, beam_m=32.0, heading_deg=245.0, rcs_multiplier=28.0
            ),
            VesselFeatureConfig(
                row=380, col=200, length_m=150.0, beam_m=25.0, heading_deg=60.0, rcs_multiplier=22.0
            ),
            VesselFeatureConfig(
                row=420, col=340, length_m=90.0, beam_m=16.0, heading_deg=240.0, rcs_multiplier=18.0
            ),
            VesselFeatureConfig(
                row=100, col=100, length_m=35.0, beam_m=8.0, heading_deg=120.0, rcs_multiplier=12.0
            ),
            VesselFeatureConfig(
                row=220, col=310, length_m=65.0, beam_m=12.0, heading_deg=15.0, rcs_multiplier=15.0
            ),
        ],
        slicks=[
            # Major crude oil spill
            OilSlickFeatureConfig(
                row=160,
                col=200,
                major_axis_px=45,
                minor_axis_px=20,
                rotation_deg=35.0,
                damping_ratio_db=11.0,
                is_look_alike=False,
            ),
            # Biogenic low-wind look-alike
            OilSlickFeatureConfig(
                row=340,
                col=380,
                major_axis_px=22,
                minor_axis_px=14,
                rotation_deg=110.0,
                damping_ratio_db=4.5,
                is_look_alike=True,
            ),
        ],
        has_land=False,
        seed=42,
    )


def get_coastal_patrol_scenario() -> SyntheticSceneConfig:
    """Canonical Scenario 2: Coastal Patrol Zone with Land Mass & Nearshore Slick.

    Simulates a coastal surveillance zone (e.g., English Channel / Dover Strait approach)
    containing:
    - Coastal land boundary with high radar terrain backscatter
    - 1 diesel spill
    - 4 vessels (patrol vessel, fishing trawler, suspect dark craft, coastal cargo)
    - Calm sea state
    """
    return SyntheticSceneConfig(
        scene_id="SYNTHETIC_S1_IW_GRDH_COASTAL_PATROL",
        dimensions=(512, 512),
        pixel_spacing=10.0,
        center_lat=51.15,
        center_lon=1.45,
        sea_state="calm",
        vessels=[
            VesselFeatureConfig(
                row=220, col=180, length_m=85.0, beam_m=14.0, heading_deg=90.0, rcs_multiplier=20.0
            ),
            VesselFeatureConfig(
                row=320, col=350, length_m=30.0, beam_m=7.0, heading_deg=180.0, rcs_multiplier=12.0
            ),
            VesselFeatureConfig(
                row=260, col=240, length_m=20.0, beam_m=5.0, heading_deg=270.0, rcs_multiplier=10.0
            ),
            VesselFeatureConfig(
                row=410, col=140, length_m=110.0, beam_m=18.0, heading_deg=45.0, rcs_multiplier=22.0
            ),
        ],
        slicks=[
            OilSlickFeatureConfig(
                row=280,
                col=260,
                major_axis_px=25,
                minor_axis_px=10,
                rotation_deg=75.0,
                damping_ratio_db=8.5,
                is_look_alike=False,
            )
        ],
        has_land=True,
        seed=101,
    )
