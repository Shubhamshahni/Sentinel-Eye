/**
 * Domain TypeScript interfaces for Sentinel Eye (P-Senti).
 * Strictly mirrors Phase 6 FastAPI backend Pydantic schemas.
 */

// ----------------------------------------------------------------------
// Health & Telemetry Contracts
// ----------------------------------------------------------------------

export interface ModuleStatusDetails {
  sar?: {
    scenarios?: string[]
    bands_found?: boolean
    error?: string
  }
  detection?: {
    cache_available?: boolean
    pipeline_initialized?: boolean
  }
  ais?: {
    sample_feed_present?: boolean
  }
  cmems?: {
    current_grids_present?: boolean
  }
  storage?: {
    sqlite_connected?: boolean
    filesystem_writable?: boolean
    error?: string
  }
  [key: string]: unknown
}

export interface ModuleStatus {
  sar_engine: string
  detection_engine: string
  ais_engine: string
  cmems_engine: string
  storage: string
  details?: ModuleStatusDetails
}

export interface HealthResponse {
  status: 'healthy' | 'degraded' | string
  version: string
  environment: string
  timestamp: string
  modules: ModuleStatus
}

// ----------------------------------------------------------------------
// Common & Provenance Contracts
// ----------------------------------------------------------------------

export interface ProvenanceResponse {
  is_synthetic: boolean
  provenance: string
  disclaimer: string
}

export interface ErrorDetail {
  code: string
  message: string
  details?: Record<string, unknown>
  path?: string | null
}

export interface StandardErrorResponse {
  error: ErrorDetail
}

// ----------------------------------------------------------------------
// SAR Scenario Contracts
// ----------------------------------------------------------------------

export interface SceneBoundingBox {
  min_lat: number
  min_lon: number
  max_lat: number
  max_lon: number
}

export interface SceneSummary {
  scenario_key: string
  scene_id: string
  name: string
  center_lat: number
  center_lon: number
  dimensions: [number, number] | number[]
  pixel_spacing_m: number
  sea_state: string
  has_land: boolean
  preview_available: boolean
  ard_materialized: boolean
  preview_endpoint: string
}

export interface SceneListResponse {
  scenes: SceneSummary[]
  total: number
  provenance?: ProvenanceResponse
}

export interface SceneDetailResponse extends SceneSummary {
  bbox: SceneBoundingBox
  acquisition_time?: string | null
  satellite: string
  mode: string
  polarization: string
  provenance?: ProvenanceResponse
}

// ----------------------------------------------------------------------
// Investigation Contracts
// ----------------------------------------------------------------------

export interface InvestigationCreateRequest {
  scene_id: string
  investigation_id?: string | null
  title?: string | null
  wind_speed_mps?: number
  wind_dir_deg?: number
  lookback_hours?: number
  forecast_hours?: number
  overwrite?: boolean
}

export interface InvestigationSummaryItem {
  id: string
  scene_id: string
  title: string
  created_at: string
  status: 'COMPLETED' | 'FAILED' | 'PROCESSING' | 'PENDING' | string
  spills_count: number
  vessels_count: number
  dark_vessels_count: number
  top_candidate_mmsi?: string | number | null
  top_candidate_name?: string | null
  top_candidate_score?: number | null
  error_message?: string | null
  is_synthetic: boolean
}

export interface InvestigationListResponse {
  investigations: InvestigationSummaryItem[]
  total: number
  limit: number
  offset: number
  provenance?: ProvenanceResponse
}

export interface TopCandidateSummary {
  vessel_id: string
  mmsi?: string | number | null
  vessel_name?: string | null
  combined_score?: number | null
  drift_score?: number | null
  suspicion_score?: number | null
  compatibility_tier?: string | null
}

export interface InvestigationSummaryData {
  spills_count: number
  total_spill_area_km2?: number
  vessels_count: number
  dark_vessels_count: number
  cooperative_vessels_count: number
  top_candidate?: TopCandidateSummary | null
  [key: string]: unknown
}

// Phase 8 PDF evidence dossier structures
export interface ForcingParameters {
  wind_speed_mps: number
  wind_direction_from_deg: number
  current_data_source: string
  lookback_hours: number
  forecast_hours: number
}

export interface CorrelationRecord {
  vessel_id: string
  mmsi: string | number
  vessel_name: string
  vessel_type: string
  classification: string
  carriage_obligation: string
  distance_to_spill_km?: number | null
  alignment_delta_deg?: number | null
  scores: {
    proximity: number
    alignment: number
    transponder: number
    capability: number
    total_suspicion: number
  }
  investigative_tier: string
}

export interface CompatibilityRecord {
  vessel_id: string
  mmsi?: string | number | null
  vessel_name: string
  cpa_distance_km?: number | null
  joint_uncertainty_km?: number | null
  normalized_uncertainty_ratio?: number | null
  drift_compatibility_score?: number | null
  compatibility_tier: string
  suspicion_priority_score?: number | null
  combined_priority_score?: number | null
  evidentiary_contrast?: string | null
}

export interface PdfReadyData {
  metadata: {
    investigation_id: string
    scene_id: string
    scenario_name: string
    acquisition_time: string
    satellite: string
    mode: string
    polarization: string
    pixel_spacing_m: number
    dimensions: [number, number] | number[]
    bbox: SceneBoundingBox
    sea_state: string
    has_land: boolean
    execution_time_ms: number
  }
  forcing_parameters: ForcingParameters
  detections_table?: Record<string, unknown>
  correlation_table: CorrelationRecord[]
  compatibility_table: CompatibilityRecord[]
  top_candidate?: TopCandidateSummary | null
  [key: string]: unknown
}

export interface InvestigationDetailResponse {
  id: string
  scene_id: string
  scenario_key: string
  title: string
  created_at: string
  status: string
  execution_time_ms: number
  summary: InvestigationSummaryData
  available_layers: string[]
  available_images: string[]
  pdf_ready_data: PdfReadyData
  is_synthetic: boolean
  provenance: string
  disclaimer: string
}

// ----------------------------------------------------------------------
// RFC 7946 GeoJSON Standard Types
// ----------------------------------------------------------------------

export type GeoJsonGeometryType =
  | 'Point'
  | 'MultiPoint'
  | 'LineString'
  | 'MultiLineString'
  | 'Polygon'
  | 'MultiPolygon'
  | 'GeometryCollection'

export interface GeoJsonGeometry {
  type: GeoJsonGeometryType
  coordinates: any // eslint-disable-line @typescript-eslint/no-explicit-any
}

export interface GeoJsonFeature<P = Record<string, any>> { // eslint-disable-line @typescript-eslint/no-explicit-any
  type: 'Feature'
  id?: string | number
  geometry: GeoJsonGeometry
  properties: P
}

export interface GeoJsonFeatureCollection<P = Record<string, any>> { // eslint-disable-line @typescript-eslint/no-explicit-any
  type: 'FeatureCollection'
  features: GeoJsonFeature<P>[]
  properties?: Record<string, any> // eslint-disable-line @typescript-eslint/no-explicit-any
}
