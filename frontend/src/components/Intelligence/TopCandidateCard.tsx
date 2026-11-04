import React from 'react'
import { CompatibilityRecord, TopCandidateSummary } from '../../types'

interface TopCandidateCardProps {
  topCandidate: TopCandidateSummary | null
  compatibilityRecord?: CompatibilityRecord | null
  onSelect: (vesselId: string) => void
}

export const TopCandidateCard: React.FC<TopCandidateCardProps> = ({
  topCandidate,
  compatibilityRecord,
  onSelect,
}) => {
  if (!topCandidate) {
    return (
      <div className="p-4 bg-slate-950/80 rounded-lg border border-slate-800 text-slate-500 text-center font-mono text-xs">
        No candidate polluter identified for active scene
      </div>
    )
  }

  const tier = topCandidate.compatibility_tier || compatibilityRecord?.compatibility_tier || 'DRIFT_PLAUSIBLE'
  const isHigh = tier.includes('HIGH')
  const isPlausible = tier.includes('PLAUSIBLE')

  return (
    <div className="bg-slate-950 p-4 rounded-xl border border-amber-800/80 shadow-lg space-y-3 font-mono text-xs">
      {/* Header & Tier Badge */}
      <div className="flex justify-between items-start gap-2">
        <div>
          <span className="text-[10px] text-amber-400 font-bold uppercase tracking-wider block">
            ⭐ Primary Attribution Candidate
          </span>
          <h4 className="text-sm font-bold text-slate-100 mt-0.5">
            {topCandidate.vessel_name || compatibilityRecord?.vessel_name || topCandidate.vessel_id}
          </h4>
        </div>
        <span
          className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase tracking-wider border ${
            isHigh
              ? 'bg-emerald-950/80 text-emerald-300 border-emerald-800'
              : isPlausible
              ? 'bg-amber-950/80 text-amber-300 border-amber-800'
              : 'bg-slate-900 text-slate-400 border-slate-700'
          }`}
        >
          {tier.replace('DRIFT_', '')}
        </span>
      </div>

      {/* Primary Score Badges */}
      <div className="grid grid-cols-3 gap-2 bg-slate-900/90 p-2.5 rounded-lg border border-slate-800 text-center">
        <div>
          <span className="text-[9px] text-slate-400 uppercase block">Combined Priority</span>
          <span className="text-base font-extrabold text-amber-400">
            {topCandidate.combined_score?.toFixed(1) ?? compatibilityRecord?.combined_priority_score?.toFixed(1) ?? 'N/A'}
          </span>
          <span className="text-[9px] text-slate-500 block">/ 100</span>
        </div>
        <div className="border-x border-slate-800">
          <span className="text-[9px] text-slate-400 uppercase block">Drift Compat (Ph 5)</span>
          <span className="text-base font-bold text-sky-400">
            {topCandidate.drift_score?.toFixed(1) ?? compatibilityRecord?.drift_compatibility_score?.toFixed(1) ?? 'N/A'}
          </span>
          <span className="text-[9px] text-slate-500 block">/ 100</span>
        </div>
        <div>
          <span className="text-[9px] text-slate-400 uppercase block">Radar Susp (Ph 4)</span>
          <span className="text-base font-bold text-purple-400">
            {topCandidate.suspicion_score?.toFixed(1) ?? compatibilityRecord?.suspicion_priority_score?.toFixed(1) ?? 'N/A'}
          </span>
          <span className="text-[9px] text-slate-500 block">/ 100</span>
        </div>
      </div>

      {/* Kinematic & Hydrodynamic CPA Metrics */}
      <div className="text-[11px] text-slate-300 space-y-1.5 pt-1">
        <div className="flex justify-between border-b border-slate-900 pb-1">
          <span className="text-slate-400">Target Identifier:</span>
          <span className="text-slate-200 font-bold">{topCandidate.vessel_id}</span>
        </div>
        <div className="flex justify-between border-b border-slate-900 pb-1">
          <span className="text-slate-400">AIS Transponder MMSI:</span>
          <span className="text-slate-200">{String(topCandidate.mmsi || 'NON-REPORTING')}</span>
        </div>
        {compatibilityRecord?.cpa_distance_km !== undefined && compatibilityRecord?.cpa_distance_km !== null && (
          <div className="flex justify-between border-b border-slate-900 pb-1">
            <span className="text-slate-400">Reconstructed CPA to Origin Cone:</span>
            <span className="text-amber-300 font-bold">{compatibilityRecord.cpa_distance_km.toFixed(2)} km</span>
          </div>
        )}
        {compatibilityRecord?.joint_uncertainty_km !== undefined && compatibilityRecord?.joint_uncertainty_km !== null && (
          <div className="flex justify-between border-b border-slate-900 pb-1">
            <span className="text-slate-400">Joint Spatial Uncertainty (±σ):</span>
            <span className="text-slate-300">±{compatibilityRecord.joint_uncertainty_km.toFixed(2)} km</span>
          </div>
        )}
        {compatibilityRecord?.normalized_uncertainty_ratio !== undefined && compatibilityRecord?.normalized_uncertainty_ratio !== null && (
          <div className="flex justify-between">
            <span className="text-slate-400">Normalized Ratio (χ = CPA / σ):</span>
            <span className="text-slate-200 font-bold">{compatibilityRecord.normalized_uncertainty_ratio.toFixed(2)}</span>
          </div>
        )}
      </div>

      {/* Action to Focus on Map */}
      <button
        type="button"
        onClick={() => onSelect(topCandidate.vessel_id)}
        className="w-full py-1.5 px-3 rounded bg-amber-500 hover:bg-amber-400 text-slate-950 font-bold text-xs transition-colors cursor-pointer flex items-center justify-center gap-1.5 shadow"
      >
        <span>🎯</span> Inspect & Focus Target on Map
      </button>

      {/* Scientific Honesty Disclaimer */}
      <p className="text-[9px] text-slate-500 leading-tight italic">
        Hydrodynamic consistency with reverse-time origin cone. Does not constitute proof of discharge or legal guilt.
      </p>
    </div>
  )
}
