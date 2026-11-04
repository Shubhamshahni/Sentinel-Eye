import React, { useState } from 'react'
import { HealthResponse } from '../types'

interface SystemStatusBadgeProps {
  health: HealthResponse | null
  loading: boolean
  error: string | null
  onRefresh: () => void
}

export const SystemStatusBadge: React.FC<SystemStatusBadgeProps> = ({
  health,
  loading,
  error,
  onRefresh,
}) => {
  const [showDetails, setShowDetails] = useState(false)

  const isDegraded = health?.status === 'degraded'
  const isHealthy = health?.status === 'healthy' && !error

  return (
    <div className="relative inline-block text-left">
      <button
        onClick={() => setShowDetails(!showDetails)}
        className={`px-3 py-1.5 rounded-md text-xs font-semibold flex items-center gap-2 border transition-all cursor-pointer ${
          loading
            ? 'bg-slate-900 text-slate-400 border-slate-800'
            : error
            ? 'bg-red-950/60 text-red-400 border-red-800/80 hover:bg-red-900/60'
            : isDegraded
            ? 'bg-amber-950/60 text-amber-400 border-amber-800/80 hover:bg-amber-900/60'
            : isHealthy
            ? 'bg-emerald-950/60 text-emerald-300 border-emerald-800/80 hover:bg-emerald-900/60'
            : 'bg-slate-900 text-slate-300 border-slate-800'
        }`}
        title="Click to view domain engine status details"
      >
        <span
          className={`w-2 h-2 rounded-full ${
            loading
              ? 'bg-slate-500 animate-pulse'
              : error
              ? 'bg-red-400'
              : isDegraded
              ? 'bg-amber-400 animate-pulse'
              : 'bg-emerald-400 animate-pulse'
          }`}
        />
        <span className="font-mono uppercase tracking-wider">
          {loading
            ? 'TELEMETRY...'
            : error
            ? 'BACKEND OFFLINE'
            : isDegraded
            ? 'SYSTEM DEGRADED'
            : 'ENGINES READY'}
        </span>
        <span className="text-slate-500 text-[10px]">▼</span>
      </button>

      {/* Floating Tactical Popover */}
      {showDetails && (
        <>
          <div
            className="fixed inset-0 z-40"
            onClick={() => setShowDetails(false)}
          />
          <div className="absolute right-0 mt-2 w-80 bg-slate-900/95 backdrop-blur-md border border-slate-700/80 rounded-lg shadow-2xl p-4 z-50 text-xs font-mono">
            <div className="flex justify-between items-center border-b border-slate-800 pb-2 mb-3">
              <span className="text-slate-200 font-bold uppercase tracking-wide flex items-center gap-1.5">
                <span>🛰️</span> System Diagnostics
              </span>
              <button
                onClick={(e) => {
                  e.stopPropagation()
                  onRefresh()
                }}
                disabled={loading}
                className="text-sky-400 hover:text-sky-300 transition-colors text-[11px] underline cursor-pointer"
              >
                {loading ? 'Probing...' : 'Re-check'}
              </button>
            </div>

            {error ? (
              <div className="text-red-400 bg-red-950/40 p-2.5 rounded border border-red-900/50 mb-2">
                ⚠️ {error}
              </div>
            ) : health ? (
              <div className="space-y-2.5">
                <div className="grid grid-cols-2 gap-1 text-[11px] text-slate-400 border-b border-slate-800 pb-2">
                  <div>Version: <span className="text-slate-200">{health.version}</span></div>
                  <div>Env: <span className="text-slate-200">{health.environment}</span></div>
                  <div className="col-span-2 text-[10px] text-slate-500 truncate">
                    Sync: {health.timestamp}
                  </div>
                </div>

                <div className="space-y-1.5 pt-1">
                  <div className="text-[10px] text-slate-400 uppercase tracking-wider font-semibold">
                    Domain Processing Subsystems
                  </div>

                  <div className="flex justify-between items-center py-1 border-b border-slate-800/60">
                    <span className="text-slate-300">📡 SAR Preprocessing</span>
                    <span
                      className={`px-1.5 py-0.5 rounded text-[10px] uppercase font-bold ${
                        health.modules.sar_engine === 'ready'
                          ? 'bg-emerald-950 text-emerald-400 border border-emerald-800/60'
                          : 'bg-red-950 text-red-400 border border-red-800/60'
                      }`}
                    >
                      {health.modules.sar_engine}
                    </span>
                  </div>

                  <div className="flex justify-between items-center py-1 border-b border-slate-800/60">
                    <span className="text-slate-300">🎯 ML CFAR & Spill Detect</span>
                    <span
                      className={`px-1.5 py-0.5 rounded text-[10px] uppercase font-bold ${
                        health.modules.detection_engine === 'ready'
                          ? 'bg-emerald-950 text-emerald-400 border border-emerald-800/60'
                          : 'bg-red-950 text-red-400 border border-red-800/60'
                      }`}
                    >
                      {health.modules.detection_engine}
                    </span>
                  </div>

                  <div className="flex justify-between items-center py-1 border-b border-slate-800/60">
                    <span className="text-slate-300">🚢 AIS & Dark Vessel Engine</span>
                    <span
                      className={`px-1.5 py-0.5 rounded text-[10px] uppercase font-bold ${
                        health.modules.ais_engine === 'ready'
                          ? 'bg-emerald-950 text-emerald-400 border border-emerald-800/60'
                          : 'bg-red-950 text-red-400 border border-red-800/60'
                      }`}
                    >
                      {health.modules.ais_engine}
                    </span>
                  </div>

                  <div className="flex justify-between items-center py-1 border-b border-slate-800/60">
                    <span className="text-slate-300">🌊 CMEMS Lagrangian Drift</span>
                    <span
                      className={`px-1.5 py-0.5 rounded text-[10px] uppercase font-bold ${
                        health.modules.cmems_engine === 'ready'
                          ? 'bg-emerald-950 text-emerald-400 border border-emerald-800/60'
                          : 'bg-red-950 text-red-400 border border-red-800/60'
                      }`}
                    >
                      {health.modules.cmems_engine}
                    </span>
                  </div>

                  <div className="flex justify-between items-center py-1">
                    <span className="text-slate-300">💾 SQLite & File Bundle</span>
                    <span
                      className={`px-1.5 py-0.5 rounded text-[10px] uppercase font-bold ${
                        health.modules.storage === 'ready'
                          ? 'bg-emerald-950 text-emerald-400 border border-emerald-800/60'
                          : 'bg-red-950 text-red-400 border border-red-800/60'
                      }`}
                    >
                      {health.modules.storage}
                    </span>
                  </div>
                </div>
              </div>
            ) : (
              <div className="text-slate-400 text-xs py-2">Probing backend services...</div>
            )}
          </div>
        </>
      )}
    </div>
  )
}
