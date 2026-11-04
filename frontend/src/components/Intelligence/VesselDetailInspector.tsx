import React from 'react'
import { CompatibilityRecord, CorrelationRecord } from '../../types'

interface VesselDetailInspectorProps {
  vesselId: string
  correlationRecord?: CorrelationRecord | null
  compatibilityRecord?: CompatibilityRecord | null
  onClose: () => void
}

export const VesselDetailInspector: React.FC<VesselDetailInspectorProps> = ({
  vesselId,
  correlationRecord,
  compatibilityRecord,
  onClose,
}) => {
  const name =
    compatibilityRecord?.vessel_name ||
    correlationRecord?.vessel_name ||
    vesselId
  const mmsi =
    compatibilityRecord?.mmsi ||
    correlationRecord?.mmsi ||
    'NON-REPORTING'
  const isDark =
    correlationRecord?.classification === 'DARK_VESSEL' ||
    correlationRecord?.classification === 'UNMATCHED_SAR_TARGET' ||
    !mmsi ||
    mmsi === 'NON-REPORTING'

  const tier = compatibilityRecord?.compatibility_tier || 'UNKNOWN'

  return (
    <div className="bg-slate-950 p-4 rounded-xl border border-sky-800/80 shadow-2xl space-y-3 font-mono text-xs">
      {/* Header */}
      <div className="flex justify-between items-start border-b border-slate-800 pb-2.5">
        <div>
          <div className="flex items-center gap-2">
            <span
              className={`px-1.5 py-0.2 rounded text-[10px] font-bold uppercase tracking-wider ${
                isDark
                  ? 'bg-red-950 text-red-400 border border-red-800'
                  : 'bg-emerald-950 text-emerald-400 border border-emerald-800'
              }`}
            >
              {isDark ? 'DARK TARGET' : 'AIS VERIFIED'}
            </span>
            <span className="text-[10px] text-slate-500">{vesselId}</span>
          </div>
          <h4 className="text-sm font-bold text-slate-100 mt-1 truncate max-w-[200px]">
            {name}
          </h4>
        </div>
        <button
          type="button"
          onClick={onClose}
          className="text-slate-500 hover:text-slate-300 px-2 py-0.5 rounded border border-slate-800 hover:border-slate-700 cursor-pointer text-xs"
          title="Close Inspector"
        >
          ✕
        </button>
      </div>

      {/* Identifiers & Registry */}
      <div className="grid grid-cols-2 gap-2 text-[11px] bg-slate-900/80 p-2.5 rounded-lg border border-slate-800">
        <div>
          <span className="text-slate-500 block text-[9px] uppercase">MMSI</span>
          <span className="text-slate-200 font-semibold">{String(mmsi)}</span>
        </div>
        <div>
          <span className="text-slate-500 block text-[9px] uppercase">Type</span>
          <span className="text-slate-200">{correlationRecord?.vessel_type || 'Unknown'}</span>
        </div>
        <div>
          <span className="text-slate-500 block text-[9px] uppercase">Carriage Duty</span>
          <span className="text-slate-300 text-[10px]">
            {correlationRecord?.carriage_obligation || 'SOLAS Class A'}
          </span>
        </div>
        <div>
          <span className="text-slate-500 block text-[9px] uppercase">Drift Tier</span>
          <span className="text-amber-300 font-bold text-[10px]">
            {tier.replace('DRIFT_', '')}
          </span>
        </div>
      </div>

      {/* Kinematics & Proximity */}
      <div className="space-y-1.5 text-[11px] text-slate-300">
        <div className="text-[10px] text-slate-400 font-bold uppercase tracking-wider">
          Radar Observation Metrics
        </div>
        {correlationRecord?.distance_to_spill_km !== undefined && correlationRecord?.distance_to_spill_km !== null && (
          <div className="flex justify-between border-b border-slate-900 pb-1">
            <span className="text-slate-400">Distance to Spill:</span>
            <span className="text-slate-200 font-bold">
              {correlationRecord.distance_to_spill_km.toFixed(2)} km
            </span>
          </div>
        )}
        {correlationRecord?.alignment_delta_deg !== undefined && correlationRecord?.alignment_delta_deg !== null && (
          <div className="flex justify-between border-b border-slate-900 pb-1">
            <span className="text-slate-400">Heading Alignment Delta (Δθ):</span>
            <span className="text-slate-200">{correlationRecord.alignment_delta_deg.toFixed(1)}°</span>
          </div>
        )}
      </div>

      {/* Phase 4 Suspicion Score Breakdown */}
      <div className="p-2.5 bg-purple-950/20 border border-purple-900/50 rounded-lg space-y-1.5 text-[11px]">
        <div className="flex justify-between items-center text-purple-300 font-bold text-[10px] uppercase">
          <span>Phase 4: Instantaneous Radar Suspicion</span>
          <span className="text-xs">
            {correlationRecord?.scores?.total_suspicion?.toFixed(1) ??
              compatibilityRecord?.suspicion_priority_score?.toFixed(1) ??
              '0.0'}
            /100
          </span>
        </div>
        {correlationRecord?.scores && (
          <div className="grid grid-cols-2 gap-x-2 gap-y-1 text-[10px] text-slate-400 pt-1">
            <div>Proximity: <span className="text-slate-200">{correlationRecord.scores.proximity.toFixed(0)}</span></div>
            <div>Alignment: <span className="text-slate-200">{correlationRecord.scores.alignment.toFixed(0)}</span></div>
            <div>Transponder: <span className="text-slate-200">{correlationRecord.scores.transponder.toFixed(0)}</span></div>
            <div>Capability: <span className="text-slate-200">{correlationRecord.scores.capability.toFixed(0)}</span></div>
          </div>
        )}
      </div>

      {/* Phase 5 Hydrodynamic Drift Compatibility Breakdown */}
      <div className="p-2.5 bg-sky-950/20 border border-sky-900/50 rounded-lg space-y-1.5 text-[11px]">
        <div className="flex justify-between items-center text-sky-300 font-bold text-[10px] uppercase">
          <span>Phase 5: Hydrodynamic Drift Compatibility</span>
          <span className="text-xs">
            {compatibilityRecord?.drift_compatibility_score?.toFixed(1) ?? '0.0'}/100
          </span>
        </div>
        <div className="space-y-1 text-[10px] text-slate-400 pt-1">
          {compatibilityRecord?.cpa_distance_km !== null && compatibilityRecord?.cpa_distance_km !== undefined ? (
            <>
              <div className="flex justify-between">
                <span>CPA Distance to Cone:</span>
                <span className="text-slate-200 font-bold">{compatibilityRecord.cpa_distance_km.toFixed(2)} km</span>
              </div>
              <div className="flex justify-between">
                <span>Joint Spatial Uncertainty (σ):</span>
                <span className="text-slate-200">±{compatibilityRecord.joint_uncertainty_km?.toFixed(2)} km</span>
              </div>
              <div className="flex justify-between">
                <span>Normalized Ratio (χ = CPA/σ):</span>
                <span className="text-amber-300 font-bold">{compatibilityRecord.normalized_uncertainty_ratio?.toFixed(2)}</span>
              </div>
            </>
          ) : (
            <div className="text-slate-500 italic">Historical AIS telemetry unavailable for backward origin intersection</div>
          )}
        </div>
      </div>

      {/* Combined Priority Score */}
      <div className="flex justify-between items-center bg-slate-900 p-2.5 rounded-lg border border-amber-800/80">
        <div>
          <span className="text-[10px] text-amber-400 font-bold uppercase block">Combined Priority Score</span>
          <span className="text-[9px] text-slate-500">Hydrodynamic + Kinematic Synthesis</span>
        </div>
        <span className="text-lg font-extrabold text-amber-400 font-mono">
          {compatibilityRecord?.combined_priority_score?.toFixed(1) ?? 'N/A'}/100
        </span>
      </div>

      {/* Evidentiary Contrast Explanation */}
      {compatibilityRecord?.evidentiary_contrast && (
        <div className="p-2.5 bg-slate-900 rounded-lg border border-slate-800 text-[10px] text-slate-300 leading-relaxed space-y-1">
          <span className="text-sky-400 font-bold block uppercase text-[9px] tracking-wider">
            Forensic Evidentiary Assessment
          </span>
          <p className="text-slate-300">{compatibilityRecord.evidentiary_contrast}</p>
        </div>
      )}
    </div>
  )
}
