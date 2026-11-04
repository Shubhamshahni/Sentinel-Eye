import React, { useEffect, useMemo, useState } from 'react'
import { GeoJsonFeatureCollection } from '../../types'

export interface TimeStepInfo {
  index: number
  isoString: string
  deltaHours: number
  label: string
  direction: 'HISTORICAL' | 'OBSERVATION' | 'FORECAST'
}

interface TimeScrubberProps {
  driftGeoJson: GeoJsonFeatureCollection | null
  acquisitionTime?: string | null
  activeTimestamp: string | null
  onTimeChange: (timeInfo: TimeStepInfo | null) => void
}

export const TimeScrubber: React.FC<TimeScrubberProps> = ({
  driftGeoJson,
  acquisitionTime,
  activeTimestamp,
  onTimeChange,
}) => {
  const [isPlaying, setIsPlaying] = useState<boolean>(false)
  const [playbackSpeed, setPlaybackSpeed] = useState<number>(1) // 1x, 2x, 5x

  // Extract all unique timestamps from the actual GeoJSON features
  const timeSteps = useMemo<TimeStepInfo[]>(() => {
    if (!driftGeoJson || !driftGeoJson.features) return []

    const timestampsSet = new Set<string>()

    // Harvest timestamps from trajectory line features and origin polygons
    for (const feat of driftGeoJson.features) {
      if (feat.properties && Array.isArray(feat.properties.timestamps)) {
        for (const ts of feat.properties.timestamps) {
          if (typeof ts === 'string') timestampsSet.add(ts)
        }
      }
      if (feat.properties && typeof feat.properties.timestamp === 'string') {
        timestampsSet.add(feat.properties.timestamp)
      }
    }

    if (timestampsSet.size === 0) return []

    // Reference time: use provided acquisition time or the center timestamp
    const tRef = acquisitionTime ? new Date(acquisitionTime).getTime() : 0

    // Sort chronologically (oldest historical -> newest forecast)
    const sorted = Array.from(timestampsSet).sort(
      (a, b) => new Date(a).getTime() - new Date(b).getTime()
    )

    return sorted.map((iso, idx) => {
      const tMs = new Date(iso).getTime()
      let deltaHours = 0

      if (tRef > 0) {
        deltaHours = (tMs - tRef) / (1000 * 60 * 60)
      } else {
        // Fallback: assume middle element is observation
        const midMs = new Date(sorted[Math.floor(sorted.length / 2)]).getTime()
        deltaHours = (tMs - midMs) / (1000 * 60 * 60)
      }

      let direction: 'HISTORICAL' | 'OBSERVATION' | 'FORECAST' = 'OBSERVATION'
      let label = 'T_SAR (0.0h)'

      if (Math.abs(deltaHours) < 0.05) {
        direction = 'OBSERVATION'
        label = 'T_SAR (Radar Acquisition)'
      } else if (deltaHours < 0) {
        direction = 'HISTORICAL'
        label = `${deltaHours.toFixed(1)}h (Origin Search)`
      } else {
        direction = 'FORECAST'
        label = `+${deltaHours.toFixed(1)}h (Lagrangian Spread)`
      }

      return {
        index: idx,
        isoString: iso,
        deltaHours,
        label,
        direction,
      }
    })
  }, [driftGeoJson, acquisitionTime])

  // Current active step index
  const currentIndex = useMemo(() => {
    if (!activeTimestamp || timeSteps.length === 0) {
      // Default to the observation point (delta closest to 0)
      let closestIdx = 0
      let minDiff = Infinity
      timeSteps.forEach((step, idx) => {
        const diff = Math.abs(step.deltaHours)
        if (diff < minDiff) {
          minDiff = diff
          closestIdx = idx
        }
      })
      return closestIdx
    }

    const idx = timeSteps.findIndex((s) => s.isoString === activeTimestamp)
    return idx >= 0 ? idx : 0
  }, [activeTimestamp, timeSteps])

  // Notify parent of initial selection
  useEffect(() => {
    if (timeSteps.length > 0 && !activeTimestamp) {
      onTimeChange(timeSteps[currentIndex])
    }
  }, [timeSteps, activeTimestamp, currentIndex, onTimeChange])

  // Playback timer animation
  useEffect(() => {
    if (!isPlaying || timeSteps.length <= 1) return

    const intervalMs = Math.max(100, Math.floor(400 / playbackSpeed))
    const timer = setInterval(() => {
      const nextIdx = (currentIndex + 1) % timeSteps.length
      onTimeChange(timeSteps[nextIdx])
    }, intervalMs)

    return () => clearInterval(timer)
  }, [isPlaying, currentIndex, timeSteps, playbackSpeed, onTimeChange])

  if (timeSteps.length === 0) {
    return (
      <div className="bg-slate-950/90 border-t border-slate-800 p-2 text-center text-slate-500 font-mono text-[11px]">
        No trajectory time steps available for active investigation
      </div>
    )
  }

  const activeStep = timeSteps[currentIndex] || timeSteps[0]

  const handleSliderChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const nextIdx = parseInt(e.target.value, 10)
    onTimeChange(timeSteps[nextIdx])
  }

  const handleStep = (direction: -1 | 1) => {
    const nextIdx = Math.max(0, Math.min(timeSteps.length - 1, currentIndex + direction))
    onTimeChange(timeSteps[nextIdx])
  }

  const handleJumpToObs = () => {
    let closestIdx = 0
    let minDiff = Infinity
    timeSteps.forEach((step, idx) => {
      const diff = Math.abs(step.deltaHours)
      if (diff < minDiff) {
        minDiff = diff
        closestIdx = idx
      }
    })
    onTimeChange(timeSteps[closestIdx])
  }

  return (
    <div className="bg-slate-950/95 border-t border-slate-800/80 px-4 py-2.5 font-mono text-xs select-none">
      <div className="flex flex-wrap items-center justify-between gap-3">
        {/* Playback Controls & Timestamp Readout */}
        <div className="flex items-center gap-2">
          {/* Play/Pause Button */}
          <button
            type="button"
            onClick={() => setIsPlaying(!isPlaying)}
            className={`px-2.5 py-1 rounded font-bold cursor-pointer transition-colors flex items-center gap-1.5 ${
              isPlaying
                ? 'bg-amber-500 hover:bg-amber-400 text-slate-950'
                : 'bg-sky-600 hover:bg-sky-500 text-slate-950'
            }`}
            title={isPlaying ? 'Pause Simulation' : 'Play Drift Advection'}
          >
            <span>{isPlaying ? '⏸' : '▶'}</span>
            <span className="text-[11px]">{isPlaying ? 'PAUSE' : 'PLAY'}</span>
          </button>

          {/* Step Back / Step Forward */}
          <button
            type="button"
            onClick={() => handleStep(-1)}
            disabled={currentIndex === 0}
            className="p-1 px-2 rounded bg-slate-800 hover:bg-slate-700 text-slate-300 disabled:opacity-30 cursor-pointer text-[11px]"
            title="Step Backward"
          >
            ◀
          </button>
          <button
            type="button"
            onClick={() => handleStep(1)}
            disabled={currentIndex === timeSteps.length - 1}
            className="p-1 px-2 rounded bg-slate-800 hover:bg-slate-700 text-slate-300 disabled:opacity-30 cursor-pointer text-[11px]"
            title="Step Forward"
          >
            ▶
          </button>

          {/* Jump to Radar Observation */}
          <button
            type="button"
            onClick={handleJumpToObs}
            className="px-2 py-1 rounded bg-slate-900 border border-slate-700 hover:bg-slate-800 text-sky-400 text-[10px] cursor-pointer"
            title="Reset slider to SAR radar observation timestamp (T_SAR)"
          >
            T_SAR (0h)
          </button>

          {/* Speed Selector */}
          <div className="flex items-center gap-1 bg-slate-900 border border-slate-800 rounded px-1.5 py-0.5 text-[10px]">
            <span className="text-slate-500">Speed:</span>
            {[1, 2, 5].map((spd) => (
              <button
                key={spd}
                type="button"
                onClick={() => setPlaybackSpeed(spd)}
                className={`px-1 rounded cursor-pointer ${
                  playbackSpeed === spd ? 'bg-sky-950 text-sky-300 font-bold' : 'text-slate-400'
                }`}
              >
                {spd}x
              </button>
            ))}
          </div>
        </div>

        {/* Current Active Step Badge */}
        <div className="flex items-center gap-3">
          <div
            className={`px-2.5 py-1 rounded border text-[11px] font-bold flex items-center gap-1.5 ${
              activeStep.direction === 'HISTORICAL'
                ? 'bg-amber-950/70 border-amber-800 text-amber-300'
                : activeStep.direction === 'FORECAST'
                ? 'bg-cyan-950/70 border-cyan-800 text-cyan-300'
                : 'bg-emerald-950/70 border-emerald-800 text-emerald-300'
            }`}
          >
            <span>
              {activeStep.direction === 'HISTORICAL'
                ? '⏳ Backward Origin:'
                : activeStep.direction === 'FORECAST'
                ? '🌊 Forward Spread:'
                : '🎯 Radar Snapshot:'}
            </span>
            <span>{activeStep.label}</span>
          </div>

          <div className="text-slate-400 text-[10px] hidden sm:block">
            {activeStep.isoString.replace('T', ' ').replace('+00:00', ' UTC')}
          </div>
        </div>
      </div>

      {/* Timeline Slider with Range Markers */}
      <div className="mt-2 flex items-center gap-3">
        <span className="text-[10px] text-amber-400 font-bold w-12 text-left">
          {timeSteps[0]?.deltaHours.toFixed(1)}h
        </span>

        <div className="relative flex-1 flex items-center">
          <input
            type="range"
            min="0"
            max={timeSteps.length - 1}
            step="1"
            value={currentIndex}
            onChange={handleSliderChange}
            className="w-full accent-sky-400 h-1.5 bg-slate-800 rounded-lg cursor-pointer"
          />
        </div>

        <span className="text-[10px] text-cyan-400 font-bold w-12 text-right">
          +{timeSteps[timeSteps.length - 1]?.deltaHours.toFixed(1)}h
        </span>
      </div>

      {/* Truthful Scientific Attribution Caption */}
      <div className="mt-1 flex justify-between text-[10px] text-slate-500">
        <span>Step {currentIndex + 1} of {timeSteps.length} discrete Lagrangian RK2 advection timestamps</span>
        <span>Numerical current advection with wind leeway • Presumption of innocence preserved</span>
      </div>
    </div>
  )
}
