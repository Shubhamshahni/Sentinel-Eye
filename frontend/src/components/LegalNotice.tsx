import React, { useState } from 'react'

export const LegalNotice: React.FC = () => {
  const [expanded, setExpanded] = useState<boolean>(false)

  return (
    <footer className="bg-slate-950 border-t border-slate-800/80 px-4 py-2 font-mono text-[10px] text-slate-500 select-none">
      <div className="max-w-[1920px] mx-auto flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2 flex-wrap">
          <span className="px-1.5 py-0.2 rounded bg-amber-950/80 text-amber-400 border border-amber-800/80 font-bold uppercase tracking-wider text-[9px]">
            Academic Prototype Notice
          </span>
          <span className="text-slate-400">
            Synthetic simulation demonstration system. Candidate rankings reflect hydrodynamic consistency, not legal proof of guilt.
          </span>
        </div>

        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={() => setExpanded(!expanded)}
            className="text-sky-400 hover:text-sky-300 text-[10px] underline cursor-pointer"
          >
            {expanded ? 'Hide Disclaimers ▲' : 'View Scientific & Legal Disclaimers ▼'}
          </button>
          <span>P-Senti v1.0 • Final Year Evaluation</span>
        </div>
      </div>

      {expanded && (
        <div className="max-w-[1920px] mx-auto mt-2 pt-2 border-t border-slate-900 grid grid-cols-1 md:grid-cols-3 gap-3 text-slate-400 text-[10px] leading-relaxed">
          <div className="p-2.5 bg-slate-900/60 rounded border border-slate-800/80">
            <strong className="text-slate-200 block mb-0.5">1. Synthetic SAR & AIS Provenance</strong>
            Radar imagery represents synthetic calibrated backscatter (sigma0). AIS vessel trajectories are spatio-temporally generated simulation fixtures. Detections demonstrate algorithmic capabilities and must not be treated as real-world operational intelligence.
          </div>
          <div className="p-2.5 bg-slate-900/60 rounded border border-slate-800/80">
            <strong className="text-slate-200 block mb-0.5">2. Presumption of Innocence</strong>
            Reconstructed historical trajectories and backward origin cones delineate possible release corridors. Closest Point of Approach (CPA) consistency does not constitute evidence of illegal vessel discharge or regulatory violation.
          </div>
          <div className="p-2.5 bg-slate-900/60 rounded border border-slate-800/80">
            <strong className="text-slate-200 block mb-0.5">3. Metric Separation</strong>
            Phase 4 radar proximity suspicion (S_susp) and Phase 5 hydrodynamic drift compatibility (S_drift) remain strictly independent to prevent confirmation bias during maritime domain awareness analysis.
          </div>
        </div>
      )}
    </footer>
  )
}
