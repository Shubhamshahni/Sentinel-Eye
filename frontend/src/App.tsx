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
    <div style={{ padding: '2rem', maxWidth: '1200px', margin: '0 auto', width: '100%' }}>
      {/* Header */}
      <header
        style={{
          borderBottom: '1px solid #1e293b',
          paddingBottom: '1.5rem',
          marginBottom: '2rem',
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          flexWrap: 'wrap',
          gap: '1rem',
        }}
      >
        <div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
            <span style={{ fontSize: '2rem' }}>🛰️</span>
            <div>
              <h1 style={{ fontSize: '1.75rem', fontWeight: 700, letterSpacing: '-0.025em', color: '#38bdf8' }}>
                P-Senti | Sentinel Eye v1.0
              </h1>
              <p style={{ color: '#94a3b8', fontSize: '0.875rem' }}>
                Maritime Surveillance, Oil Spill Detection & Ocean Current Drift Intelligence
              </p>
            </div>
          </div>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: '1rem' }}>
          <div
            style={{
              padding: '0.4rem 0.8rem',
              borderRadius: '9999px',
              fontSize: '0.875rem',
              fontWeight: 600,
              display: 'flex',
              alignItems: 'center',
              gap: '0.5rem',
              backgroundColor: loading
                ? '#1e293b'
                : error
                ? '#450a0a'
                : '#064e3b',
              color: loading
                ? '#94a3b8'
                : error
                ? '#f87171'
                : '#34d399',
              border: `1px solid ${
                loading ? '#334155' : error ? '#991b1b' : '#059669'
              }`,
            }}
          >
            <span
              style={{
                width: '8px',
                height: '8px',
                borderRadius: '50%',
                backgroundColor: loading
                  ? '#94a3b8'
                  : error
                  ? '#f87171'
                  : '#34d399',
              }}
            />
            {loading ? 'Checking Backend...' : error ? 'Backend Offline' : 'Backend Healthy'}
          </div>

          <button
            onClick={fetchHealth}
            style={{
              background: '#1e293b',
              color: '#f8fafc',
              border: '1px solid #334155',
              padding: '0.45rem 0.9rem',
              borderRadius: '6px',
              cursor: 'pointer',
              fontSize: '0.875rem',
              fontWeight: 500,
            }}
          >
            Refresh Status
          </button>
        </div>
      </header>

      {/* Main Grid */}
      <main style={{ display: 'grid', gap: '1.5rem', gridTemplateColumns: 'repeat(auto-fit, minmax(320px, 1fr))' }}>
        {/* System Status Card */}
        <div
          style={{
            background: '#0f172a',
            border: '1px solid #1e293b',
            borderRadius: '12px',
            padding: '1.5rem',
          }}
        >
          <h2 style={{ fontSize: '1.125rem', fontWeight: 600, marginBottom: '1rem', color: '#f1f5f9' }}>
            Core Service Status
          </h2>
          {health ? (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem', fontSize: '0.875rem' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', borderBottom: '1px solid #1e293b', paddingBottom: '0.4rem' }}>
                <span style={{ color: '#94a3b8' }}>API Status:</span>
                <span style={{ color: '#34d399', fontWeight: 600 }}>{health.status.toUpperCase()}</span>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between', borderBottom: '1px solid #1e293b', paddingBottom: '0.4rem' }}>
                <span style={{ color: '#94a3b8' }}>API Version:</span>
                <span style={{ color: '#f8fafc' }}>{health.version}</span>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between', borderBottom: '1px solid #1e293b', paddingBottom: '0.4rem' }}>
                <span style={{ color: '#94a3b8' }}>Environment:</span>
                <span style={{ color: '#f8fafc' }}>{health.environment}</span>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                <span style={{ color: '#94a3b8' }}>Server Timestamp:</span>
                <span style={{ color: '#cbd5e1', fontSize: '0.75rem' }}>{health.timestamp}</span>
              </div>
            </div>
          ) : error ? (
            <div style={{ color: '#f87171', fontSize: '0.875rem', background: '#450a0a40', padding: '0.75rem', borderRadius: '6px' }}>
              ⚠️ {error}
            </div>
          ) : (
            <p style={{ color: '#94a3b8', fontSize: '0.875rem' }}>Connecting to API...</p>
          )}
        </div>

        {/* Engine Modules Card */}
        <div
          style={{
            background: '#0f172a',
            border: '1px solid #1e293b',
            borderRadius: '12px',
            padding: '1.5rem',
          }}
        >
          <h2 style={{ fontSize: '1.125rem', fontWeight: 600, marginBottom: '1rem', color: '#f1f5f9' }}>
            Domain Engine Readiness
          </h2>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem', fontSize: '0.875rem' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderBottom: '1px solid #1e293b', paddingBottom: '0.5rem' }}>
              <span>📡 Sentinel-1 SAR Engine</span>
              <span style={{ padding: '0.2rem 0.5rem', background: '#0284c720', color: '#38bdf8', borderRadius: '4px', fontSize: '0.75rem', fontWeight: 600 }}>
                {health?.modules.sar_engine.toUpperCase() ?? 'STANDBY'}
              </span>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderBottom: '1px solid #1e293b', paddingBottom: '0.5rem' }}>
              <span>🚢 AIS Tracking & Dark Vessel</span>
              <span style={{ padding: '0.2rem 0.5rem', background: '#0284c720', color: '#38bdf8', borderRadius: '4px', fontSize: '0.75rem', fontWeight: 600 }}>
                {health?.modules.ais_engine.toUpperCase() ?? 'STANDBY'}
              </span>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <span>🌊 CMEMS Drift Simulation</span>
              <span style={{ padding: '0.2rem 0.5rem', background: '#0284c720', color: '#38bdf8', borderRadius: '4px', fontSize: '0.75rem', fontWeight: 600 }}>
                {health?.modules.cmems_engine.toUpperCase() ?? 'STANDBY'}
              </span>
            </div>
          </div>
        </div>

        {/* Phase Progress Card */}
        <div
          style={{
            background: '#0f172a',
            border: '1px solid #1e293b',
            borderRadius: '12px',
            padding: '1.5rem',
          }}
        >
          <h2 style={{ fontSize: '1.125rem', fontWeight: 600, marginBottom: '1rem', color: '#f1f5f9' }}>
            Active Phase: Phase 1
          </h2>
          <p style={{ color: '#94a3b8', fontSize: '0.875rem', marginBottom: '1rem' }}>
            Project Scaffolding, Environment & Ingestion Foundation
          </p>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '0.4rem', fontSize: '0.8rem' }}>
            <div style={{ color: '#34d399' }}>✓ Plan 01-01: Scaffolding, Backend & Frontend Shell</div>
            <div style={{ color: '#64748b' }}>○ Plan 01-02: Data Contracts & Ingestion Modules (Queued)</div>
            <div style={{ color: '#64748b' }}>○ Plan 01-03: Sample Fixtures & Ingestion Test Suite (Queued)</div>
          </div>
        </div>
      </main>
    </div>
  )
}

export default App
