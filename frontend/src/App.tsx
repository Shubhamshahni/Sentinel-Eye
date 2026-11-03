import { useEffect, useState } from 'react'

interface HealthState {
  status: string
  version: string
  environment: string
  timestamp: string
  modules: {
    sar_engine: string
    ais_engine: string
    cmems_engine: string
  }
}

export function App() {
  const [health, setHealth] = useState<HealthState | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState<boolean>(true)

  const fetchHealth = async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await fetch('/api/v1/health')
      if (!res.ok) {
        throw new Error(`HTTP error ${res.status}: ${res.statusText}`)
      }
      const data: HealthState = await res.json()
      setHealth(data)
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to connect to backend service')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    fetchHealth()
  }, [])

  return (
    <div className="p-8 max-w-7xl mx-auto w-full">
      {/* Header */}
      <header className="border-b border-slate-800 pb-6 mb-8 flex justify-between items-center flex-wrap gap-4">
        <div>
          <div className="flex items-center gap-3">
            <span className="text-3xl">🛰️</span>
            <div>
              <h1 className="text-2xl font-bold tracking-tight text-sky-400">
                P-Senti | Sentinel Eye v1.0
              </h1>
              <p className="text-slate-400 text-sm">
                Maritime Surveillance, Oil Spill Detection & Ocean Current Drift Intelligence
              </p>
            </div>
          </div>
        </div>

        <div className="flex items-center gap-4">
          <div
            className={`px-3 py-1.5 rounded-full text-sm font-semibold flex items-center gap-2 border ${
              loading
                ? 'bg-slate-800 text-slate-400 border-slate-700'
                : error
                ? 'bg-red-950/60 text-red-400 border-red-800'
                : 'bg-emerald-950/60 text-emerald-400 border-emerald-800'
            }`}
          >
            <span
              className={`w-2 h-2 rounded-full ${
                loading
                  ? 'bg-slate-400'
                  : error
                  ? 'bg-red-400'
                  : 'bg-emerald-400 animate-pulse'
              }`}
            />
            {loading ? 'Checking Backend...' : error ? 'Backend Offline' : 'Backend Healthy'}
          </div>

          <button
            onClick={fetchHealth}
            className="bg-slate-800 hover:bg-slate-700 text-slate-100 border border-slate-700 px-3.5 py-1.5 rounded-md cursor-pointer text-sm font-medium transition-colors"
          >
            Refresh Status
          </button>
        </div>
      </header>

      {/* Main Grid */}
      <main className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
        {/* System Status Card */}
        <div className="bg-slate-900 border border-slate-800 rounded-xl p-6 shadow-sm">
          <h2 className="text-lg font-semibold mb-4 text-slate-100">
            Core Service Status
          </h2>
          {health ? (
            <div className="flex flex-col gap-3 text-sm">
              <div className="flex justify-between items-center border-b border-slate-800 pb-2">
                <span className="text-slate-400">API Status:</span>
                <span className="text-emerald-400 font-semibold">{health.status.toUpperCase()}</span>
              </div>
              <div className="flex justify-between items-center border-b border-slate-800 pb-2">
                <span className="text-slate-400">API Version:</span>
                <span className="text-slate-100">{health.version}</span>
              </div>
              <div className="flex justify-between items-center border-b border-slate-800 pb-2">
                <span className="text-slate-400">Environment:</span>
                <span className="text-slate-100">{health.environment}</span>
              </div>
              <div className="flex justify-between items-center pt-1">
                <span className="text-slate-400">Server Timestamp:</span>
                <span className="text-slate-400 text-xs">{health.timestamp}</span>
              </div>
            </div>
          ) : error ? (
            <div className="text-red-400 text-sm bg-red-950/40 p-3 rounded-md border border-red-900/50">
              ⚠️ {error}
            </div>
          ) : (
            <p className="text-slate-400 text-sm">Connecting to API...</p>
          )}
        </div>

        {/* Engine Modules Card */}
        <div className="bg-slate-900 border border-slate-800 rounded-xl p-6 shadow-sm">
          <h2 className="text-lg font-semibold mb-4 text-slate-100">
            Domain Engine Readiness
          </h2>
          <div className="flex flex-col gap-3 text-sm">
            <div className="flex justify-between items-center border-b border-slate-800 pb-2">
              <span className="text-slate-200">📡 Sentinel-1 SAR Engine</span>
              <span className="px-2 py-0.5 bg-sky-950 text-sky-400 border border-sky-800/50 rounded text-xs font-semibold">
                {health?.modules.sar_engine.toUpperCase() ?? 'STANDBY'}
              </span>
            </div>
            <div className="flex justify-between items-center border-b border-slate-800 pb-2">
              <span className="text-slate-200">🚢 AIS Tracking & Dark Vessel</span>
              <span className="px-2 py-0.5 bg-sky-950 text-sky-400 border border-sky-800/50 rounded text-xs font-semibold">
                {health?.modules.ais_engine.toUpperCase() ?? 'STANDBY'}
              </span>
            </div>
            <div className="flex justify-between items-center pt-1">
              <span className="text-slate-200">🌊 CMEMS Drift Simulation</span>
              <span className="px-2 py-0.5 bg-sky-950 text-sky-400 border border-sky-800/50 rounded text-xs font-semibold">
                {health?.modules.cmems_engine.toUpperCase() ?? 'STANDBY'}
              </span>
            </div>
          </div>
        </div>

        {/* Phase Progress Card */}
        <div className="bg-slate-900 border border-slate-800 rounded-xl p-6 shadow-sm">
          <h2 className="text-lg font-semibold mb-2 text-slate-100">
            Active Phase: Phase 1
          </h2>
          <p className="text-slate-400 text-sm mb-4">
            Project Scaffolding, Environment & Ingestion Foundation
          </p>
          <div className="flex flex-col gap-2 text-xs">
            <div className="text-emerald-400 flex items-center gap-1.5 font-medium">
              <span>✓</span>
              <span>Plan 01-01: Scaffolding, Backend & Frontend Shell</span>
            </div>
            <div className="text-slate-500 flex items-center gap-1.5">
              <span>○</span>
              <span>Plan 01-02: Data Contracts & Ingestion Modules (Queued)</span>
            </div>
            <div className="text-slate-500 flex items-center gap-1.5">
              <span>○</span>
              <span>Plan 01-03: Sample Fixtures & Ingestion Test Suite (Queued)</span>
            </div>
          </div>
        </div>
      </main>
    </div>
  )
}

export default App
