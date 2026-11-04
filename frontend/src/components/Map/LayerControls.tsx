import React, { useState } from 'react'

export type RasterMode = 'preview' | 'detection_overlay' | 'off'

export interface LayerVisibilityState {
  rasterMode: RasterMode
  rasterOpacity: number
  showSpills: boolean
  showAisVessels: boolean
  showDarkVessels: boolean
  showTrajectories: boolean
  showOriginCones: boolean
  showGraticule: boolean
  showRangeRings: boolean
}

interface LayerControlsProps {
  layers: LayerVisibilityState
  onChange: (next: LayerVisibilityState) => void
  counts: {
    spills: number
    aisVessels: number
    darkVessels: number
    trajectories: number
    originCones: number
  }
}

export const LayerControls: React.FC<LayerControlsProps> = ({
  layers,
  onChange,
  counts,
}) => {
  const [collapsed, setCollapsed] = useState(false)

  const update = (partial: Partial<LayerVisibilityState>) => {
    onChange({ ...layers, ...partial })
  }

  return (
    <aside aria-label="Tactical Layer Manager" className="absolute top-3 right-3 z-20 font-mono text-xs select-none">
      <div className="bg-slate-900/90 backdrop-blur-md border border-slate-700/80 rounded-lg shadow-2xl p-3 w-64 text-slate-200">
        <div className="flex justify-between items-center border-b border-slate-800 pb-2 mb-2.5">
          <span className="font-bold uppercase tracking-wider text-[11px] text-sky-400 flex items-center gap-1.5">
            <span>🎛️</span> Layer Manager
          </span>
          <button
            onClick={() => setCollapsed(!collapsed)}
            className="text-slate-400 hover:text-slate-200 text-xs px-1 cursor-pointer"
            title={collapsed ? 'Expand Layer Manager' : 'Collapse Layer Manager'}
          >
            {collapsed ? '▼' : '▲'}
          </button>
        </div>

        {!collapsed && (
          <div className="space-y-3">
            {/* SAR Raster Underlay Mode */}
            <div>
              <label className="block text-[10px] text-slate-400 uppercase tracking-wider mb-1 font-semibold">
                SAR Radar Underlay
              </label>
              <div className="grid grid-cols-3 gap-1 bg-slate-950 p-1 rounded border border-slate-800 text-[10px]">
                <button
                  type="button"
                  onClick={() => update({ rasterMode: 'preview' })}
                  className={`py-1 rounded cursor-pointer transition-colors ${
                    layers.rasterMode === 'preview'
                      ? 'bg-sky-600 text-slate-950 font-bold'
                      : 'text-slate-400 hover:text-slate-200'
                  }`}
                  title="8-bit Radiometrically Calibrated SAR Preview"
                >
                  Raw SAR
                </button>
                <button
                  type="button"
                  onClick={() => update({ rasterMode: 'detection_overlay' })}
                  className={`py-1 rounded cursor-pointer transition-colors ${
                    layers.rasterMode === 'detection_overlay'
                      ? 'bg-sky-600 text-slate-950 font-bold'
                      : 'text-slate-400 hover:text-slate-200'
                  }`}
                  title="SAR Preview with ML Bounding Boxes & Masks"
                >
                  ML Overlay
                </button>
                <button
                  type="button"
                  onClick={() => update({ rasterMode: 'off' })}
                  className={`py-1 rounded cursor-pointer transition-colors ${
                    layers.rasterMode === 'off'
                      ? 'bg-slate-700 text-slate-200 font-bold'
                      : 'text-slate-400 hover:text-slate-200'
                  }`}
                  title="Vectors only on dark grid"
                >
                  Off
                </button>
              </div>

              {layers.rasterMode !== 'off' && (
                <div className="mt-2 flex items-center gap-2 text-[10px] text-slate-400">
                  <span>Opacity:</span>
                  <input
                    type="range"
                    min="10"
                    max="100"
                    value={layers.rasterOpacity}
                    onChange={(e) => update({ rasterOpacity: parseInt(e.target.value) })}
                    className="flex-1 accent-sky-400 h-1 cursor-pointer"
                  />
                  <span className="w-8 text-right text-slate-300 font-bold">{layers.rasterOpacity}%</span>
                </div>
              )}
            </div>

            {/* Vector Layer Toggles */}
            <div className="space-y-1.5 border-t border-slate-800 pt-2">
              <div className="text-[10px] text-slate-400 uppercase tracking-wider mb-1 font-semibold">
                Vector Intelligence Overlays
              </div>

              {/* Oil Slicks */}
              <label className="flex items-center justify-between p-1 rounded hover:bg-slate-800/50 cursor-pointer">
                <span className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={layers.showSpills}
                    onChange={(e) => update({ showSpills: e.target.checked })}
                    className="accent-purple-500 rounded"
                  />
                  <span className="w-2.5 h-2.5 rounded bg-purple-500/80 border border-purple-300 inline-block" />
                  <span className="text-slate-200">Oil Spill Footprint</span>
                </span>
                <span className="text-[10px] px-1.5 py-0.2 rounded bg-purple-950 text-purple-300 border border-purple-800">
                  {counts.spills}
                </span>
              </label>

              {/* Cooperative AIS Vessels */}
              <label className="flex items-center justify-between p-1 rounded hover:bg-slate-800/50 cursor-pointer">
                <span className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={layers.showAisVessels}
                    onChange={(e) => update({ showAisVessels: e.target.checked })}
                    className="accent-emerald-500 rounded"
                  />
                  <span className="w-2.5 h-2.5 rounded-full bg-emerald-500 border border-emerald-300 inline-block" />
                  <span className="text-slate-200">AIS Cooperative</span>
                </span>
                <span className="text-[10px] px-1.5 py-0.2 rounded bg-emerald-950 text-emerald-300 border border-emerald-800">
                  {counts.aisVessels}
                </span>
              </label>

              {/* Dark Vessels */}
              <label className="flex items-center justify-between p-1 rounded hover:bg-slate-800/50 cursor-pointer">
                <span className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={layers.showDarkVessels}
                    onChange={(e) => update({ showDarkVessels: e.target.checked })}
                    className="accent-red-500 rounded"
                  />
                  <span className="w-2.5 h-2.5 rotate-45 bg-red-500 border border-red-300 inline-block" />
                  <span className="text-red-300 font-semibold">Dark / Unmatched</span>
                </span>
                <span className="text-[10px] px-1.5 py-0.2 rounded bg-red-950 text-red-300 border border-red-800">
                  {counts.darkVessels}
                </span>
              </label>

              {/* Drift Trajectories */}
              <label className="flex items-center justify-between p-1 rounded hover:bg-slate-800/50 cursor-pointer">
                <span className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={layers.showTrajectories}
                    onChange={(e) => update({ showTrajectories: e.target.checked })}
                    className="accent-cyan-500 rounded"
                  />
                  <span className="w-3 h-0.5 bg-cyan-400 inline-block" />
                  <span className="text-slate-200">Forward Drift Lines</span>
                </span>
                <span className="text-[10px] px-1.5 py-0.2 rounded bg-cyan-950 text-cyan-300 border border-cyan-800">
                  {counts.trajectories}
                </span>
              </label>

              {/* Origin Uncertainty Cones */}
              <label className="flex items-center justify-between p-1 rounded hover:bg-slate-800/50 cursor-pointer">
                <span className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={layers.showOriginCones}
                    onChange={(e) => update({ showOriginCones: e.target.checked })}
                    className="accent-amber-500 rounded"
                  />
                  <span className="w-2.5 h-2.5 rounded bg-amber-500/60 border border-amber-300 border-dashed inline-block" />
                  <span className="text-amber-200">Possible Origin Zones</span>
                </span>
                <span className="text-[10px] px-1.5 py-0.2 rounded bg-amber-950 text-amber-300 border border-amber-800">
                  {counts.originCones}
                </span>
              </label>

              {/* Graticule & Range Rings */}
              <label className="flex items-center justify-between p-1 rounded hover:bg-slate-800/50 cursor-pointer">
                <span className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={layers.showGraticule}
                    onChange={(e) => update({ showGraticule: e.target.checked })}
                    className="accent-slate-400 rounded"
                  />
                  <span className="text-slate-400 font-bold">#</span>
                  <span className="text-slate-400">Graticule Grid</span>
                </span>
              </label>

              <label className="flex items-center justify-between p-1 rounded hover:bg-slate-800/50 cursor-pointer">
                <span className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={layers.showRangeRings}
                    onChange={(e) => update({ showRangeRings: e.target.checked })}
                    className="accent-slate-400 rounded"
                  />
                  <span className="text-slate-400 font-bold">◎</span>
                  <span className="text-slate-400">Nautical Range Rings</span>
                </span>
              </label>
            </div>
          </div>
        )}
      </div>
    </aside>
  )
}
