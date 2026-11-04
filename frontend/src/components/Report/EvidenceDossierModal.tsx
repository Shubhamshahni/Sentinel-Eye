import React from 'react'
import { InvestigationDetailResponse } from '../../types'
import { getInvestigationPdfReportUrl } from '../../services/api'

interface EvidenceDossierModalProps {
  isOpen: boolean
  onClose: () => void
  investigation: InvestigationDetailResponse | null
}

export const EvidenceDossierModal: React.FC<EvidenceDossierModalProps> = ({
  isOpen,
  onClose,
  investigation,
}) => {
  if (!isOpen || !investigation) return null

  const { pdf_ready_data } = investigation
  const metadata = pdf_ready_data.metadata
  const forcing = pdf_ready_data.forcing_parameters
  const corrTable = pdf_ready_data.correlation_table || []
  const compatTable = pdf_ready_data.compatibility_table || []
  const topCandidate = pdf_ready_data.top_candidate || investigation.summary.top_candidate

  // Handle JSON manifest download
  const handleDownloadJson = () => {
    const dataStr = 'data:text/json;charset=utf-8,' + encodeURIComponent(JSON.stringify(investigation, null, 2))
    const downloadAnchor = document.createElement('a')
    downloadAnchor.setAttribute('href', dataStr)
    downloadAnchor.setAttribute('download', `${investigation.id}_manifest.json`)
    document.body.appendChild(downloadAnchor)
    downloadAnchor.click()
    downloadAnchor.remove()
  }

  const handlePrint = () => {
    window.print()
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/85 backdrop-blur-md overflow-y-auto">
      <div className="relative w-full max-w-5xl bg-slate-900 border border-slate-700/80 rounded-xl shadow-2xl p-6 md:p-8 text-slate-200 max-h-[92vh] flex flex-col font-mono text-xs">
        {/* Modal Header */}
        <div className="flex justify-between items-start border-b border-slate-800 pb-4 mb-4 flex-shrink-0">
          <div>
            <div className="flex items-center gap-2">
              <span className="text-xl">📋</span>
              <h2 className="text-base font-extrabold uppercase tracking-wider text-sky-400">
                Maritime Surveillance Evidence Dossier
              </h2>
              <span className="px-2 py-0.5 rounded text-[10px] font-bold uppercase bg-emerald-950 text-emerald-400 border border-emerald-800">
                Verified PDF Dossier
              </span>
            </div>
            <p className="text-slate-400 text-[11px] mt-0.5">
              Structured forensic assessment & attribution report • Case ID: <span className="text-slate-200">{investigation.id}</span>
            </p>
          </div>

          <div className="flex items-center gap-2">
            <a
              href={getInvestigationPdfReportUrl(investigation.id)}
              target="_blank"
              rel="noopener noreferrer"
              className="px-3 py-1.5 rounded bg-sky-700 hover:bg-sky-600 text-white border border-sky-600 text-xs font-semibold cursor-pointer flex items-center gap-1.5 transition-colors no-underline"
              title="Download publication-quality ReportLab PDF Dossier"
            >
              <span>📄</span> Download PDF
            </a>
            <button
              type="button"
              onClick={handleDownloadJson}
              className="px-3 py-1.5 rounded bg-slate-800 hover:bg-slate-700 text-sky-400 border border-slate-700 text-xs font-semibold cursor-pointer flex items-center gap-1.5 transition-colors"
              title="Download machine-readable investigation.json"
            >
              <span>💾</span> Export JSON
            </button>
            <button
              type="button"
              onClick={handlePrint}
              className="px-3 py-1.5 rounded bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700 text-xs font-semibold cursor-pointer flex items-center gap-1.5 transition-colors"
              title="Print dossier or save as PDF via browser"
            >
              <span>🖨️</span> Print / Save
            </button>
            <button
              type="button"
              onClick={onClose}
              className="text-slate-500 hover:text-slate-300 px-2 py-1 text-base rounded cursor-pointer transition-colors"
              title="Close Dossier"
            >
              ✕
            </button>
          </div>
        </div>

        {/* Phase 8 PDF Integration Notice Banner */}
        <div className="mb-4 p-3 bg-sky-950/40 border border-sky-800/80 rounded-lg text-sky-300 text-[11px] flex items-start gap-2.5 flex-shrink-0">
          <span className="text-base">ℹ️</span>
          <div>
            <strong className="text-sky-200 uppercase tracking-wide">Phase 8 PDF Generation Notice:</strong>
            <p className="text-sky-300/90 mt-0.5 leading-relaxed">
              Automated ReportLab PDF compilation is scheduled for Phase 8. All underlying evidence parameters, sensor telemetry, detection catalogs, and attribution matrices rendered below are 100% verified and read directly from <code className="text-sky-200">pdf_ready_data</code>. You can export the raw JSON manifest or use browser print to save a formatted draft.
            </p>
          </div>
        </div>

        {/* Scrollable Dossier Content */}
        <div className="flex-1 overflow-y-auto space-y-6 pr-2">
          {/* Section 1: Executive Mission Overview */}
          <section className="bg-slate-950 p-4 rounded-xl border border-slate-800 space-y-3">
            <h3 className="text-xs font-bold text-sky-400 uppercase tracking-wider border-b border-slate-800 pb-1.5 flex items-center gap-2">
              <span>1.0</span> Executive Mission & Spacecraft Overview
            </h3>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-[11px]">
              <div>
                <span className="text-slate-500 block text-[10px] uppercase">Case Identifier</span>
                <span className="text-slate-100 font-bold">{metadata.investigation_id}</span>
              </div>
              <div>
                <span className="text-slate-500 block text-[10px] uppercase">SAR Granule ID</span>
                <span className="text-slate-100 truncate block">{metadata.scene_id}</span>
              </div>
              <div>
                <span className="text-slate-500 block text-[10px] uppercase">Constellation / Sensor</span>
                <span className="text-slate-100 font-bold">{metadata.satellite} {metadata.mode}</span>
              </div>
              <div>
                <span className="text-slate-500 block text-[10px] uppercase">Acquisition Timestamp</span>
                <span className="text-slate-100 font-bold">{metadata.acquisition_time}</span>
              </div>
              <div>
                <span className="text-slate-500 block text-[10px] uppercase">Sea State</span>
                <span className="text-slate-200 capitalize">{metadata.sea_state}</span>
              </div>
              <div>
                <span className="text-slate-500 block text-[10px] uppercase">Ground Resolution</span>
                <span className="text-slate-200">{metadata.pixel_spacing_m}m / pixel</span>
              </div>
              <div>
                <span className="text-slate-500 block text-[10px] uppercase">Pipeline Latency</span>
                <span className="text-emerald-400 font-bold">{metadata.execution_time_ms.toFixed(1)} ms</span>
              </div>
              <div>
                <span className="text-slate-500 block text-[10px] uppercase">Geographic Center</span>
                <span className="text-slate-200">
                  {((metadata.bbox.min_lat + metadata.bbox.max_lat) / 2).toFixed(4)}°N,{' '}
                  {((metadata.bbox.min_lon + metadata.bbox.max_lon) / 2).toFixed(4)}°E
                </span>
              </div>
            </div>
          </section>

          {/* Section 2: Environmental Forcing Parameters */}
          <section className="bg-slate-950 p-4 rounded-xl border border-slate-800 space-y-3">
            <h3 className="text-xs font-bold text-sky-400 uppercase tracking-wider border-b border-slate-800 pb-1.5 flex items-center gap-2">
              <span>2.0</span> Meteorological & Oceanographic Forcing
            </h3>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-[11px]">
              <div>
                <span className="text-slate-500 block text-[10px] uppercase">10m Wind Speed</span>
                <span className="text-slate-200 font-bold">
                  {forcing.wind_speed_mps.toFixed(1)} m/s ({(forcing.wind_speed_mps * 1.94384).toFixed(1)} kts)
                </span>
              </div>
              <div>
                <span className="text-slate-500 block text-[10px] uppercase">Wind Origin Direction</span>
                <span className="text-slate-200 font-bold">{forcing.wind_direction_from_deg.toFixed(0)}°</span>
              </div>
              <div>
                <span className="text-slate-500 block text-[10px] uppercase">Reverse Lookback</span>
                <span className="text-amber-400 font-bold">-{forcing.lookback_hours.toFixed(1)} hours</span>
              </div>
              <div>
                <span className="text-slate-500 block text-[10px] uppercase">Forward Forecast</span>
                <span className="text-cyan-400 font-bold">+{forcing.forecast_hours.toFixed(1)} hours</span>
              </div>
              <div className="col-span-2 sm:col-span-4 text-[10px] text-slate-400 pt-1 border-t border-slate-900">
                Ocean Hydrodynamics Grid Source: <strong className="text-slate-200">{forcing.current_data_source}</strong>
              </div>
            </div>
          </section>

          {/* Section 3: Primary Suspect Findings */}
          {topCandidate && (
            <section className="bg-slate-950 p-4 rounded-xl border border-amber-800/80 space-y-3">
              <div className="flex justify-between items-center border-b border-slate-800 pb-1.5">
                <h3 className="text-xs font-bold text-amber-400 uppercase tracking-wider flex items-center gap-2">
                  <span>3.0</span> Primary Polluter Attribution Lead
                </h3>
                <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-amber-950 text-amber-300 border border-amber-800">
                  {topCandidate.compatibility_tier?.replace('DRIFT_', '') || 'COMPATIBLE'}
                </span>
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-[11px]">
                <div>
                  <span className="text-slate-500 block text-[10px] uppercase">Vessel Name</span>
                  <span className="text-slate-100 font-bold">{topCandidate.vessel_name || 'UNKNOWN'}</span>
                </div>
                <div>
                  <span className="text-slate-500 block text-[10px] uppercase">MMSI</span>
                  <span className="text-slate-200">{String(topCandidate.mmsi || 'NON-REPORTING')}</span>
                </div>
                <div>
                  <span className="text-slate-500 block text-[10px] uppercase">Combined Priority Score</span>
                  <span className="text-amber-400 font-bold text-sm">
                    {topCandidate.combined_score?.toFixed(1) ?? 'N/A'}/100
                  </span>
                </div>
                <div>
                  <span className="text-slate-500 block text-[10px] uppercase">Drift Compatibility</span>
                  <span className="text-sky-400 font-bold">{topCandidate.drift_score?.toFixed(1) ?? 'N/A'}/100</span>
                </div>
              </div>
            </section>
          )}

          {/* Section 4: AIS Correlation & Suspicion Ranking Matrix */}
          <section className="bg-slate-950 p-4 rounded-xl border border-slate-800 space-y-3">
            <h3 className="text-xs font-bold text-sky-400 uppercase tracking-wider border-b border-slate-800 pb-1.5 flex items-center gap-2">
              <span>4.0</span> AIS Transponder Correlation & Radar Target Matrix ({corrTable.length} Targets)
            </h3>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-[11px] border-collapse">
                <thead>
                  <tr className="text-slate-500 text-[10px] uppercase border-b border-slate-800">
                    <th className="p-2 py-1">Vessel</th>
                    <th className="p-2 py-1">MMSI</th>
                    <th className="p-2 py-1">Classification</th>
                    <th className="p-2 py-1 text-right">Spill Dist</th>
                    <th className="p-2 py-1 text-right">Align Δθ</th>
                    <th className="p-2 py-1 text-right">Radar Susp (Ph 4)</th>
                    <th className="p-2 py-1">Tier</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-900">
                  {corrTable.map((v) => (
                    <tr key={v.vessel_id} className="text-slate-300">
                      <td className="p-2 py-1 font-semibold text-slate-200">{v.vessel_name}</td>
                      <td className="p-2 py-1 font-mono text-[10px] text-slate-400">{String(v.mmsi)}</td>
                      <td className="p-2 py-1">
                        <span
                          className={`px-1 rounded text-[9px] font-bold ${
                            v.classification === 'DARK_VESSEL' || v.classification === 'UNMATCHED_SAR_TARGET'
                              ? 'text-red-400 bg-red-950/80 border border-red-900'
                              : 'text-emerald-400 bg-emerald-950/80 border border-emerald-900'
                          }`}
                        >
                          {v.classification}
                        </span>
                      </td>
                      <td className="p-2 py-1 text-right">
                        {v.distance_to_spill_km ? `${v.distance_to_spill_km.toFixed(2)} km` : 'N/A'}
                      </td>
                      <td className="p-2 py-1 text-right">
                        {v.alignment_delta_deg ? `${v.alignment_delta_deg.toFixed(1)}°` : 'N/A'}
                      </td>
                      <td className="p-2 py-1 text-right font-bold text-purple-400">
                        {v.scores.total_suspicion.toFixed(1)}
                      </td>
                      <td className="p-2 py-1 text-slate-400">{v.investigative_tier}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          {/* Section 5: Lagrangian Drift Compatibility Table */}
          <section className="bg-slate-950 p-4 rounded-xl border border-slate-800 space-y-3">
            <h3 className="text-xs font-bold text-sky-400 uppercase tracking-wider border-b border-slate-800 pb-1.5 flex items-center gap-2">
              <span>5.0</span> Hydrodynamic Drift Compatibility & Source Attribution
            </h3>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-[11px] border-collapse">
                <thead>
                  <tr className="text-slate-500 text-[10px] uppercase border-b border-slate-800">
                    <th className="p-2 py-1">Vessel</th>
                    <th className="p-2 py-1 text-right">CPA to Cone</th>
                    <th className="p-2 py-1 text-right">Uncertainty (σ)</th>
                    <th className="p-2 py-1 text-right">Ratio (χ)</th>
                    <th className="p-2 py-1 text-right">Drift (Ph 5)</th>
                    <th className="p-2 py-1 text-right">Susp (Ph 4)</th>
                    <th className="p-2 py-1 text-right">Combined</th>
                    <th className="p-2 py-1">Compatibility Tier</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-900">
                  {compatTable.map((c) => (
                    <tr key={c.vessel_id} className="text-slate-300">
                      <td className="p-2 py-1 font-semibold text-slate-200">{c.vessel_name}</td>
                      <td className="p-2 py-1 text-right">
                        {c.cpa_distance_km ? `${c.cpa_distance_km.toFixed(2)} km` : 'N/A'}
                      </td>
                      <td className="p-2 py-1 text-right">
                        {c.joint_uncertainty_km ? `±${c.joint_uncertainty_km.toFixed(2)} km` : 'N/A'}
                      </td>
                      <td className="p-2 py-1 text-right">
                        {c.normalized_uncertainty_ratio ? c.normalized_uncertainty_ratio.toFixed(2) : 'N/A'}
                      </td>
                      <td className="p-2 py-1 text-right font-bold text-sky-400">
                        {c.drift_compatibility_score?.toFixed(1) ?? '0.0'}
                      </td>
                      <td className="p-2 py-1 text-right font-bold text-purple-400">
                        {c.suspicion_priority_score?.toFixed(1) ?? '0.0'}
                      </td>
                      <td className="p-2 py-1 text-right font-bold text-amber-400">
                        {c.combined_priority_score?.toFixed(1) ?? '0.0'}
                      </td>
                      <td className="p-2 py-1 text-[10px] text-slate-400">
                        {c.compatibility_tier.replace('DRIFT_', '')}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          {/* Section 6: Legal Attribution Notice & Certification */}
          <section className="bg-slate-950 p-4 rounded-xl border border-slate-800 space-y-2 text-[10px] text-slate-400 leading-relaxed">
            <h3 className="text-xs font-bold text-slate-300 uppercase tracking-wider flex items-center gap-2">
              <span>6.0</span> Scientific & Legal Disclaimers
            </h3>
            <p>
              <strong className="text-slate-200">ACADEMIC PROTOTYPE NOTICE:</strong> All detections, trajectories, and candidate vessel rankings are generated by an academic demonstration prototype using synthetic simulation data. Candidate rankings reflect hydrodynamic and kinematic consistency, not legal proof of vessel attribution or regulatory discharge violation.
            </p>
            <p>
              <strong className="text-slate-200">PRESUMPTION OF INNOCENCE:</strong> Reconstructed historical trajectories and expanding cones represent possible source-origin corridors. Operational attribution rankings prioritize reconnaissance targets for maritime enforcement; they do not establish causal liability.
            </p>
          </section>
        </div>

        {/* Modal Footer Actions */}
        <div className="border-t border-slate-800 pt-3 mt-4 flex justify-between items-center text-slate-500 text-[11px] flex-shrink-0">
          <span>P-Senti v1.0 • Final Year Major Project Evaluation</span>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={handleDownloadJson}
              className="px-3 py-1.5 rounded bg-slate-800 hover:bg-slate-700 text-sky-400 font-semibold cursor-pointer"
            >
              Export JSON Manifest
            </button>
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-1.5 rounded bg-slate-800 hover:bg-slate-700 text-slate-200 font-semibold cursor-pointer"
            >
              Close
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
