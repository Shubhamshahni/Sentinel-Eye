"""Validation routines for AIS vessel telemetry records."""

from typing import Any, Dict, Optional, Tuple, Union

from core.errors import ValidationError


class AISValidator:
    """Validator for AIS telemetry records, coordinate limits, and marine speed/heading constraints."""

    # AIS standard unavailable values
    LAT_UNAVAILABLE = 91.0
    LON_UNAVAILABLE = 181.0
    SOG_UNAVAILABLE = 102.3
    COG_UNAVAILABLE = 360.0
    HEADING_UNAVAILABLE = 511.0

    @classmethod
    def validate_mmsi(cls, mmsi: Union[int, str], raise_error: bool = False) -> bool:
        """Validate that MMSI is a valid 9-digit integer.

        Args:
            mmsi: MMSI identifier as integer or string.
            raise_error: If True, raises ValidationError on invalid MMSI.

        Returns:
            True if valid, False otherwise.
        """
        try:
            val = int(mmsi)
            if 100000000 <= val <= 999999999:
                return True
            reason = f"MMSI must be a 9-digit integer between 100000000 and 999999999, got {val}"
        except (ValueError, TypeError):
            reason = f"MMSI '{mmsi}' is not a valid integer"

        if raise_error:
            raise ValidationError(reason)
        return False

    @classmethod
    def validate_coordinates(
        cls, lat: float, lon: float, raise_error: bool = False
    ) -> bool:
        """Validate geographic latitude and longitude bounds, rejecting unavailable markers.

        Args:
            lat: WGS-84 latitude in decimal degrees.
            lon: WGS-84 longitude in decimal degrees.
            raise_error: If True, raises ValidationError.

        Returns:
            True if valid, False otherwise.
        """
        try:
            lat_f = float(lat)
            lon_f = float(lon)

            # Check AIS unavailable indicators
            if abs(lat_f - cls.LAT_UNAVAILABLE) < 1e-4 or abs(lon_f - cls.LON_UNAVAILABLE) < 1e-4:
                reason = "Coordinates indicate AIS unavailable state (lat=91.0 or lon=181.0)"
            elif not (-90.0 <= lat_f <= 90.0):
                reason = f"Latitude {lat_f} is outside [-90, 90]"
            elif not (-180.0 <= lon_f <= 180.0):
                reason = f"Longitude {lon_f} is outside [-180, 180]"
            else:
                return True
        except (ValueError, TypeError) as exc:
            reason = f"Non-numeric coordinates: lat={lat}, lon={lon} ({exc})"

        if raise_error:
            raise ValidationError(reason)
        return False

    @classmethod
    def validate_speed(
        cls, sog: Optional[float], raise_error: bool = False
    ) -> bool:
        """Validate Speed Over Ground (SOG) in knots."""
        if sog is None:
            return True
        try:
            s = float(sog)
            if 0.0 <= s <= cls.SOG_UNAVAILABLE:
                return True
            reason = f"Speed Over Ground (SOG) {s} knots is out of bounds [0.0, 102.3]"
        except (ValueError, TypeError):
            reason = f"SOG '{sog}' is not a valid numeric speed"

        if raise_error:
            raise ValidationError(reason)
        return False

    @classmethod
    def validate_course(
        cls, cog: Optional[float], raise_error: bool = False
    ) -> bool:
        """Validate Course Over Ground (COG) in degrees."""
        if cog is None:
            return True
        try:
            c = float(cog)
            if 0.0 <= c <= cls.COG_UNAVAILABLE:
                return True
            reason = f"Course Over Ground (COG) {c} is out of bounds [0.0, 360.0]"
        except (ValueError, TypeError):
            reason = f"COG '{cog}' is not a valid numeric course"

        if raise_error:
            raise ValidationError(reason)
        return False

    @classmethod
    def validate_heading(
        cls, heading: Optional[float], raise_error: bool = False
    ) -> bool:
        """Validate True Heading (0-359 or 511 unavailable)."""
        if heading is None:
            return True
        try:
            h = float(heading)
            if (0.0 <= h <= 359.0) or abs(h - cls.HEADING_UNAVAILABLE) < 1e-4:
                return True
            reason = f"True Heading {h} is out of bounds [0, 359] or 511"
        except (ValueError, TypeError):
            reason = f"Heading '{heading}' is not a valid numeric value"

        if raise_error:
            raise ValidationError(reason)
        return False

    @classmethod
    def validate_record_dict(cls, data: Dict[str, Any]) -> Tuple[bool, Optional[str]]:
        """Validate raw dictionary before converting to AISRecord.

        Returns:
            (True, None) if valid, or (False, rejection_reason).
        """
        # MMSI
        mmsi = data.get("mmsi")
        if mmsi is None or not cls.validate_mmsi(mmsi):
            return False, f"Invalid or missing MMSI: {mmsi}"

        # Coordinates
        lat = data.get("latitude")
        lon = data.get("longitude")
        if lat is None or lon is None or not cls.validate_coordinates(lat, lon):
            return False, f"Invalid or missing coordinates: lat={lat}, lon={lon}"

        # Speed
        sog = data.get("sog")
        if sog is not None and not cls.validate_speed(sog):
            return False, f"Invalid SOG: {sog}"

        # Course
        cog = data.get("cog")
        if cog is not None and not cls.validate_course(cog):
            return False, f"Invalid COG: {cog}"

        # Heading
        heading = data.get("heading")
        if heading is not None and not cls.validate_heading(heading):
            return False, f"Invalid Heading: {heading}"

        return True, None
