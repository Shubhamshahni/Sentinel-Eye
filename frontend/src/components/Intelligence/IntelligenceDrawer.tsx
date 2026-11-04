import React, { useState } from 'react'
import {
  GeoJsonFeatureCollection,
  InvestigationDetailResponse,
} from '../../types'
import { SpillAnalyticsCard } from './SpillAnalyticsCard'
import { TopCandidateCard } from './TopCandidateCard'
import { VesselDetailInspector } from './VesselDetailInspector'
import { VesselRankingTable } from './VesselRankingTable'

export type DrawerTab = 'vessels' | 'dynamics' | 'telemetry'

interface IntelligenceDrawerProps {
  investigation: InvestigationDetailResponse | null
  spillsGeoJson: GeoJsonFeatureCollection | null
  selectedVesselId: string | null
  onSelectVessel: (vesselId: string | null) => void
  onOpenDossier: () => void
}

export const IntelligenceDrawer: React.FC<IntelligenceDrawerProps> = ({
  investigation,
  spillsGeoJson,
  selectedVesselId,
  onSelectVessel,
  onOpenDossier,
}) => {
  const [activeTab, setActiveTab] = useState<DrawerTab>('vessels')

  if (!investigation) {
    return (
      <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 flex flex-col items-center justify-center text-center font-mono text-xs text-slate-500 min-h-[400px]">
        <span>📡 Waiting for active investigation data...</span>
      </div>
    )
  }

  const { pdf_ready_data, summary } = investigation
  const correlationTable = pdf_ready_data.correlation_table || []
  const compatibilityTable = pdf_ready_data.compatibility_table || []
  const topCandidate = summary.top_candidate || pdf_ready_data.top_candidate || null

  const topCompatRecord = compatibilityTable.find(
    (c) => c.vessel_id === topCandidate?.vessel_id
  )

  const selectedCorr = selectedVesselId
    ? correlationTable.find((c) => c.vessel_id === selectedVesselId)
    : null
  const selectedCompat = selectedVesselId
    ? compatibilityTable.find((c) => c.vessel_id === selectedVesselId)
    : null

  return (
    <div className="bg-slate-900 border border-slate-800 rounded-xl p-4 flex flex-col shadow-2xl font-mono text-xs space-y-3.5 h-full">
      {/* Drawer Header & Tabs */}
      <div className="border-b border-slate-800 pb-2.5 space-y-2">
        <div className="flex justify-between items-center">
          <h3 className="text-sm font-bold tracking-wide uppercase text-sky-400 flex items-center gap-2">
            <span>🎯</span> Intelligence & Attribution
          </h3>
          <button
            type="button"
            onClick={onOpenDossier}
            className="px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 text-sky-300 font-semibold text-[11px] border border-sky-800/60 transition-colors cursor-pointer flex items-center gap-1 shadow"
            title="Open Phase 8 PDF evidence dossier preview"
          >
            <span>📋</span> Evidence Dossier
          </button>
        </div>

        {/* Tab Buttons */}
        <div className="flex gap-1 bg-slate-950 p-1 rounded-lg border border-slate-800 text-[11px]">
          <button
            type="button"
            onClick={() => {
              setActiveTab('vessels')
            }}
            className={`flex-1 py-1 px-1 rounded cursor-pointer transition-colors text-center ${
              activeTab === 'vessels'
                ? 'bg-sky-600 text-slate-950 font-bold'
                : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            Vessels & Attribution
          </button>
          <button
            type="button"
            onClick={() => setActiveTab('dynamics')}
            className={`flex-1 py-1 px-1 rounded cursor-pointer transition-colors text-center ${
              activeTab === 'dynamics'
                ? 'bg-sky-600 text-slate-950 font-bold'
                : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            Slick & Dynamics
          </button>
          <button
            type="button"
            onClick={() => setActiveTab('telemetry')}
            className={`flex-1 py-1 px-1 rounded cursor-pointer transition-colors text-center ${
              activeTab === 'telemetry'
                ? 'bg-sky-600 text-slate-950 font-bold'
                : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            Mission Telemetry
          </button>
        </div>
      </div>

      {/* Drawer Content */}
      <div className="flex-1 overflow-y-auto space-y-3 pr-1">
        {/* Tab 1: Vessels & Attribution */}
        {activeTab === 'vessels' && (
          <div className="space-y-3">
            {selectedVesselId ? (
              <VesselDetailInspector
                vesselId={selectedVesselId}
                correlationRecord={selectedCorr}
                compatibilityRecord={selectedCompat}
                onClose={() => onSelectVessel(null)}
              />
            ) : (
              <>
                <TopCandidateCard
                  topCandidate={topCandidate}
                  compatibilityRecord={topCompatRecord}
                  onSelect={onSelectVessel}
                />
                <VesselRankingTable
                  compatibilityTable={compatibilityTable}
                  correlationTable={correlationTable}
                  selectedVesselId={selectedVesselId}
                  onSelectVessel={onSelectVessel}
                />
              </>
            )}
          </div>
        )}

        {/* Tab 2: Slick & Dynamics */}
        {activeTab === 'dynamics' && (
          <SpillAnalyticsCard
            summary={summary}
            forcingParameters={pdf_ready_data.forcing_parameters}
            spillsGeoJson={spillsGeoJson}
          />
        )}

        {/* Tab 3: Mission Telemetry */}
        {activeTab === 'telemetry' && (
          <div className="space-y-3 font-mono text-xs">
            <div className="bg-slate-950 p-4 rounded-xl border border-slate-800 space-y-2.5">
              <span className="text-[10px] text-sky-400 font-bold uppercase tracking-wider block border-b border-slate-800 pb-1">
                SAR Sensor & Spacecraft Configuration
              </span>
              <div className="space-y-1.5 text-[11px] text-slate-400">
                <div className="flex justify-between">
                  <span>Satellite Constellation:</span>
                  <span className="text-slate-200 font-bold">Sentinel-1 (C-Band SAR)</span>
                </div>
                <div className="flex justify-between">
                  <span>Operational Mode:</span>
                  <span className="text-slate-200 font-bold">IW GRDH (Interferometric Wide)</span>
                </div>
                <div className="flex justify-between">
                  <span>Polarization Channels:</span>
                  <span className="text-slate-200">VV / VH Polarimetric</span>
                </div>
                <div className="flex justify-between">
                  <span>Spatial Resolution:</span>
                  <span className="text-slate-200">{pdf_ready_data.metadata.pixel_spacing_m}m ground range</span>
                </div>
                <div className="flex justify-between">
                  <span>Scene Dimensions:</span>
                  <span className="text-slate-200">
                    {Array.isArray(pdf_ready_data.metadata.dimensions)
                      ? pdf_ready_data.metadata.dimensions.join(' × ')
                      : '512 × 512'} px
                  </span>
                </div>
                <div className="flex justify-between">
                  <span>Acquisition Time (UTC):</span>
                  <span className="text-slate-200">{pdf_ready_data.metadata.acquisition_time}</span>
                </div>
                <div className="flex justify-between">
                  <span>Pipeline Latency:</span>
                  <span className="text-emerald-400 font-bold">
                    {investigation.execution_time_ms.toFixed(1)} ms
                  </span>
                </div>
              </div>
            </div>

            <div className="bg-slate-950 p-4 rounded-xl border border-slate-800 space-y-2">
              <span className="text-[10px] text-sky-400 font-bold uppercase tracking-wider block border-b border-slate-800 pb-1">
                Persisted Investigation Layers ({investigation.available_layers.length})
              </span>
              <div className="flex flex-wrap gap-1.5">
                {investigation.available_layers.map((layer) => (
                  <span
                    key={layer}
                    className="px-2 py-0.5 rounded text-[10px] bg-slate-900 border border-slate-700 text-sky-300 font-mono"
                  >
                    {layer}.geojson
                  </span>
                ))}
              </div>
            </div>
          </div>
        )}
      </div>

      {/* Drawer Footer Disclaimer */}
      <div className="pt-2 border-t border-slate-800 text-[10px] text-slate-500 leading-tight">
        Presumption of innocence preserved. Attribution scores indicate hydrodynamic consistency, not legal proof.
      </div>
    </div>
  )
}
