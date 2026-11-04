import React, { useState } from 'react'
import { runInvestigation } from '../services/api'
import {
  InvestigationCreateRequest,
  InvestigationDetailResponse,
  SceneSummary,
} from '../types'

interface InvestigationRunnerModalProps {
  isOpen: boolean
  onClose: () => void
  scenes: SceneSummary[]
  activeSceneKey: string
  onInvestigationCreated: (inv: InvestigationDetailResponse) => void
}

const EXECUTION_STAGES = [
  'Ingesting SAR Granule & Calibrating Backscatter...',
  'Executing CFAR Vessel Target & Oil Spill Segmentation...',
  'Correlating AIS Telemetry & Identifying Dark Targets...',
  'Simulating Lagrangian Drift & Evaluating Polluters...',
  'Atomically Persisting Manifest & GeoJSON Layers...',
]

export const InvestigationRunnerModal: React.FC<InvestigationRunnerModalProps> = ({
  isOpen,
  onClose,
  scenes,
  activeSceneKey,
  onInvestigationCreated,
}) => {
  const [selectedSceneKey, setSelectedSceneKey] = useState<string>(activeSceneKey || 'strait_of_malacca_spill')
  const [title, setTitle] = useState<string>('')
  const [customId, setCustomId] = useState<string>('')
  const [windSpeed, setWindSpeed] = useState<number>(5.0)
  const [windDir, setWindDir] = useState<number>(240.0)
  const [lookbackHours, setLookbackHours] = useState<number>(4.0)
  const [forecastHours, setForecastHours] = useState<number>(12.0)
  const [overwrite, setOverwrite] = useState<boolean>(true)

  const [isRunning, setIsRunning] = useState<boolean>(false)
  const [stageIdx, setStageIdx] = useState<number>(0)
  const [error, setError] = useState<string | null>(null)

  if (!isOpen) return null

  const selectedScene = scenes.find((s) => s.scenario_key === selectedSceneKey)

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setIsRunning(true)
    setError(null)
    setStageIdx(0)

    // Stage progression animation interval while backend computes (~1.5s total)
    const stageInterval = setInterval(() => {
      setStageIdx((prev) => (prev < EXECUTION_STAGES.length - 1 ? prev + 1 : prev))
    }, 350)

    try {
      const payload: InvestigationCreateRequest = {
        scene_id: selectedSceneKey,
        title: title.trim() || undefined,
        investigation_id: customId.trim() || undefined,
        wind_speed_mps: Number(windSpeed),
        wind_dir_deg: Number(windDir),
        lookback_hours: Number(lookbackHours),
        forecast_hours: Number(forecastHours),
        overwrite,
      }

      const result = await runInvestigation(payload)
      clearInterval(stageInterval)
      onInvestigationCreated(result)
      onClose()
    } catch (err: unknown) {
      clearInterval(stageInterval)
      setError(err instanceof Error ? err.message : 'Investigation execution failed.')
    } finally {
      setIsRunning(false)
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-sm">
      <div className="relative w-full max-w-2xl bg-slate-900 border border-slate-700/80 rounded-xl shadow-2xl p-6 text-slate-200">
        {/* Header */}
        <div className="flex justify-between items-start border-b border-slate-800 pb-4 mb-5">
          <div>
            <h2 className="text-lg font-bold text-sky-400 flex items-center gap-2">
              <span>🚀</span> Dispatch Unified Surveillance Investigation
            </h2>
            <p className="text-slate-400 text-xs mt-1">
              Trigger end-to-end SAR detection, AIS transponder correlation, and hydrodynamic drift simulation.
            </p>
          </div>
          <button
            onClick={onClose}
            disabled={isRunning}
            className="text-slate-500 hover:text-slate-300 transition-colors text-lg px-2 py-1 rounded cursor-pointer disabled:opacity-30"
          >
            ✕
          </button>
        </div>

        {/* Error Alert */}
        {error && (
          <div className="mb-4 p-3 bg-red-950/60 border border-red-800 text-red-300 text-xs rounded-md flex items-start gap-2">
            <span className="text-sm">⚠️</span>
            <div className="flex-1 font-mono">{error}</div>
          </div>
        )}

        {/* Running Execution Overlay */}
        {isRunning ? (
          <div className="py-12 flex flex-col items-center justify-center text-center space-y-4 font-mono">
            <div className="relative w-16 h-16">
              <div className="absolute inset-0 rounded-full border-4 border-sky-500/20 border-t-sky-400 animate-spin" />
              <div className="absolute inset-2 rounded-full border-2 border-emerald-500/20 border-b-emerald-400 animate-spin" style={{ animationDirection: 'reverse' }} />
            </div>
            <div>
              <div className="text-sky-400 text-sm font-semibold tracking-wider uppercase">
                {EXECUTION_STAGES[stageIdx]}
              </div>
              <div className="text-slate-500 text-xs mt-1">
                Stage {stageIdx + 1} of {EXECUTION_STAGES.length} • Multi-Engine Pipeline
              </div>
            </div>
            <div className="w-64 bg-slate-800 rounded-full h-1.5 overflow-hidden">
              <div
                className="bg-gradient-to-r from-sky-400 to-emerald-400 h-full transition-all duration-300"
                style={{ width: `${((stageIdx + 1) / EXECUTION_STAGES.length) * 100}%` }}
              />
            </div>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-4 text-xs font-mono">
            {/* Scenario Selection */}
            <div>
              <label className="block text-slate-300 font-semibold mb-1">
                SAR Surveillance Scenario <span className="text-sky-400">*</span>
              </label>
              <select
                value={selectedSceneKey}
                onChange={(e) => setSelectedSceneKey(e.target.value)}
                className="w-full bg-slate-950 border border-slate-700 rounded px-3 py-2 text-slate-100 focus:outline-none focus:border-sky-500"
              >
                {scenes.map((s) => (
                  <option key={s.scenario_key} value={s.scenario_key}>
                    {s.name} ({s.scenario_key}) — Sea State: {s.sea_state}
                  </option>
                ))}
              </select>
              {selectedScene && (
                <div className="mt-1 text-[11px] text-slate-400 flex gap-4">
                  <span>Center: {selectedScene.center_lat.toFixed(4)}°N, {selectedScene.center_lon.toFixed(4)}°E</span>
                  <span>Grid: {selectedScene.dimensions.join('×')} px</span>
                  <span>Coastline: {selectedScene.has_land ? 'Yes (Masked)' : 'Open Marine'}</span>
                </div>
              )}
            </div>

            {/* Custom Investigation Title & ID */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label className="block text-slate-300 mb-1">Investigation Title (Optional)</label>
                <input
                  type="text"
                  placeholder="e.g. Malacca Tanker Discharge Op"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  className="w-full bg-slate-950 border border-slate-700 rounded px-3 py-1.5 text-slate-100 focus:outline-none focus:border-sky-500"
                />
              </div>
              <div>
                <label className="block text-slate-300 mb-1">Custom Case ID (Optional)</label>
                <input
                  type="text"
                  placeholder="Auto-generated if empty"
                  value={customId}
                  onChange={(e) => setCustomId(e.target.value)}
                  className="w-full bg-slate-950 border border-slate-700 rounded px-3 py-1.5 text-slate-100 focus:outline-none focus:border-sky-500"
                />
              </div>
            </div>

            {/* Environmental Forcing: Wind Parameters */}
            <div className="p-3 bg-slate-950/80 rounded-lg border border-slate-800 space-y-3">
              <div className="text-slate-300 font-semibold flex items-center justify-between">
                <span>🌬️ Environmental Forcing (CMEMS & Wind Leeway)</span>
                <span className="text-[10px] text-slate-500 uppercase">Atmospheric 10m Vector</span>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div>
                  <div className="flex justify-between text-slate-400 mb-1">
                    <span>Wind Speed:</span>
                    <span className="text-sky-400 font-bold">{windSpeed.toFixed(1)} m/s ({(windSpeed * 1.94384).toFixed(1)} kts)</span>
                  </div>
                  <input
                    type="range"
                    min="0"
                    max="25"
                    step="0.5"
                    value={windSpeed}
                    onChange={(e) => setWindSpeed(parseFloat(e.target.value))}
                    className="w-full accent-sky-400"
                  />
                </div>
                <div>
                  <div className="flex justify-between text-slate-400 mb-1">
                    <span>Wind Direction (From):</span>
                    <span className="text-sky-400 font-bold">{windDir.toFixed(0)}° (Origin)</span>
                  </div>
                  <input
                    type="range"
                    min="0"
                    max="360"
                    step="5"
                    value={windDir}
                    onChange={(e) => setWindDir(parseFloat(e.target.value))}
                    className="w-full accent-sky-400"
                  />
                </div>
              </div>
            </div>

            {/* Drift Simulation Durations */}
            <div className="p-3 bg-slate-950/80 rounded-lg border border-slate-800 space-y-3">
              <div className="text-slate-300 font-semibold flex items-center justify-between">
                <span>🌊 Lagrangian Drift Time Horizons</span>
                <span className="text-[10px] text-slate-500 uppercase">Advection Durations</span>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div>
                  <div className="flex justify-between text-slate-400 mb-1">
                    <span>Backward Origin Lookback:</span>
                    <span className="text-amber-400 font-bold">-{lookbackHours.toFixed(1)} hours</span>
                  </div>
                  <input
                    type="range"
                    min="0.5"
                    max="24"
                    step="0.5"
                    value={lookbackHours}
                    onChange={(e) => setLookbackHours(parseFloat(e.target.value))}
                    className="w-full accent-amber-400"
                  />
                  <span className="text-[10px] text-slate-500">Reverse-time deterministic advection</span>
                </div>
                <div>
                  <div className="flex justify-between text-slate-400 mb-1">
                    <span>Forward Spread Forecast:</span>
                    <span className="text-cyan-400 font-bold">+{forecastHours.toFixed(1)} hours</span>
                  </div>
                  <input
                    type="range"
                    min="1"
                    max="48"
                    step="1"
                    value={forecastHours}
                    onChange={(e) => setForecastHours(parseFloat(e.target.value))}
                    className="w-full accent-cyan-400"
                  />
                  <span className="text-[10px] text-slate-500">Forward Euler/RK2 advection with leeway</span>
                </div>
              </div>
            </div>

            {/* Overwrite Toggle */}
            <div className="flex items-center gap-2 pt-1 text-slate-400">
              <input
                type="checkbox"
                id="overwriteCheck"
                checked={overwrite}
                onChange={(e) => setOverwrite(e.target.checked)}
                className="rounded bg-slate-950 border-slate-700 text-sky-500 focus:ring-0"
              />
              <label htmlFor="overwriteCheck" className="cursor-pointer text-[11px]">
                Allow overwrite if investigation ID exists
              </label>
            </div>

            {/* Actions */}
            <div className="border-t border-slate-800 pt-4 flex justify-end gap-3">
              <button
                type="button"
                onClick={onClose}
                className="px-4 py-2 rounded bg-slate-800 hover:bg-slate-700 text-slate-300 font-medium transition-colors cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="submit"
                className="px-5 py-2 rounded bg-sky-600 hover:bg-sky-500 text-slate-950 font-bold transition-colors shadow-lg shadow-sky-900/30 cursor-pointer flex items-center gap-2"
              >
                <span>⚡</span> Run Full Investigation
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  )
}
