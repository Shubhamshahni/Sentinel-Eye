"""Local AIS parser for CSV and JSON datasets with fault-tolerant error handling."""

import csv
import io
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Sequence, Union

from core.contracts.ais_contract import AISRecord, AISTrack
from core.errors import DataIngestionError
from core.ais.validator import AISValidator

logger = logging.getLogger("p_senti.core.ais")


class LocalAISParser:
    """Parser for local AIS datasets (CSV and JSON) with corrupt row filtering and track assembly."""

    # Common aliases for AIS fields across different open datasets (NOAA, MarineCadastre, Spire, etc.)
    MMSI_FIELDS = ("mmsi", "mmsi_num", "user_id", "vessel_mmsi")
    TIME_FIELDS = ("timestamp", "basedatetime", "time", "datetime", "date_time", "t", "msg_time")
    LAT_FIELDS = ("latitude", "lat", "y", "vessel_lat")
    LON_FIELDS = ("longitude", "lon", "long", "x", "vessel_lon")
    SOG_FIELDS = ("sog", "speed", "speed_over_ground")
    COG_FIELDS = ("cog", "course", "course_over_ground")
    HEADING_FIELDS = ("heading", "true_heading", "th")
    NAV_STATUS_FIELDS = ("nav_status", "navstatus", "status", "navigation_status")
    VESSEL_NAME_FIELDS = ("vessel_name", "vesselname", "ship_name", "shipname", "name")
    VESSEL_TYPE_FIELDS = ("vessel_type", "vesseltype", "shiptype", "type")
    CALLSIGN_FIELDS = ("callsign", "call_sign")

    def __init__(self) -> None:
        self.total_records_processed: int = 0
        self.valid_records_count: int = 0
        self.rejected_records_count: int = 0
        self.rejection_reasons: List[str] = []

    def reset_stats(self) -> None:
        """Reset parser processing metrics."""
        self.total_records_processed = 0
        self.valid_records_count = 0
        self.rejected_records_count = 0
        self.rejection_reasons = []

    def parse_file(self, file_path: Union[Path, str]) -> List[AISRecord]:
        """Parse AIS records from a local file (.csv or .json).

        Args:
            file_path: Path to AIS dataset file.

        Returns:
            List of valid AISRecord instances.
        """
        path = Path(file_path)
        if not path.exists():
            raise DataIngestionError(f"AIS file does not exist: {path}")

        suffix = path.suffix.lower()
        if suffix == ".csv":
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                return self.parse_csv_string(f.read())
        elif suffix == ".json":
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                return self.parse_json_string(f.read())
        else:
            raise DataIngestionError(f"Unsupported AIS file extension '{suffix}'. Expected .csv or .json")

    def parse_csv_string(self, csv_text: str) -> List[AISRecord]:
        """Parse AIS records from a raw CSV formatted text string."""
        f = io.StringIO(csv_text.strip())
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            return []

        # Standardize column names (lowercase and stripped)
        field_map = {fn.strip().lower(): fn for fn in reader.fieldnames if fn}

        valid_records: List[AISRecord] = []
        for line_no, row in enumerate(reader, start=2):
            self.total_records_processed += 1
            record_dict = self._extract_fields_from_row(row, field_map)

            record = self._validate_and_build(record_dict, source_ref=f"line {line_no}")
            if record:
                valid_records.append(record)
                self.valid_records_count += 1
            else:
                self.rejected_records_count += 1

        return valid_records

    def parse_json_string(self, json_text: str) -> List[AISRecord]:
        """Parse AIS records from a JSON array or newline-delimited JSON (NDJSON) string."""
        raw_items: List[Dict[str, Any]] = []
        text = json_text.strip()
        if not text:
            return []

        # Try parsing as full JSON array
        if text.startswith("["):
            try:
                data = json.loads(text)
                if isinstance(data, list):
                    raw_items = data
            except json.JSONDecodeError as exc:
                raise DataIngestionError(f"Malformed JSON array: {exc}") from exc
        else:
            # Parse line-by-line (NDJSON / JSONL)
            for line in text.splitlines():
                line = line.strip()
                if line:
                    try:
                        obj = json.loads(line)
                        if isinstance(obj, dict):
                            raw_items.append(obj)
                    except json.JSONDecodeError:
                        self.total_records_processed += 1
                        self.rejected_records_count += 1
                        self.rejection_reasons.append("Unparseable JSONL line")

        valid_records: List[AISRecord] = []
        for idx, item in enumerate(raw_items, start=1):
            self.total_records_processed += 1
            # Normalize dictionary key mapping (lowercase_alias -> original_key)
            key_map = {k.strip().lower(): k for k in item.keys() if isinstance(k, str)}
            record_dict = self._extract_fields_from_row(item, key_map)

            record = self._validate_and_build(record_dict, source_ref=f"item {idx}")
            if record:
                valid_records.append(record)
                self.valid_records_count += 1
            else:
                self.rejected_records_count += 1

        return valid_records

    def parse_tracks(self, records: Sequence[AISRecord]) -> Dict[int, AISTrack]:
        """Group a sequence of AIS records into chronological tracks keyed by MMSI.

        Args:
            records: Validated AIS records.

        Returns:
            Dictionary mapping MMSI integer to AISTrack.
        """
        tracks: Dict[int, AISTrack] = {}
        for rec in records:
            if rec.mmsi not in tracks:
                tracks[rec.mmsi] = AISTrack(
                    mmsi=rec.mmsi,
                    vessel_name=rec.vessel_name,
                )
            tracks[rec.mmsi].add_record(rec)

        return tracks

    def _extract_fields_from_row(
        self, row: Dict[str, Any], lookup_map: Dict[str, str]
    ) -> Dict[str, Any]:
        """Extract canonical AIS attributes using case-insensitive alias lookups."""
        extracted: Dict[str, Any] = {}

        def get_val(aliases: Sequence[str]) -> Any:
            for alias in aliases:
                if alias in lookup_map:
                    raw_key = lookup_map[alias]
                    val = row.get(raw_key)
                    if val is not None and str(val).strip() != "":
                        return val
            return None

        extracted["mmsi"] = get_val(self.MMSI_FIELDS)
        extracted["timestamp"] = get_val(self.TIME_FIELDS)
        extracted["latitude"] = get_val(self.LAT_FIELDS)
        extracted["longitude"] = get_val(self.LON_FIELDS)
        extracted["sog"] = get_val(self.SOG_FIELDS)
        extracted["cog"] = get_val(self.COG_FIELDS)
        extracted["heading"] = get_val(self.HEADING_FIELDS)
        extracted["nav_status"] = get_val(self.NAV_STATUS_FIELDS)
        extracted["vessel_name"] = get_val(self.VESSEL_NAME_FIELDS)
        extracted["vessel_type"] = get_val(self.VESSEL_TYPE_FIELDS)
        extracted["callsign"] = get_val(self.CALLSIGN_FIELDS)

        return extracted

    def _validate_and_build(
        self, d: Dict[str, Any], source_ref: str
    ) -> Optional[AISRecord]:
        """Validate mapped field dictionary and construct AISRecord or record rejection."""
        # Check required fields exist
        if d.get("mmsi") is None or d.get("latitude") is None or d.get("longitude") is None or d.get("timestamp") is None:
            reason = f"[{source_ref}] Missing mandatory fields (mmsi/lat/lon/timestamp)"
            self.rejection_reasons.append(reason)
            logger.debug(reason)
            return None

        # Parse timestamp
        parsed_dt = self._parse_datetime(d["timestamp"])
        if parsed_dt is None:
            reason = f"[{source_ref}] Unparseable timestamp: {d['timestamp']}"
            self.rejection_reasons.append(reason)
            logger.debug(reason)
            return None

        # Validate with AISValidator
        is_valid, error_msg = AISValidator.validate_record_dict({
            "mmsi": d["mmsi"],
            "latitude": d["latitude"],
            "longitude": d["longitude"],
            "sog": d["sog"],
            "cog": d["cog"],
            "heading": d["heading"],
        })

        if not is_valid:
            reason = f"[{source_ref}] Rejection: {error_msg}"
            self.rejection_reasons.append(reason)
            logger.debug(reason)
            return None

        # Build clean AISRecord
        try:
            record = AISRecord(
                mmsi=int(d["mmsi"]),
                timestamp=parsed_dt,
                latitude=float(d["latitude"]),
                longitude=float(d["longitude"]),
                sog=float(d["sog"]) if d.get("sog") is not None else None,
                cog=float(d["cog"]) if d.get("cog") is not None else None,
                heading=float(d["heading"]) if d.get("heading") is not None else None,
                nav_status=str(d["nav_status"]).strip() if d.get("nav_status") else None,
                vessel_name=str(d["vessel_name"]).strip() if d.get("vessel_name") else None,
                vessel_type=str(d["vessel_type"]).strip() if d.get("vessel_type") else None,
                callsign=str(d["callsign"]).strip() if d.get("callsign") else None,
            )
            return record
        except Exception as exc:
            reason = f"[{source_ref}] Record construction error: {exc}"
            self.rejection_reasons.append(reason)
            logger.debug(reason)
            return None

    def _parse_datetime(self, val: Any) -> Optional[datetime]:
        """Robustly parse timestamps from strings, ISO-8601, or epoch numbers."""
        if isinstance(val, datetime):
            return val if val.tzinfo else val.replace(tzinfo=timezone.utc)

        if isinstance(val, (int, float)):
            # Epoch timestamp (seconds or milliseconds)
            try:
                epoch = float(val)
                if epoch > 1e11:  # Milliseconds
                    epoch /= 1000.0
                return datetime.fromtimestamp(epoch, tz=timezone.utc)
            except Exception:
                return None

        s = str(val).strip()
        # Formats commonly found in marine telemetry
        formats = (
            "%Y-%m-%dT%H:%M:%SZ",
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%dT%H:%M:%S",
            "%Y/%m/%d %H:%M:%S",
            "%Y-%m-%d %H:%M:%S%z",
            "%d/%m/%Y %H:%M:%S",
        )
        for fmt in formats:
            try:
                dt = datetime.strptime(s, fmt)
                return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
            except ValueError:
                continue

        # Try ISO fallback
        try:
            dt = datetime.fromisoformat(s)
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            return None
