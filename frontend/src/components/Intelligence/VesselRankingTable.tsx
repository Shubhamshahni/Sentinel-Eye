import React, { useMemo, useState } from 'react'
import { CompatibilityRecord, CorrelationRecord } from '../../types'

export type FilterCategory = 'ALL' | 'HIGH_PRIORITY' | 'DARK_ONLY' | 'COOPERATIVE_ONLY'
export type SortColumn = 'combined' | 'drift' | 'suspicion' | 'cpa' | 'name'

interface RankedVesselItem {
  vesselId: string
  name: string
  mmsi: string | number
  vesselType: string
  classification: string
  cpaDistanceKm: number | null
  driftScore: number
  suspicionScore: number
  combinedScore: number
  compatibilityTier: string
}

interface VesselRankingTableProps {
  compatibilityTable: CompatibilityRecord[]
  correlationTable: CorrelationRecord[]
  selectedVesselId: string | null
  onSelectVessel: (vesselId: string) => void
}

export const VesselRankingTable: React.FC<VesselRankingTableProps> = ({
  compatibilityTable,
  correlationTable,
  selectedVesselId,
  onSelectVessel,
}) => {
  const [filter, setFilter] = useState<FilterCategory>('ALL')
  const [sortCol, setSortCol] = useState<SortColumn>('combined')
  const [sortAsc, setSortAsc] = useState<boolean>(false)

  // Merge compatibility records with correlation records
  const items = useMemo<RankedVesselItem[]>(() => {
    const corrMap = new Map<string, CorrelationRecord>()
    for (const c of correlationTable) {
      corrMap.set(c.vessel_id, c)
    }

    return compatibilityTable.map((compat) => {
      const corr = corrMap.get(compat.vessel_id)
      const classStr = corr?.classification || (compat.mmsi ? 'COOPERATIVE' : 'DARK_VESSEL')

      return {
        vesselId: compat.vessel_id,
        name: compat.vessel_name || corr?.vessel_name || compat.vessel_id,
        mmsi: compat.mmsi || corr?.mmsi || 'NON-REPORTING',
        vesselType: corr?.vessel_type || 'Unknown',
        classification: classStr,
        cpaDistanceKm: compat.cpa_distance_km ?? null,
        driftScore: compat.drift_compatibility_score ?? 0,
        suspicionScore: compat.suspicion_priority_score ?? corr?.scores?.total_suspicion ?? 0,
        combinedScore: compat.combined_priority_score ?? 0,
        compatibilityTier: compat.compatibility_tier || 'UNKNOWN',
      }
    })
  }, [compatibilityTable, correlationTable])

  // Filter items
  const filtered = useMemo(() => {
    return items.filter((item) => {
      if (filter === 'HIGH_PRIORITY') return item.combinedScore >= 50
      if (filter === 'DARK_ONLY') {
        return (
          item.classification === 'DARK_VESSEL' ||
          item.classification === 'UNMATCHED_SAR_TARGET' ||
          !item.mmsi ||
          item.mmsi === 'NON-REPORTING'
        )
      }
      if (filter === 'COOPERATIVE_ONLY') {
        return (
          item.classification !== 'DARK_VESSEL' &&
          item.classification !== 'UNMATCHED_SAR_TARGET' &&
          item.mmsi &&
          item.mmsi !== 'NON-REPORTING'
        )
      }
      return true
    })
  }, [items, filter])

  // Sort items
  const sorted = useMemo(() => {
    return [...filtered].sort((a, b) => {
      let diff = 0
      if (sortCol === 'combined') diff = a.combinedScore - b.combinedScore
      else if (sortCol === 'drift') diff = a.driftScore - b.driftScore
      else if (sortCol === 'suspicion') diff = a.suspicionScore - b.suspicionScore
      else if (sortCol === 'cpa') {
        const cpaA = a.cpaDistanceKm ?? 9999
        const cpaB = b.cpaDistanceKm ?? 9999
        diff = cpaA - cpaB
      } else if (sortCol === 'name') {
        diff = a.name.localeCompare(b.name)
      }
      return sortAsc ? diff : -diff
    })
  }, [filtered, sortCol, sortAsc])

  const handleHeaderClick = (col: SortColumn) => {
    if (sortCol === col) {
      setSortAsc(!sortAsc)
    } else {
      setSortCol(col)
      setSortAsc(false)
    }
  }

  return (
    <div className="space-y-2.5 font-mono text-xs">
      {/* Filter Tabs */}
      <div className="flex gap-1 bg-slate-950 p-1 rounded-md border border-slate-800 text-[10px]">
        {(
          [
            { key: 'ALL', label: `All (${items.length})` },
            { key: 'HIGH_PRIORITY', label: 'Priority ≥50' },
            { key: 'DARK_ONLY', label: 'Dark Vessels' },
            { key: 'COOPERATIVE_ONLY', label: 'AIS Coop' },
          ] as const
        ).map((tab) => (
          <button
            key={tab.key}
            type="button"
            onClick={() => setFilter(tab.key)}
            className={`flex-1 py-1 px-1 rounded cursor-pointer transition-colors text-center ${
              filter === tab.key
                ? 'bg-sky-600 text-slate-950 font-bold'
                : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {/* Table Container */}
      <div className="overflow-x-auto rounded-lg border border-slate-800 bg-slate-950/70 max-h-[300px] overflow-y-auto">
        <table className="w-full text-left border-collapse text-[11px]">
          <thead className="bg-slate-900 sticky top-0 text-slate-400 uppercase text-[9px] tracking-wider border-b border-slate-800 select-none">
            <tr>
              <th className="p-2 py-1.5 w-6 text-center">#</th>
              <th
                onClick={() => handleHeaderClick('name')}
                className="p-2 py-1.5 cursor-pointer hover:text-sky-300"
              >
                Target {sortCol === 'name' ? (sortAsc ? '▲' : '▼') : ''}
              </th>
              <th className="p-2 py-1.5 text-center">Class</th>
              <th
                onClick={() => handleHeaderClick('cpa')}
                className="p-2 py-1.5 cursor-pointer hover:text-sky-300 text-right"
              >
                CPA {sortCol === 'cpa' ? (sortAsc ? '▲' : '▼') : ''}
              </th>
              <th
                onClick={() => handleHeaderClick('drift')}
                className="p-2 py-1.5 cursor-pointer hover:text-sky-300 text-right"
                title="Phase 5 Hydrodynamic Drift Compatibility (0-100)"
              >
                Drift {sortCol === 'drift' ? (sortAsc ? '▲' : '▼') : ''}
              </th>
              <th
                onClick={() => handleHeaderClick('suspicion')}
                className="p-2 py-1.5 cursor-pointer hover:text-sky-300 text-right"
                title="Phase 4 Instantaneous Radar Proximity Suspicion (0-100)"
              >
                Susp {sortCol === 'suspicion' ? (sortAsc ? '▲' : '▼') : ''}
              </th>
              <th
                onClick={() => handleHeaderClick('combined')}
                className="p-2 py-1.5 cursor-pointer hover:text-sky-300 text-right"
                title="Combined Priority Score (0-100)"
              >
                Comb {sortCol === 'combined' ? (sortAsc ? '▲' : '▼') : ''}
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/60">
            {sorted.length === 0 ? (
              <tr>
                <td colSpan={7} className="p-4 text-center text-slate-500">
                  No vessels match the active filter
                </td>
              </tr>
            ) : (
              sorted.map((v, idx) => {
                const isSelected = selectedVesselId === v.vesselId
                const isDark =
                  v.classification === 'DARK_VESSEL' ||
                  v.classification === 'UNMATCHED_SAR_TARGET' ||
                  !v.mmsi ||
                  v.mmsi === 'NON-REPORTING'

                return (
                  <tr
                    key={v.vesselId}
                    onClick={() => onSelectVessel(v.vesselId)}
                    className={`cursor-pointer transition-colors ${
                      isSelected
                        ? 'bg-sky-950/80 text-slate-100 font-bold'
                        : 'hover:bg-slate-900/80 text-slate-300'
                    }`}
                  >
                    <td className="p-2 py-1.5 text-center text-slate-500 text-[10px]">
                      {idx + 1}
                    </td>
                    <td className="p-2 py-1.5 truncate max-w-[120px]">
                      <div className="font-semibold text-slate-200 truncate">{v.name}</div>
                      <div className="text-[9px] text-slate-500">{String(v.mmsi)}</div>
                    </td>
                    <td className="p-2 py-1.5 text-center">
                      <span
                        className={`px-1 py-0.2 rounded text-[9px] font-bold ${
                          isDark
                            ? 'bg-red-950 text-red-400 border border-red-900'
                            : 'bg-emerald-950 text-emerald-400 border border-emerald-900'
                        }`}
                      >
                        {isDark ? 'DARK' : 'COOP'}
                      </span>
                    </td>
                    <td className="p-2 py-1.5 text-right font-mono text-slate-300">
                      {v.cpaDistanceKm !== null ? `${v.cpaDistanceKm.toFixed(2)}km` : 'N/A'}
                    </td>
                    <td className="p-2 py-1.5 text-right font-mono text-sky-400">
                      {v.driftScore.toFixed(0)}
                    </td>
                    <td className="p-2 py-1.5 text-right font-mono text-purple-400">
                      {v.suspicionScore.toFixed(0)}
                    </td>
                    <td className="p-2 py-1.5 text-right font-mono font-bold text-amber-400">
                      {v.combinedScore.toFixed(1)}
                    </td>
                  </tr>
                )
              })
            )}
          </tbody>
        </table>
      </div>

      <div className="flex justify-between items-center text-[10px] text-slate-500 pt-0.5">
        <span>Showing {sorted.length} targets</span>
        <span className="italic">Scores separated: Phase 4 Radar Susp vs Phase 5 Drift</span>
      </div>
    </div>
  )
}
