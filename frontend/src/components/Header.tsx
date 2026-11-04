import React from 'react'
import {
  HealthResponse,
  InvestigationSummaryItem,
  SceneSummary,
} from '../types'
import { SystemStatusBadge } from './SystemStatusBadge'

interface HeaderProps {
  health: HealthResponse | null
  healthLoading: boolean
  healthError: string | null
  onRefreshHealth: () => void

  scenes: SceneSummary[]
  activeSceneKey: string
  onSelectScene: (sceneKey: string) => void

  investigations: InvestigationSummaryItem[]
  activeInvestigationId: string | null
  onSelectInvestigation: (invId: string) => void

  onOpenRunnerModal: () => void
  onOpenDossier: () => void
}

export const Header: React.FC<HeaderProps> = ({
  health,
  healthLoading,
  healthError,
  onRefreshHealth,
  scenes,
  activeSceneKey,
  onSelectScene,
  investigations,
  activeInvestigationId,
  onSelectInvestigation,
  onOpenRunnerModal,
  onOpenDossier,
}) => {
  return (
    <header className="bg-slate-950/95 border-b border-slate-800/80 px-4 py-3 sticky top-0 z-30 backdrop-blur-md">
      <div className="max-w-[1920px] mx-auto flex flex-wrap items-center justify-between gap-4">
        {/* Brand & Provenance */}
        <div className="flex items-center gap-3">
          <div className="flex items-center justify-center w-10 h-10 rounded-lg bg-sky-950/80 border border-sky-800/60 text-xl shadow-inner">
            🛰️
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-base font-extrabold tracking-tight text-slate-100 flex items-center gap-2">
                <span className="text-sky-400">SENTINEL EYE</span>
                <span className="text-slate-500 font-mono text-xs font-normal">| P-Senti v1.0</span>
              </h1>
              <span
                className="px-2 py-0.5 rounded text-[10px] font-mono font-bold uppercase bg-amber-950/80 text-amber-400 border border-amber-800/80 tracking-wider"
                title="Academic prototype demonstration using synthetic Sentinel-1 SAR and AIS simulation data"
              >
                PROTOTYPE SIMULATION
              </span>
            </div>
            <p className="text-slate-400 text-xs hidden sm:block">
              Maritime Domain Awareness • Radar Dark Vessel Detection • Lagrangian Drift Attribution
            </p>
          </div>
        </div>

        {/* Operational Selectors & Actions */}
        <div className="flex flex-wrap items-center gap-3 font-mono text-xs">
          {/* Scenario Selector */}
          <div className="flex items-center gap-1.5 bg-slate-900 border border-slate-800 rounded px-2.5 py-1">
            <span className="text-slate-400 text-[11px] uppercase">Scene:</span>
            <select
              value={activeSceneKey}
              onChange={(e) => onSelectScene(e.target.value)}
              className="bg-transparent text-slate-100 font-semibold focus:outline-none cursor-pointer"
            >
              {scenes.length === 0 ? (
                <option value="">Loading scenarios...</option>
              ) : (
                scenes.map((s) => (
                  <option key={s.scenario_key} value={s.scenario_key} className="bg-slate-900 text-slate-100">
                    {s.name}
                  </option>
                ))
              )}
            </select>
          </div>

          {/* Investigation Selector */}
          <div className="flex items-center gap-1.5 bg-slate-900 border border-slate-800 rounded px-2.5 py-1">
            <span className="text-slate-400 text-[11px] uppercase">Case:</span>
            <select
              value={activeInvestigationId || ''}
              onChange={(e) => onSelectInvestigation(e.target.value)}
              className="bg-transparent text-slate-100 font-semibold focus:outline-none cursor-pointer max-w-[200px] truncate"
            >
              {investigations.length === 0 ? (
                <option value="">No investigations</option>
              ) : (
                investigations.map((inv) => (
                  <option key={inv.id} value={inv.id} className="bg-slate-900 text-slate-100">
                    {inv.title || inv.id} ({inv.status})
                  </option>
                ))
              )}
            </select>
          </div>

          {/* Evidence Dossier Action */}
          <button
            onClick={onOpenDossier}
            className="px-2.5 py-1.5 rounded bg-slate-800 hover:bg-slate-700 text-sky-300 font-semibold border border-slate-700 transition-all flex items-center gap-1.5 cursor-pointer text-xs"
            title="Open Phase 8 PDF evidence dossier preview"
          >
            <span>📋</span>
            <span>Dossier</span>
          </button>

          {/* Run Investigation Action */}
          <button
            onClick={onOpenRunnerModal}
            className="px-3 py-1.5 rounded bg-sky-600 hover:bg-sky-500 text-slate-950 font-bold transition-all shadow-md shadow-sky-950 flex items-center gap-1.5 cursor-pointer"
          >
            <span>⚡</span>
            <span>+ Run Investigation</span>
          </button>

          {/* Dynamic System Health Telemetry Badge */}
          <SystemStatusBadge
            health={health}
            loading={healthLoading}
            error={healthError}
            onRefresh={onRefreshHealth}
          />
        </div>
      </div>
    </header>
  )
}
