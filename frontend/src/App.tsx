import { useEffect, useState, useCallback } from 'react'
import { Header } from './components/Header'
import { InvestigationRunnerModal } from './components/InvestigationRunnerModal'
import { LayerControls, LayerVisibilityState } from './components/Map/LayerControls'
import { TacticalMap } from './components/Map/TacticalMap'
import { TimeScrubber, TimeStepInfo } from './components/Map/TimeScrubber'
import {
  getHealth,
  getInvestigation,
  getInvestigationLayer,
  getScene,
  getScenes,
  listInvestigations,
  runInvestigation,
} from './services/api'
import {
  GeoJsonFeatureCollection,
  HealthResponse,
  InvestigationDetailResponse,
  InvestigationSummaryItem,
  SceneDetailResponse,
  SceneSummary,
} from './types'

export function App() {
  // System Health Telemetry State
  const [health, setHealth] = useState<HealthResponse | null>(null)
  const [healthLoading, setHealthLoading] = useState<boolean>(true)
  const [healthError, setHealthError] = useState<string | null>(null)

  // Scenarios State
  const [scenes, setScenes] = useState<SceneSummary[]>([])
  const [activeSceneKey, setActiveSceneKey] = useState<string>('strait_of_malacca_spill')
  const [activeScene, setActiveScene] = useState<SceneDetailResponse | null>(null)

  // Investigations State
  const [investigations, setInvestigations] = useState<InvestigationSummaryItem[]>([])
  const [activeInvestigationId, setActiveInvestigationId] = useState<string | null>(null)
  const [activeInvestigation, setActiveInvestigation] = useState<InvestigationDetailResponse | null>(null)
  const [invLoading, setInvLoading] = useState<boolean>(false)
  const [invError, setInvError] = useState<string | null>(null)

  // GeoJSON Vector Overlays State
  const [spillsGeoJson, setSpillsGeoJson] = useState<GeoJsonFeatureCollection | null>(null)
  const [correlatedGeoJson, setCorrelatedGeoJson] = useState<GeoJsonFeatureCollection | null>(null)
  const [darkVesselsGeoJson, setDarkVesselsGeoJson] = useState<GeoJsonFeatureCollection | null>(null)
  const [driftGeoJson, setDriftGeoJson] = useState<GeoJsonFeatureCollection | null>(null)
  const [sourceCompatibilityGeoJson, setSourceCompatibilityGeoJson] = useState<GeoJsonFeatureCollection | null>(null)

  // Layer Visibility State
  const [layerState, setLayerState] = useState<LayerVisibilityState>({
    rasterMode: 'preview',
    rasterOpacity: 80,
    showSpills: true,
    showAisVessels: true,
    showDarkVessels: true,
    showTrajectories: true,
    showOriginCones: true,
    showGraticule: true,
    showRangeRings: true,
  })

  // Selected Map Feature
  const [selectedFeatureId, setSelectedFeatureId] = useState<string | null>(null)
  const [selectedFeatureType, setSelectedFeatureType] = useState<string | null>(null)
  const [selectedFeatureProps, setSelectedFeatureProps] = useState<Record<string, unknown> | null>(null)

  // Simulation Time-Scrubber State
  const [activeTimeStep, setActiveTimeStep] = useState<TimeStepInfo | null>(null)

  // Modal State
  const [isRunnerOpen, setIsRunnerOpen] = useState<boolean>(false)

  // ----------------------------------------------------------------------
  // Telemetry & Scenario Fetchers
  // ----------------------------------------------------------------------

  const fetchHealth = useCallback(async () => {
    setHealthLoading(true)
    setHealthError(null)
    try {
      const data = await getHealth()
      setHealth(data)
    } catch (err: unknown) {
      setHealthError(err instanceof Error ? err.message : 'Backend unreachable')
    } finally {
      setHealthLoading(false)
    }
  }, [])

  const fetchScenesCatalog = useCallback(async () => {
    try {
      const res = await getScenes()
      setScenes(res.scenes)
      if (res.scenes.length > 0 && !activeSceneKey) {
        setActiveSceneKey(res.scenes[0].scenario_key)
      }
    } catch (err: unknown) {
      console.error('Failed to load SAR scenes catalog:', err)
    }
  }, [activeSceneKey])

  const fetchActiveSceneDetails = useCallback(async (key: string) => {
    if (!key) return
    try {
      const detail = await getScene(key)
      setActiveScene(detail)
    } catch (err: unknown) {
      console.error(`Failed to load scene details for ${key}:`, err)
    }
  }, [])

  // ----------------------------------------------------------------------
  // Investigation & GeoJSON Fetchers
  // ----------------------------------------------------------------------

  const loadInvestigationDetails = useCallback(async (id: string) => {
    setInvLoading(true)
    setInvError(null)
    setSelectedFeatureId(null)
    setSelectedFeatureProps(null)

    try {
      const detail = await getInvestigation(id)
      setActiveInvestigation(detail)
      setActiveInvestigationId(id)

      if (detail.scenario_key && detail.scenario_key !== activeSceneKey) {
        setActiveSceneKey(detail.scenario_key)
      }

      // Fetch all available GeoJSON layers in parallel
      const [spills, correlated, dark, drift, compat] = await Promise.all([
        getInvestigationLayer(id, 'spills').catch(() => null),
        getInvestigationLayer(id, 'correlated_vessels').catch(() => null),
        getInvestigationLayer(id, 'dark_vessels').catch(() => null),
        getInvestigationLayer(id, 'drift_trajectories').catch(() => null),
        getInvestigationLayer(id, 'source_compatibility').catch(() => null),
      ])

      setSpillsGeoJson(spills)
      setCorrelatedGeoJson(correlated)
      setDarkVesselsGeoJson(dark)
      setDriftGeoJson(drift)
      setSourceCompatibilityGeoJson(compat)
    } catch (err: unknown) {
      setInvError(err instanceof Error ? err.message : `Failed to load investigation ${id}`)
    } finally {
      setInvLoading(false)
    }
  }, [activeSceneKey])

  const fetchInvestigationsList = useCallback(async (preferredId?: string) => {
    try {
      const res = await listInvestigations({ limit: 50 })
      setInvestigations(res.investigations)

      if (preferredId) {
        await loadInvestigationDetails(preferredId)
      } else if (res.investigations.length > 0) {
        await loadInvestigationDetails(res.investigations[0].id)
      } else {
        // Materialize initial baseline investigation if catalog is empty
        console.info('Materializing initial baseline investigation...')
        setInvLoading(true)
        const baseline = await runInvestigation({
          scene_id: activeSceneKey || 'strait_of_malacca_spill',
          title: 'Initial Tactical Surveillance Scan',
          wind_speed_mps: 5.0,
          wind_dir_deg: 240.0,
          lookback_hours: 4.0,
          forecast_hours: 12.0,
          overwrite: true,
        })
        setActiveInvestigation(baseline)
        setActiveInvestigationId(baseline.id)
        const refreshed = await listInvestigations({ limit: 50 })
        setInvestigations(refreshed.investigations)
        await loadInvestigationDetails(baseline.id)
      }
    } catch (err: unknown) {
      setInvError(err instanceof Error ? err.message : 'Failed to query investigations')
      setInvLoading(false)
    }
  }, [activeSceneKey, loadInvestigationDetails])

  // ----------------------------------------------------------------------
  // Initial Boot Lifecycle
  // ----------------------------------------------------------------------

  useEffect(() => {
    fetchHealth()
    fetchScenesCatalog()
    fetchInvestigationsList()
  }, [fetchHealth, fetchScenesCatalog, fetchInvestigationsList])

  useEffect(() => {
    if (activeSceneKey) {
      fetchActiveSceneDetails(activeSceneKey)
    }
  }, [activeSceneKey, fetchActiveSceneDetails])

  // ----------------------------------------------------------------------
  // Handlers
  // ----------------------------------------------------------------------

  const handleSelectScene = (sceneKey: string) => {
    setActiveSceneKey(sceneKey)
  }

  const handleSelectInvestigation = (invId: string) => {
    loadInvestigationDetails(invId)
  }

  const handleInvestigationCreated = (newInv: InvestigationDetailResponse) => {
    setActiveInvestigation(newInv)
    setActiveInvestigationId(newInv.id)
    fetchInvestigationsList(newInv.id)
  }

  const handleSelectFeature = (
    featureId: string | null,
    featureType?: string,
    properties?: Record<string, unknown>
  ) => {
    setSelectedFeatureId(featureId)
    setSelectedFeatureType(featureType || null)
    setSelectedFeatureProps(properties || null)
  }

  // Layer counts for LayerControls
  const layerCounts = {
    spills: spillsGeoJson?.features?.length ?? activeInvestigation?.summary.spills_count ?? 0,
    aisVessels: correlatedGeoJson?.features?.length ?? activeInvestigation?.summary.cooperative_vessels_count ?? 0,
    darkVessels: darkVesselsGeoJson?.features?.length ?? activeInvestigation?.summary.dark_vessels_count ?? 0,
    trajectories: driftGeoJson?.features?.filter((f) => f.geometry.type === 'LineString').length ?? 0,
    originCones:
      driftGeoJson?.features?.filter(
        (f) => f.geometry.type === 'Polygon' && f.properties?.label === 'POSSIBLE_SOURCE_ORIGIN_REGION'
      ).length ?? 0,
  }

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col font-sans select-none">
      {/* Tactical Top Navigation Bar */}
      <Header
        health={health}
        healthLoading={healthLoading}
        healthError={healthError}
        onRefreshHealth={fetchHealth}
        scenes={scenes}
        activeSceneKey={activeSceneKey}
        onSelectScene={handleSelectScene}
        investigations={investigations}
        activeInvestigationId={activeInvestigationId}
        onSelectInvestigation={handleSelectInvestigation}
        onOpenRunnerModal={() => setIsRunnerOpen(true)}
      />

      {/* Main Tactical Dashboard Container */}
      <main className="flex-1 flex flex-col p-4 max-w-[1920px] w-full mx-auto gap-4">
        {/* Tactical Operational Telemetry Banner */}
        {activeInvestigation && (
          <div className="bg-slate-900/90 border border-slate-800 rounded-lg p-3 px-4 shadow-lg flex flex-wrap items-center justify-between gap-4 font-mono text-xs">
            {/* Case & Execution Metrics */}
            <div className="flex items-center gap-4 flex-wrap">
              <div>
                <span className="text-slate-500 uppercase text-[10px] block">Investigation ID</span>
                <span className="text-sky-400 font-bold">{activeInvestigation.id}</span>
              </div>
              <div className="h-6 w-px bg-slate-800 hidden sm:block" />
              <div>
                <span className="text-slate-500 uppercase text-[10px] block">Scenario Key</span>
                <span className="text-slate-200">{activeInvestigation.scenario_key}</span>
              </div>
              <div className="h-6 w-px bg-slate-800 hidden sm:block" />
              <div>
                <span className="text-slate-500 uppercase text-[10px] block">Pipeline Latency</span>
                <span className="text-emerald-400 font-bold">
                  {activeInvestigation.execution_time_ms ? `${activeInvestigation.execution_time_ms.toFixed(0)} ms` : 'N/A'}
                </span>
              </div>
              <div className="h-6 w-px bg-slate-800 hidden sm:block" />
              <div>
                <span className="text-slate-500 uppercase text-[10px] block">Forcing Wind</span>
                <span className="text-slate-200">
                  {activeInvestigation.pdf_ready_data.forcing_parameters?.wind_speed_mps} m/s @{' '}
                  {activeInvestigation.pdf_ready_data.forcing_parameters?.wind_direction_from_deg}°
                </span>
              </div>
            </div>

            {/* Target & Spill Count Metrics */}
            <div className="flex items-center gap-3 flex-wrap">
              <div className="flex items-center gap-2 bg-slate-950 px-3 py-1.5 rounded border border-purple-900/60 bg-purple-950/20">
                <span className="text-purple-400 font-bold">🛢️ Oil Slicks:</span>
                <span className="font-bold text-purple-200">
                  {layerCounts.spills} ({activeInvestigation.summary.total_spill_area_km2?.toFixed(2) ?? '0.00'} km²)
                </span>
              </div>
              <div className="flex items-center gap-2 bg-slate-950 px-3 py-1.5 rounded border border-emerald-900/60 bg-emerald-950/20">
                <span className="text-emerald-400 font-bold">🚢 AIS Cooperative:</span>
                <span className="font-bold text-emerald-200">{layerCounts.aisVessels}</span>
              </div>
              <div className="flex items-center gap-2 bg-slate-950 px-3 py-1.5 rounded border border-red-900/60 bg-red-950/20">
                <span className="text-red-400 font-bold">⚠️ Dark Targets:</span>
                <span className="font-bold text-red-200">{layerCounts.darkVessels}</span>
              </div>
              {activeInvestigation.summary.top_candidate && (
                <div
                  className="flex items-center gap-2 bg-amber-950/30 px-3 py-1.5 rounded border border-amber-800/60 text-amber-300 cursor-pointer hover:bg-amber-900/40"
                  onClick={() =>
                    handleSelectFeature(
                      activeInvestigation.summary.top_candidate?.vessel_id || null,
                      'TOP_POLLUTER_CANDIDATE',
                      activeInvestigation.summary.top_candidate as unknown as Record<string, unknown>
                    )
                  }
                  title="Click to inspect top candidate polluter"
                >
                  <span>🎯 Top Suspect:</span>
                  <span className="font-bold">
                    {activeInvestigation.summary.top_candidate.vessel_name || activeInvestigation.summary.top_candidate.vessel_id}
                  </span>
                  <span className="text-[10px] px-1 bg-amber-900/60 rounded">
                    Score: {activeInvestigation.summary.top_candidate.combined_score?.toFixed(1) ?? 'N/A'}
                  </span>
                </div>
              )}
            </div>
          </div>
        )}

        {/* Loading & Error States */}
        {invLoading && (
          <div className="p-3 bg-sky-950/30 border border-sky-800/60 text-sky-400 text-xs rounded-lg font-mono flex items-center gap-3">
            <span className="w-2.5 h-2.5 rounded-full bg-sky-400 animate-ping" />
            <span>Streaming investigation bundle, GeoJSON layers, and false-color radar imagery...</span>
          </div>
        )}
        {invError && (
          <div className="p-3 bg-red-950/40 border border-red-800 text-red-300 text-xs rounded-lg font-mono flex items-center gap-3">
            <span>⚠️</span>
            <span>{invError}</span>
          </div>
        )}

        {/* Tactical Workspace: Map Canvas + Intelligence Sidebar */}
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 flex-1">
          {/* Central Interactive Tactical Map Canvas (Dominant 2 columns) */}
          <div className="lg:col-span-2 bg-slate-900 border border-slate-800 rounded-xl overflow-hidden flex flex-col shadow-2xl relative min-h-[580px]">
            {/* Tactical Map Header Bar */}
            <div className="bg-slate-950/90 border-b border-slate-800 px-4 py-2 flex justify-between items-center z-10 font-mono text-xs">
              <div className="flex items-center gap-2">
                <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
                <span className="font-bold uppercase tracking-wider text-sky-400">Tactical Radar Display</span>
                <span className="text-slate-500">•</span>
                <span className="text-slate-300">{activeScene?.name || activeSceneKey}</span>
              </div>
              <div className="text-[11px] text-slate-400 flex items-center gap-3">
                <span>Underlay: <strong className="text-slate-200 capitalize">{layerState.rasterMode}</strong></span>
                <span>Layers Active: <strong className="text-sky-300">{activeInvestigation?.available_layers.length ?? 0}</strong></span>
              </div>
            </div>

            {/* Canvas / SVG Map Area */}
            <div className="relative flex-1 w-full h-full min-h-[460px]">
              <TacticalMap
                scene={activeScene}
                investigation={activeInvestigation}
                spillsGeoJson={spillsGeoJson}
                correlatedGeoJson={correlatedGeoJson}
                darkVesselsGeoJson={darkVesselsGeoJson}
                driftGeoJson={driftGeoJson}
                sourceCompatibilityGeoJson={sourceCompatibilityGeoJson}
                layerState={layerState}
                activeTimeStep={activeTimeStep}
                selectedFeatureId={selectedFeatureId}
                onSelectFeature={handleSelectFeature}
              />

              {/* Floating Tactical Layer Manager */}
              <LayerControls
                layers={layerState}
                onChange={setLayerState}
                counts={layerCounts}
              />
            </div>

            {/* Bottom Drift Simulation Time-Scrubber */}
            <TimeScrubber
              driftGeoJson={driftGeoJson}
              acquisitionTime={activeInvestigation?.pdf_ready_data.metadata.acquisition_time || activeScene?.acquisition_time}
              activeTimestamp={activeTimeStep?.isoString || null}
              onTimeChange={setActiveTimeStep}
            />
          </div>

          {/* Intelligence & Feature Inspection Drawer (1 column) */}
          <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 flex flex-col shadow-xl font-mono text-xs space-y-4">
            <div className="border-b border-slate-800 pb-3 flex justify-between items-center">
              <div>
                <h3 className="text-sm font-bold tracking-wide uppercase text-sky-400 flex items-center gap-2">
                  <span>🎯</span> Target Intelligence
                </h3>
                <p className="text-[11px] text-slate-400 mt-0.5">
                  Click feature on map to inspect forensic telemetry
                </p>
              </div>
              {selectedFeatureId && (
                <button
                  onClick={() => setSelectedFeatureId(null)}
                  className="text-slate-500 hover:text-slate-300 text-[11px] px-1.5 py-0.5 rounded border border-slate-700 cursor-pointer"
                  title="Clear selection"
                >
                  Clear
                </button>
              )}
            </div>

            {/* Active Selected Feature Inspector Card */}
            {selectedFeatureId && selectedFeatureProps ? (
              <div className="bg-slate-950 p-4 rounded-lg border border-sky-800/80 space-y-2 shadow-inner">
                <div className="flex justify-between items-start">
                  <span className="text-[10px] text-sky-400 font-bold uppercase tracking-wider">
                    {selectedFeatureType || 'TARGET INSPECTION'}
                  </span>
                  <span className="px-1.5 py-0.5 rounded text-[10px] font-bold bg-sky-950 text-sky-300 border border-sky-800">
                    {selectedFeatureId}
                  </span>
                </div>

                <div className="text-slate-100 font-bold text-sm">
                  {(selectedFeatureProps.vessel_name as string) || (selectedFeatureProps.spill_id as string) || selectedFeatureId}
                </div>

                <div className="text-slate-400 text-[11px] space-y-1 pt-1 border-t border-slate-800">
                  {Boolean(selectedFeatureProps.mmsi) && (
                    <div className="flex justify-between">
                      <span>MMSI:</span>
                      <span className="text-slate-200">{String(selectedFeatureProps.mmsi)}</span>
                    </div>
                  )}
                  {Boolean(selectedFeatureProps.classification) && (
                    <div className="flex justify-between">
                      <span>Classification:</span>
                      <span
                        className={`font-bold ${
                          selectedFeatureProps.classification === 'DARK_VESSEL' ||
                          selectedFeatureProps.classification === 'UNMATCHED_SAR_TARGET'
                            ? 'text-red-400'
                            : 'text-emerald-400'
                        }`}
                      >
                        {String(selectedFeatureProps.classification)}
                      </span>
                    </div>
                  )}
                  {Boolean(selectedFeatureProps.area_km2) && (
                    <div className="flex justify-between">
                      <span>Slick Area:</span>
                      <span className="text-purple-300 font-bold">
                        {Number(selectedFeatureProps.area_km2).toFixed(3)} km²
                      </span>
                    </div>
                  )}
                  {selectedFeatureProps.cpa_distance_km !== undefined && selectedFeatureProps.cpa_distance_km !== null && (
                    <div className="flex justify-between">
                      <span>CPA Distance:</span>
                      <span className="text-amber-300 font-bold">
                        {Number(selectedFeatureProps.cpa_distance_km).toFixed(3)} km
                      </span>
                    </div>
                  )}
                  {selectedFeatureProps.drift_compatibility_score !== undefined && (
                    <div className="flex justify-between">
                      <span>Drift Compatibility:</span>
                      <span className="text-amber-400 font-bold">
                        {Number(selectedFeatureProps.drift_compatibility_score).toFixed(1)}/100
                      </span>
                    </div>
                  )}
                  {selectedFeatureProps.instantaneous_suspicion_score !== undefined && (
                    <div className="flex justify-between">
                      <span>Instant Suspicion:</span>
                      <span className="text-slate-200 font-bold">
                        {Number(selectedFeatureProps.instantaneous_suspicion_score).toFixed(1)}/100
                      </span>
                    </div>
                  )}
                  {selectedFeatureProps.combined_investigative_score !== undefined && (
                    <div className="flex justify-between">
                      <span>Combined Priority:</span>
                      <span className="text-sky-400 font-bold">
                        {Number(selectedFeatureProps.combined_investigative_score).toFixed(1)}/100
                      </span>
                    </div>
                  )}
                </div>

                {/* Evidentiary Contrast Explanation */}
                {Boolean(selectedFeatureProps.evidentiary_contrast) && (
                  <div className="mt-2 p-2 bg-slate-900 rounded border border-slate-800 text-[10px] text-slate-300 leading-relaxed">
                    <span className="text-sky-400 font-bold block mb-0.5">Evidentiary Assessment:</span>
                    {String(selectedFeatureProps.evidentiary_contrast)}
                  </div>
                )}
              </div>
            ) : (
              /* Top Suspect Card Default */
              activeInvestigation?.summary.top_candidate ? (
                <div
                  className="bg-slate-950 p-4 rounded-lg border border-amber-800/60 space-y-2 cursor-pointer hover:border-amber-600 transition-all"
                  onClick={() =>
                    handleSelectFeature(
                      activeInvestigation.summary.top_candidate?.vessel_id || null,
                      'TOP_POLLUTER_CANDIDATE',
                      activeInvestigation.summary.top_candidate as unknown as Record<string, unknown>
                    )
                  }
                >
                  <div className="flex justify-between items-start">
                    <span className="text-[10px] text-amber-400 font-bold uppercase tracking-wider">
                      Primary Attribution Suspect
                    </span>
                    <span className="px-1.5 py-0.5 rounded text-[10px] bg-amber-950 text-amber-300 border border-amber-800">
                      {activeInvestigation.summary.top_candidate.compatibility_tier || 'COMPATIBLE'}
                    </span>
                  </div>
                  <div className="text-slate-100 font-bold text-sm">
                    {activeInvestigation.summary.top_candidate.vessel_name || 'SYN_MT_OCEAN_PIONEER'}
                  </div>
                  <div className="text-slate-400 text-[11px] grid grid-cols-2 gap-2 pt-1 border-t border-slate-800">
                    <div>MMSI: <span className="text-slate-200">{activeInvestigation.summary.top_candidate.mmsi || 'N/A'}</span></div>
                    <div>Combined: <span className="text-amber-400 font-bold">{activeInvestigation.summary.top_candidate.combined_score?.toFixed(1) ?? 'N/A'}/100</span></div>
                    <div>Drift Score: <span className="text-slate-200">{activeInvestigation.summary.top_candidate.drift_score?.toFixed(1) ?? 'N/A'}/100</span></div>
                    <div>Suspicion: <span className="text-slate-200">{activeInvestigation.summary.top_candidate.suspicion_score?.toFixed(1) ?? 'N/A'}/100</span></div>
                  </div>
                </div>
              ) : (
                <div className="p-4 bg-slate-950 rounded-lg border border-slate-800 text-slate-500 text-center">
                  Select a vessel or slick on the tactical map to inspect kinematics
                </div>
              )
            )}

            {/* Candidate Polluters Quick List */}
            <div className="flex-1 bg-slate-950 p-3 rounded-lg border border-slate-800 space-y-2 overflow-y-auto max-h-[280px]">
              <div className="text-slate-400 text-[11px] font-semibold uppercase tracking-wider border-b border-slate-800 pb-1 flex justify-between">
                <span>Attribution Candidates</span>
                <span>Combined</span>
              </div>
              <div className="space-y-1">
                {activeInvestigation?.pdf_ready_data.compatibility_table?.map((c) => (
                  <div
                    key={c.vessel_id}
                    onClick={() =>
                      handleSelectFeature(
                        c.vessel_id,
                        'CANDIDATE_VESSEL',
                        c as unknown as Record<string, unknown>
                      )
                    }
                    className={`flex justify-between items-center p-1.5 rounded cursor-pointer transition-colors ${
                      selectedFeatureId === c.vessel_id
                        ? 'bg-sky-950/80 border border-sky-800'
                        : 'hover:bg-slate-900 border border-transparent'
                    }`}
                  >
                    <div>
                      <div className="text-slate-200 font-semibold">{c.vessel_name}</div>
                      <div className="text-[10px] text-slate-500">
                        {c.compatibility_tier.replace('DRIFT_', '')} • CPA: {c.cpa_distance_km ? `${c.cpa_distance_km.toFixed(2)} km` : 'N/A'}
                      </div>
                    </div>
                    <div className="text-right">
                      <div className="text-amber-400 font-bold">
                        {c.combined_priority_score ? c.combined_priority_score.toFixed(1) : '0.0'}
                      </div>
                      <div className="text-[9px] text-slate-500">
                        Drift: {c.drift_compatibility_score ? c.drift_compatibility_score.toFixed(0) : '0'}
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </div>

            {/* Quick Actions */}
            <div className="pt-2 border-t border-slate-800 flex gap-2">
              <button
                onClick={() => setIsRunnerOpen(true)}
                className="flex-1 py-2 bg-slate-800 hover:bg-slate-700 text-sky-400 rounded font-semibold transition-colors flex items-center justify-center gap-1.5 cursor-pointer text-xs"
              >
                <span>⚙️</span> New Case
              </button>
            </div>
          </div>
        </div>
      </main>

      {/* Persistent Academic & Legal Disclaimer Footer */}
      <footer className="bg-slate-950 border-t border-slate-800/80 px-4 py-2 text-center text-[10px] text-slate-500 font-mono">
        <p>
          <strong className="text-slate-400">ACADEMIC PROTOTYPE NOTICE:</strong> Detections, trajectories, and candidate vessel rankings are produced by an academic demonstration system using synthetic simulation data. Candidate rankings reflect hydrodynamic and kinematic consistency, not legal proof of vessel attribution or regulatory discharge violation.
        </p>
      </footer>

      {/* Unified Investigation Dispatch Modal */}
      <InvestigationRunnerModal
        isOpen={isRunnerOpen}
        onClose={() => setIsRunnerOpen(false)}
        scenes={scenes}
        activeSceneKey={activeSceneKey}
        onInvestigationCreated={handleInvestigationCreated}
      />
    </div>
  )
}

export default App
