import { useEffect, useState, useCallback } from 'react'
import { Header } from './components/Header'
import { InvestigationRunnerModal } from './components/InvestigationRunnerModal'
import {
  getHealth,
  getInvestigation,
  getScene,
  getScenes,
  listInvestigations,
  runInvestigation,
} from './services/api'
import {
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
  // Investigation Fetchers
  // ----------------------------------------------------------------------

  const loadInvestigationDetails = useCallback(async (id: string) => {
    setInvLoading(true)
    setInvError(null)
    try {
      const detail = await getInvestigation(id)
      setActiveInvestigation(detail)
      setActiveInvestigationId(id)
      if (detail.scenario_key && detail.scenario_key !== activeSceneKey) {
        setActiveSceneKey(detail.scenario_key)
      }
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
        // Load the most recently created investigation
        await loadInvestigationDetails(res.investigations[0].id)
      } else {
        // No investigations exist in SQLite catalog yet; trigger initial baseline run
        console.info('No existing investigations found. Materializing baseline investigation...')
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
        setInvLoading(false)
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
    // Filter or trigger reload if desired
  }

  const handleSelectInvestigation = (invId: string) => {
    loadInvestigationDetails(invId)
  }

  const handleInvestigationCreated = (newInv: InvestigationDetailResponse) => {
    setActiveInvestigation(newInv)
    setActiveInvestigationId(newInv.id)
    fetchInvestigationsList(newInv.id)
  }

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col font-sans">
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
                <span className="text-slate-500 uppercase text-[10px] block">Granule / Scenario</span>
                <span className="text-slate-200">{activeInvestigation.scenario_key}</span>
              </div>
              <div className="h-6 w-px bg-slate-800 hidden sm:block" />
              <div>
                <span className="text-slate-500 uppercase text-[10px] block">Status</span>
                <span className="text-emerald-400 font-bold px-1.5 py-0.5 rounded bg-emerald-950 border border-emerald-800/80 text-[10px]">
                  {activeInvestigation.status}
                </span>
              </div>
              <div className="h-6 w-px bg-slate-800 hidden sm:block" />
              <div>
                <span className="text-slate-500 uppercase text-[10px] block">Latency</span>
                <span className="text-slate-200">
                  {activeInvestigation.execution_time_ms ? `${activeInvestigation.execution_time_ms.toFixed(0)} ms` : 'N/A'}
                </span>
              </div>
            </div>

            {/* Target & Spill Count Metrics */}
            <div className="flex items-center gap-3 flex-wrap">
              <div className="flex items-center gap-2 bg-slate-950 px-3 py-1.5 rounded border border-slate-800">
                <span className="text-purple-400">🛢️ Slicks:</span>
                <span className="font-bold text-slate-100">
                  {activeInvestigation.summary.spills_count} ({activeInvestigation.summary.total_spill_area_km2?.toFixed(2) ?? '0.00'} km²)
                </span>
              </div>
              <div className="flex items-center gap-2 bg-slate-950 px-3 py-1.5 rounded border border-slate-800">
                <span className="text-cyan-400">🚢 Targets:</span>
                <span className="font-bold text-slate-100">{activeInvestigation.summary.vessels_count}</span>
              </div>
              <div className="flex items-center gap-2 bg-slate-950 px-3 py-1.5 rounded border border-red-900/60 bg-red-950/20">
                <span className="text-red-400 font-bold">⚠️ Dark Vessels:</span>
                <span className="font-bold text-red-300">{activeInvestigation.summary.dark_vessels_count}</span>
              </div>
              {activeInvestigation.summary.top_candidate && (
                <div className="flex items-center gap-2 bg-amber-950/30 px-3 py-1.5 rounded border border-amber-800/60 text-amber-300">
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
          <div className="p-4 bg-sky-950/30 border border-sky-800/60 text-sky-400 text-xs rounded-lg font-mono flex items-center gap-3">
            <span className="w-3 h-3 rounded-full bg-sky-400 animate-ping" />
            <span>Streaming investigation bundle, GeoJSON layers, and false-color radar imagery...</span>
          </div>
        )}
        {invError && (
          <div className="p-4 bg-red-950/40 border border-red-800 text-red-300 text-xs rounded-lg font-mono flex items-center gap-3">
            <span>⚠️</span>
            <span>{invError}</span>
          </div>
        )}

        {/* Plan 07-01 Workstation Scaffold (Foundation for Plans 07-02 & 07-03) */}
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 flex-1">
          {/* Tactical Map Area (Dominant 2 columns) */}
          <div className="lg:col-span-2 bg-slate-900 border border-slate-800 rounded-xl p-6 flex flex-col justify-between shadow-xl min-h-[500px]">
            <div className="flex justify-between items-start border-b border-slate-800 pb-3">
              <div>
                <h3 className="text-sm font-bold tracking-wide uppercase text-sky-400 flex items-center gap-2 font-mono">
                  <span>🗺️</span> Tactical Geospatial Radar Viewport
                </h3>
                <p className="text-xs text-slate-400 mt-0.5">
                  Phase 7 Canvas Engine (Plan 07-02) • SAR Image Overlay & GeoJSON Layer Rendering
                </p>
              </div>
              {activeScene && (
                <div className="text-right font-mono text-[11px] text-slate-400">
                  <div>Sea State: <span className="text-slate-200 capitalize">{activeScene.sea_state}</span></div>
                  <div>Resolution: <span className="text-slate-200">{activeScene.pixel_spacing_m}m / px</span></div>
                </div>
              )}
            </div>

            {/* Viewport Center Demonstration Display */}
            <div className="my-auto py-8 flex flex-col items-center justify-center text-center space-y-4">
              <div className="w-20 h-20 rounded-full border-2 border-sky-500/40 flex items-center justify-center bg-sky-950/30 relative">
                <span className="text-3xl">📡</span>
                <span className="absolute -top-1 -right-1 w-3 h-3 bg-emerald-400 rounded-full animate-ping" />
              </div>

              <div className="max-w-md font-mono text-xs text-slate-300 space-y-1.5">
                <div className="text-slate-100 font-bold text-sm">
                  {activeScene?.name || activeSceneKey}
                </div>
                {activeScene?.bbox && (
                  <div className="text-[11px] text-slate-400">
                    Bounds: [{activeScene.bbox.min_lat.toFixed(3)}°N, {activeScene.bbox.min_lon.toFixed(3)}°E] to [
                    {activeScene.bbox.max_lat.toFixed(3)}°N, {activeScene.bbox.max_lon.toFixed(3)}°E]
                  </div>
                )}
                <div className="text-[11px] text-slate-400">
                  Ready Layers ({activeInvestigation?.available_layers.length ?? 0}):{' '}
                  <span className="text-sky-300">
                    {activeInvestigation?.available_layers.join(', ') || 'Pending'}
                  </span>
                </div>
              </div>

              <div className="p-3 bg-slate-950 rounded-lg border border-slate-800 text-[11px] text-slate-400 max-w-lg font-mono">
                💡 <strong className="text-slate-200">Plan 07-01 Shell Active:</strong> Real investigation manifests are connected to backend APIs. Plan 07-02 will mount the interactive GPU canvas, time-scrubber, and vector overlays in this viewport.
              </div>
            </div>

            {/* Bottom Scrubber Bar Scaffold */}
            <div className="border-t border-slate-800 pt-3 flex justify-between items-center text-xs font-mono text-slate-500">
              <div className="flex items-center gap-2">
                <span>⏱️ Simulation Horizon:</span>
                <span className="text-slate-300">-4.0h to +12.0h</span>
              </div>
              <div className="text-slate-400 text-[11px]">
                Time-Scrubber Active in Plan 07-02
              </div>
            </div>
          </div>

          {/* Intelligence & Attribution Drawer (1 column) */}
          <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 flex flex-col shadow-xl font-mono text-xs space-y-4">
            <div className="border-b border-slate-800 pb-3">
              <h3 className="text-sm font-bold tracking-wide uppercase text-sky-400 flex items-center gap-2">
                <span>🎯</span> Intelligence & Attribution Drawer
              </h3>
              <p className="text-[11px] text-slate-400 mt-0.5">
                Target Prioritization & Forensic Telemetry (Plan 07-03)
              </p>
            </div>

            {/* Top Suspect Card Preview */}
            {activeInvestigation?.summary.top_candidate ? (
              <div className="bg-slate-950 p-4 rounded-lg border border-amber-800/60 space-y-2">
                <div className="flex justify-between items-start">
                  <span className="text-[10px] text-amber-400 font-bold uppercase tracking-wider">
                    Highest Attribution Priority
                  </span>
                  <span className="px-1.5 py-0.5 rounded text-[10px] bg-amber-950 text-amber-300 border border-amber-800">
                    {activeInvestigation.summary.top_candidate.compatibility_tier || 'COMPATIBLE'}
                  </span>
                </div>
                <div className="text-slate-100 font-bold text-sm">
                  {activeInvestigation.summary.top_candidate.vessel_name || 'UNKNOWN VESSEL'}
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
                No polluter candidates detected in current scenario
              </div>
            )}

            {/* Investigation Detail Breakdown */}
            <div className="flex-1 bg-slate-950 p-3 rounded-lg border border-slate-800 space-y-2 overflow-y-auto max-h-[360px]">
              <div className="text-slate-400 text-[11px] font-semibold uppercase tracking-wider border-b border-slate-800 pb-1">
                Investigation Parameters
              </div>
              {activeInvestigation?.pdf_ready_data.forcing_parameters ? (
                <div className="space-y-1.5 text-[11px] text-slate-400">
                  <div className="flex justify-between">
                    <span>Wind Speed:</span>
                    <span className="text-slate-200">
                      {activeInvestigation.pdf_ready_data.forcing_parameters.wind_speed_mps} m/s
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span>Wind Direction:</span>
                    <span className="text-slate-200">
                      {activeInvestigation.pdf_ready_data.forcing_parameters.wind_direction_from_deg}°
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span>Current Source:</span>
                    <span className="text-slate-200 truncate max-w-[160px]">
                      {activeInvestigation.pdf_ready_data.forcing_parameters.current_data_source}
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span>Origin Lookback:</span>
                    <span className="text-amber-400 font-bold">
                      -{activeInvestigation.pdf_ready_data.forcing_parameters.lookback_hours} hours
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span>Slick Forecast:</span>
                    <span className="text-cyan-400 font-bold">
                      +{activeInvestigation.pdf_ready_data.forcing_parameters.forecast_hours} hours
                    </span>
                  </div>
                </div>
              ) : (
                <div className="text-slate-500 text-[11px]">Loading parameters...</div>
              )}

              <div className="pt-2 border-t border-slate-800">
                <div className="text-slate-400 text-[11px] font-semibold uppercase tracking-wider mb-1">
                  Correlated Vessels ({activeInvestigation?.pdf_ready_data.correlation_table?.length ?? 0})
                </div>
                <div className="space-y-1">
                  {activeInvestigation?.pdf_ready_data.correlation_table?.slice(0, 5).map((v) => (
                    <div key={v.vessel_id} className="flex justify-between items-center py-0.5 text-[10px]">
                      <span className="text-slate-300 truncate max-w-[140px]">{v.vessel_name}</span>
                      <span
                        className={`px-1 rounded ${
                          v.classification === 'DARK_VESSEL' || v.classification === 'UNMATCHED_SAR_TARGET'
                            ? 'text-red-400 bg-red-950/60'
                            : 'text-emerald-400 bg-emerald-950/60'
                        }`}
                      >
                        {v.classification}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            </div>

            {/* Quick Actions */}
            <div className="pt-2 border-t border-slate-800">
              <button
                onClick={() => setIsRunnerOpen(true)}
                className="w-full py-2 bg-slate-800 hover:bg-slate-700 text-sky-400 rounded font-semibold transition-colors flex items-center justify-center gap-1.5 cursor-pointer"
              >
                <span>⚙️</span> Configure & Run New Case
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
