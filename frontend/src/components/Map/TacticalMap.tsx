import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  GeoJsonFeature,
  GeoJsonFeatureCollection,
  InvestigationDetailResponse,
  SceneBoundingBox,
  SceneDetailResponse,
} from '../../types'
import {
  applyViewportTransform,
  formatCoordinates,
  generateGraticule,
  generateRangeRings,
  kmToPixels,
  Point2D,
  projectLonLat,
  screenToLonLat,
  ViewportTransform,
} from '../../utils/geo'
import { LayerVisibilityState } from './LayerControls'
import { TimeStepInfo } from './TimeScrubber'

interface TacticalMapProps {
  scene: SceneDetailResponse | null
  investigation: InvestigationDetailResponse | null
  spillsGeoJson: GeoJsonFeatureCollection | null
  correlatedGeoJson: GeoJsonFeatureCollection | null
  darkVesselsGeoJson: GeoJsonFeatureCollection | null
  driftGeoJson: GeoJsonFeatureCollection | null
  sourceCompatibilityGeoJson: GeoJsonFeatureCollection | null
  layerState: LayerVisibilityState
  activeTimeStep: TimeStepInfo | null
  selectedFeatureId: string | null
  onSelectFeature: (featureId: string | null, featureType?: string, properties?: Record<string, unknown>) => void
}

export const TacticalMap: React.FC<TacticalMapProps> = ({
  scene,
  investigation,
  spillsGeoJson,
  correlatedGeoJson,
  darkVesselsGeoJson,
  driftGeoJson,
  sourceCompatibilityGeoJson,
  layerState,
  activeTimeStep,
  selectedFeatureId,
  onSelectFeature,
}) => {
  const containerRef = useRef<HTMLDivElement>(null)
  const [dimensions, setDimensions] = useState<{ width: number; height: number }>({
    width: 800,
    height: 600,
  })

  // Viewport navigation state (zoom & pan)
  const [zoom, setZoom] = useState<number>(1.0)
  const [pan, setPan] = useState<Point2D>({ x: 0, y: 0 })
  const [isDragging, setIsDragging] = useState<boolean>(false)
  const [dragStart, setDragStart] = useState<Point2D>({ x: 0, y: 0 })

  // Cursor coordinates
  const [cursorGeo, setCursorGeo] = useState<{ lon: number; lat: number } | null>(null)

  // Measure container dimensions
  useEffect(() => {
    const updateSize = () => {
      if (containerRef.current) {
        const rect = containerRef.current.getBoundingClientRect()
        setDimensions({
          width: Math.max(400, Math.floor(rect.width)),
          height: Math.max(350, Math.floor(rect.height)),
        })
      }
    }

    updateSize()
    window.addEventListener('resize', updateSize)
    return () => window.removeEventListener('resize', updateSize)
  }, [])

  // Scene Bounding Box (fallback to standard Malacca bounds if not yet loaded)
  const bbox = useMemo<SceneBoundingBox>(() => {
    if (investigation?.pdf_ready_data?.metadata?.bbox) {
      return investigation.pdf_ready_data.metadata.bbox
    }
    if (scene?.bbox) {
      return scene.bbox
    }
    // Fallback canonical Strait of Malacca bounding box
    return {
      min_lat: 1.23,
      max_lat: 1.28,
      min_lon: 103.82,
      max_lon: 103.87,
    }
  }, [investigation, scene])

  // Active Viewport Transform
  const transform = useMemo<ViewportTransform>(() => {
    return {
      width: dimensions.width,
      height: dimensions.height,
      zoom,
      pan,
    }
  }, [dimensions, zoom, pan])

  // Reset view to 1x zoom and 0 pan
  const handleResetView = () => {
    setZoom(1.0)
    setPan({ x: 0, y: 0 })
  }

  // Zoom In / Out
  const handleZoom = (delta: number) => {
    setZoom((prev) => Math.max(0.7, Math.min(8.0, prev + delta)))
  }

  // Pan handlers
  const handleMouseDown = (e: React.MouseEvent) => {
    if (e.button !== 0) return // Left click only
    setIsDragging(true)
    setDragStart({ x: e.clientX - pan.x, y: e.clientY - pan.y })
  }

  const handleMouseMove = (e: React.MouseEvent) => {
    if (!containerRef.current) return
    const rect = containerRef.current.getBoundingClientRect()
    const screenX = e.clientX - rect.left
    const screenY = e.clientY - rect.top

    // Update cursor geographic coordinates
    const geo = screenToLonLat(screenX, screenY, bbox, transform)
    setCursorGeo(geo)

    if (isDragging) {
      setPan({
        x: e.clientX - dragStart.x,
        y: e.clientY - dragStart.y,
      })
    }
  }

  const handleMouseUp = () => {
    setIsDragging(false)
  }

  // Scroll wheel zoom centered on cursor
  const handleWheel = (e: React.WheelEvent) => {
    e.preventDefault()
    const zoomFactor = e.deltaY < 0 ? 1.15 : 0.85
    const newZoom = Math.max(0.7, Math.min(8.0, zoom * zoomFactor))
    setZoom(newZoom)
  }

  // Geographic helpers
  const project = useCallback(
    (lon: number, lat: number): Point2D => {
      const base = projectLonLat(lon, lat, bbox, dimensions.width, dimensions.height)
      return applyViewportTransform(base, transform)
    },
    [bbox, dimensions, transform]
  )

  // Graticule & Range Rings
  const graticuleLines = useMemo(() => {
    if (!layerState.showGraticule) return []
    return generateGraticule(bbox, transform)
  }, [bbox, transform, layerState.showGraticule])

  // Center coordinate for range rings (first spill centroid or scene center)
  const rangeRings = useMemo(() => {
    if (!layerState.showRangeRings) return []

    let centerLon = (bbox.min_lon + bbox.max_lon) / 2
    let centerLat = (bbox.min_lat + bbox.max_lat) / 2

    // Check if spill feature has a centroid
    if (spillsGeoJson && spillsGeoJson.features.length > 0) {
      const firstSpill = spillsGeoJson.features[0]
      if (firstSpill.properties && firstSpill.properties.centroid) {
        centerLon = firstSpill.properties.centroid.lon
        centerLat = firstSpill.properties.centroid.lat
      }
    }

    return generateRangeRings({ lon: centerLon, lat: centerLat }, [0.5, 1.0, 2.0], bbox, transform)
  }, [bbox, transform, spillsGeoJson, layerState.showRangeRings])

  // SAR Raster Underlay Bounds in Screen Coordinates
  const rasterScreenBounds = useMemo(() => {
    const topLeft = project(bbox.min_lon, bbox.max_lat)
    const bottomRight = project(bbox.max_lon, bbox.min_lat)
    return {
      x: topLeft.x,
      y: topLeft.y,
      width: bottomRight.x - topLeft.x,
      height: bottomRight.y - topLeft.y,
    }
  }, [bbox, project])

  // Raster Image URL
  const rasterUrl = useMemo(() => {
    if (layerState.rasterMode === 'off' || !investigation) return null
    return `/api/v1/investigations/${investigation.id}/images/${layerState.rasterMode}`
  }, [investigation, layerState.rasterMode])

  // Simulated Advection Active Marker
  const activeAdvectedPoint = useMemo<Point2D | null>(() => {
    if (!activeTimeStep || !driftGeoJson) return null

    // Find the trajectory line that contains the active timestamp
    for (const feat of driftGeoJson.features) {
      if (
        feat.geometry.type === 'LineString' &&
        feat.properties &&
        Array.isArray(feat.properties.timestamps) &&
        Array.isArray(feat.geometry.coordinates)
      ) {
        const idx = feat.properties.timestamps.indexOf(activeTimeStep.isoString)
        if (idx >= 0 && idx < feat.geometry.coordinates.length) {
          const coord = feat.geometry.coordinates[idx]
          return project(coord[0], coord[1])
        }
      }
    }
    return null
  }, [activeTimeStep, driftGeoJson, project])

  // Scale bar width in pixels (1 km)
  const scaleBarPx = useMemo(() => {
    return kmToPixels(1.0, (bbox.min_lat + bbox.max_lat) / 2, bbox, transform)
  }, [bbox, transform])

  return (
    <div
      ref={containerRef}
      onMouseDown={handleMouseDown}
      onMouseMove={handleMouseMove}
      onMouseUp={handleMouseUp}
      onMouseLeave={handleMouseUp}
      onWheel={handleWheel}
      className={`relative w-full h-full min-h-[500px] bg-slate-950 overflow-hidden select-none cursor-${
        isDragging ? 'grabbing' : 'crosshair'
      }`}
    >
      <svg
        width={dimensions.width}
        height={dimensions.height}
        className="absolute inset-0 w-full h-full"
      >
        <defs>
          {/* Neon Glow Filters */}
          <filter id="glow-cyan" x="-20%" y="-20%" width="140%" height="140%">
            <feGaussianBlur stdDeviation="3" result="blur" />
            <feComposite in="SourceGraphic" in2="blur" operator="over" />
          </filter>
          <filter id="glow-amber" x="-20%" y="-20%" width="140%" height="140%">
            <feGaussianBlur stdDeviation="3" result="blur" />
            <feComposite in="SourceGraphic" in2="blur" operator="over" />
          </filter>
          <filter id="glow-red" x="-20%" y="-20%" width="140%" height="140%">
            <feGaussianBlur stdDeviation="4" result="blur" />
            <feComposite in="SourceGraphic" in2="blur" operator="over" />
          </filter>

          {/* Graticule Grid Pattern */}
          <pattern id="grid-pattern" width="40" height="40" patternUnits="userSpaceOnUse">
            <path d="M 40 0 L 0 0 0 40" fill="none" stroke="rgba(51, 65, 85, 0.25)" strokeWidth="0.5" />
          </pattern>
        </defs>

        {/* 1. Base Tactical Grid */}
        <rect width="100%" height="100%" fill="url(#grid-pattern)" />

        {/* 2. SAR Radar Raster Underlay */}
        {rasterUrl && (
          <image
            href={rasterUrl}
            x={rasterScreenBounds.x}
            y={rasterScreenBounds.y}
            width={rasterScreenBounds.width}
            height={rasterScreenBounds.height}
            opacity={layerState.rasterOpacity / 100}
            preserveAspectRatio="none"
            style={{ imageRendering: 'pixelated' }}
          />
        )}

        {/* 3. Nautical Graticule Lines (Parallels & Meridians) */}
        {graticuleLines.map((line, idx) => (
          <g key={`grat-${line.type}-${idx}`}>
            <line
              x1={line.points[0].x}
              y1={line.points[0].y}
              x2={line.points[1].x}
              y2={line.points[1].y}
              stroke="rgba(148, 163, 184, 0.3)"
              strokeWidth="0.75"
              strokeDasharray="4 4"
            />
            {line.type === 'parallel' && (
              <text
                x={10}
                y={line.points[0].y - 3}
                fill="rgba(148, 163, 184, 0.6)"
                fontSize="9"
                fontFamily="monospace"
              >
                {line.label}
              </text>
            )}
            {line.type === 'meridian' && (
              <text
                x={line.points[0].x + 3}
                y={dimensions.height - 10}
                fill="rgba(148, 163, 184, 0.6)"
                fontSize="9"
                fontFamily="monospace"
              >
                {line.label}
              </text>
            )}
          </g>
        ))}

        {/* 4. Nautical Range Rings */}
        {rangeRings.map((ring, idx) => (
          <g key={`ring-${idx}`}>
            <circle
              cx={ring.center.x}
              cy={ring.center.y}
              r={ring.pixelRadius}
              fill="none"
              stroke="rgba(56, 189, 248, 0.25)"
              strokeWidth="1"
              strokeDasharray="3 3"
            />
            <text
              x={ring.center.x + ring.pixelRadius + 4}
              y={ring.center.y - 2}
              fill="rgba(56, 189, 248, 0.6)"
              fontSize="9"
              fontFamily="monospace"
            >
              {ring.label}
            </text>
          </g>
        ))}

        {/* 5. Backward Origin Uncertainty Envelopes (Possible Source-Origin Regions) */}
        {layerState.showOriginCones &&
          driftGeoJson?.features
            ?.filter(
              (f) =>
                f.geometry.type === 'Polygon' &&
                f.properties &&
                f.properties.label === 'POSSIBLE_SOURCE_ORIGIN_REGION'
            )
            .map((feat, idx) => {
              const coords: number[][] = feat.geometry.coordinates[0] || []
              const ptsStr = coords.map((c) => {
                const pt = project(c[0], c[1])
                return `${pt.x},${pt.y}`
              }).join(' ')

              const isHighlighted =
                activeTimeStep &&
                activeTimeStep.direction === 'HISTORICAL' &&
                feat.properties.lookback_hours &&
                Math.abs(feat.properties.lookback_hours - Math.abs(activeTimeStep.deltaHours)) < 0.2

              return (
                <g key={`origin-cone-${idx}`}>
                  <polygon
                    points={ptsStr}
                    fill={isHighlighted ? 'rgba(245, 158, 11, 0.4)' : 'rgba(245, 158, 11, 0.18)'}
                    stroke={isHighlighted ? '#fbbf24' : '#f59e0b'}
                    strokeWidth={isHighlighted ? 2.5 : 1.5}
                    strokeDasharray="4 2"
                    filter={isHighlighted ? 'url(#glow-amber)' : undefined}
                    className="cursor-pointer transition-all"
                    onClick={(e) => {
                      e.stopPropagation()
                      onSelectFeature(`ORIGIN_CONE_${idx}`, 'POSSIBLE_SOURCE_ORIGIN_REGION', feat.properties)
                    }}
                  >
                    <title>
                      Possible Source-Origin Region (Lookback: {feat.properties.lookback_hours}h, Radius: {feat.properties.uncertainty_radius_m?.toFixed(0)}m)
                    </title>
                  </polygon>
                </g>
              )
            })}

        {/* 6. Forward & Backward Drift Trajectories */}
        {layerState.showTrajectories &&
          driftGeoJson?.features
            ?.filter((f) => f.geometry.type === 'LineString')
            .map((feat, idx) => {
              const coords: number[][] = feat.geometry.coordinates || []
              const isForward = feat.properties?.direction === 'FORWARD'
              const pathD = coords
                .map((c, i) => {
                  const pt = project(c[0], c[1])
                  return `${i === 0 ? 'M' : 'L'} ${pt.x} ${pt.y}`
                })
                .join(' ')

              return (
                <g key={`traj-line-${idx}`}>
                  <path
                    d={pathD}
                    fill="none"
                    stroke={isForward ? '#06b6d4' : '#f59e0b'}
                    strokeWidth={isForward ? 2.5 : 2}
                    strokeDasharray={isForward ? undefined : '5 3'}
                    filter={isForward ? 'url(#glow-cyan)' : 'url(#glow-amber)'}
                    className="cursor-pointer"
                    onClick={(e) => {
                      e.stopPropagation()
                      onSelectFeature(feat.properties?.trajectory_id || `TRAJ_${idx}`, 'DRIFT_TRAJECTORY', feat.properties)
                    }}
                  >
                    <title>
                      {isForward ? 'Forward Lagrangian Slick Spread' : 'Backward Deterministic Origin Advection'}
                    </title>
                  </path>
                </g>
              )
            })}

        {/* 7. Active Lagrangian Advection Simulated Particle Indicator */}
        {activeAdvectedPoint && (
          <g transform={`translate(${activeAdvectedPoint.x}, ${activeAdvectedPoint.y})`}>
            <circle
              r="14"
              fill="none"
              stroke={
                activeTimeStep?.direction === 'HISTORICAL'
                  ? '#f59e0b'
                  : activeTimeStep?.direction === 'FORECAST'
                  ? '#06b6d4'
                  : '#a855f7'
              }
              strokeWidth="1.5"
              className="animate-ping"
              opacity="0.6"
            />
            <circle
              r="6"
              fill={
                activeTimeStep?.direction === 'HISTORICAL'
                  ? '#fbbf24'
                  : activeTimeStep?.direction === 'FORECAST'
                  ? '#22d3ee'
                  : '#c084fc'
              }
              stroke="#0f172a"
              strokeWidth="2"
            />
          </g>
        )}

        {/* 8. Marine Oil Spill Footprints */}
        {layerState.showSpills &&
          spillsGeoJson?.features?.map((feat, idx) => {
            const isPolygon = feat.geometry.type === 'Polygon'
            const coordsList: number[][][] = isPolygon
              ? [feat.geometry.coordinates[0]]
              : feat.geometry.coordinates.map((poly: number[][][]) => poly[0])

            const spillId = feat.properties?.spill_id || `SPILL_${idx}`
            const isSelected = selectedFeatureId === spillId

            return (
              <g key={`spill-feat-${idx}`}>
                {coordsList.map((ring, ringIdx) => {
                  const ptsStr = ring.map((c) => {
                    const pt = project(c[0], c[1])
                    return `${pt.x},${pt.y}`
                  }).join(' ')

                  return (
                    <polygon
                      key={`ring-${ringIdx}`}
                      points={ptsStr}
                      fill={isSelected ? 'rgba(168, 85, 247, 0.55)' : 'rgba(168, 85, 247, 0.35)'}
                      stroke={isSelected ? '#f3e8ff' : '#c084fc'}
                      strokeWidth={isSelected ? 3 : 2}
                      strokeDasharray="4 2"
                      className="cursor-pointer transition-all hover:fill-purple-500/50"
                      onClick={(e) => {
                        e.stopPropagation()
                        onSelectFeature(spillId, 'OIL_SPILL', feat.properties)
                      }}
                    >
                      <title>
                        Oil Spill: {spillId} (Area: {feat.properties?.area_km2?.toFixed(2)} km²)
                      </title>
                    </polygon>
                  )
                })}
              </g>
            )
          })}

        {/* 9. Candidate Polluter Reconstructed CPA Attribution Links */}
        {sourceCompatibilityGeoJson?.features?.map((feat, idx) => {
          if (feat.properties && feat.properties.cpa_distance_km !== null) {
            // Draw link if coordinates exist
            const coords = feat.geometry.coordinates
            if (Array.isArray(coords) && coords.length >= 2) {
              const pt = project(coords[0], coords[1])
              return (
                <g key={`compat-node-${idx}`}>
                  <circle cx={pt.x} cy={pt.y} r="3" fill="#fbbf24" stroke="#0f172a" strokeWidth="1" />
                </g>
              )
            }
          }
          return null
        })}

        {/* 10. Cooperative AIS Vessels */}
        {layerState.showAisVessels &&
          correlatedGeoJson?.features?.map((feat: GeoJsonFeature, idx) => {
            const coords = feat.geometry.coordinates
            const pt = project(coords[0], coords[1])
            const vesselId = feat.properties?.vessel_id || `VESSEL_${idx}`
            const isSelected = selectedFeatureId === vesselId
            const heading = feat.properties?.heading_deg || 0

            return (
              <g
                key={`ais-vessel-${idx}`}
                transform={`translate(${pt.x}, ${pt.y})`}
                className="cursor-pointer"
                onClick={(e) => {
                  e.stopPropagation()
                  onSelectFeature(vesselId, 'COOPERATIVE_VESSEL', feat.properties)
                }}
              >
                {/* Heading Orientation Vector */}
                <line
                  x1="0"
                  y1="0"
                  x2={Math.sin((heading * Math.PI) / 180) * 16}
                  y2={-Math.cos((heading * Math.PI) / 180) * 16}
                  stroke="#10b981"
                  strokeWidth="2"
                />
                {/* Ship Icon Triangle */}
                <polygon
                  points="0,-8 6,6 -6,6"
                  transform={`rotate(${heading})`}
                  fill={isSelected ? '#34d399' : '#10b981'}
                  stroke="#064e3b"
                  strokeWidth="1.5"
                />
                {/* Selection Halo */}
                {isSelected && (
                  <circle r="14" fill="none" stroke="#38bdf8" strokeWidth="2" strokeDasharray="3 3" />
                )}
                {/* Label */}
                <text
                  x="9"
                  y="3"
                  fill="#6ee7b7"
                  fontSize="9"
                  fontFamily="monospace"
                  fontWeight="bold"
                >
                  {feat.properties?.vessel_name || `MMSI: ${feat.properties?.mmsi}`}
                </text>
              </g>
            )
          })}

        {/* 11. Dark / Unmatched Target Vessels */}
        {layerState.showDarkVessels &&
          darkVesselsGeoJson?.features?.map((feat: GeoJsonFeature, idx) => {
            const coords = feat.geometry.coordinates
            const pt = project(coords[0], coords[1])
            const vesselId = feat.properties?.vessel_id || `DARK_${idx}`
            const isSelected = selectedFeatureId === vesselId

            return (
              <g
                key={`dark-vessel-${idx}`}
                transform={`translate(${pt.x}, ${pt.y})`}
                className="cursor-pointer"
                onClick={(e) => {
                  e.stopPropagation()
                  onSelectFeature(vesselId, 'DARK_VESSEL', feat.properties)
                }}
              >
                {/* Warning Pulse Ring */}
                <circle r="12" fill="none" stroke="#ef4444" strokeWidth="1" className="animate-ping" opacity="0.75" />
                {/* Diamond Marker */}
                <polygon
                  points="0,-8 8,0 0,8 -8,0"
                  fill={isSelected ? '#f87171' : '#ef4444'}
                  stroke="#7f1d1d"
                  strokeWidth="1.5"
                  filter="url(#glow-red)"
                />
                {/* Target Identification Label */}
                <text
                  x="10"
                  y="3"
                  fill="#fca5a5"
                  fontSize="9"
                  fontFamily="monospace"
                  fontWeight="bold"
                >
                  {vesselId} [DARK]
                </text>
              </g>
            )
          })}
      </svg>

      {/* Floating Tactical Navigation Controls */}
      <div className="absolute top-3 left-3 z-20 flex flex-col gap-1.5 font-mono select-none">
        <div className="bg-slate-900/90 backdrop-blur-md border border-slate-700/80 rounded-md p-1 shadow-lg flex flex-col gap-1">
          <button
            type="button"
            onClick={() => handleZoom(0.3)}
            className="w-7 h-7 flex items-center justify-center rounded bg-slate-800 hover:bg-slate-700 text-slate-100 font-bold text-sm cursor-pointer"
            title="Zoom In (+)"
          >
            +
          </button>
          <button
            type="button"
            onClick={() => handleZoom(-0.3)}
            className="w-7 h-7 flex items-center justify-center rounded bg-slate-800 hover:bg-slate-700 text-slate-100 font-bold text-sm cursor-pointer"
            title="Zoom Out (-)"
          >
            -
          </button>
          <button
            type="button"
            onClick={handleResetView}
            className="w-7 h-7 flex items-center justify-center rounded bg-slate-800 hover:bg-slate-700 text-sky-400 font-bold text-[10px] cursor-pointer"
            title="Reset Zoom & Pan"
          >
            1x
          </button>
        </div>

        {/* Tactical Coordinates HUD */}
        <div className="bg-slate-900/90 backdrop-blur-md border border-slate-700/80 rounded-md p-2 shadow-lg text-[10px] text-slate-300 space-y-1">
          <div>
            <span className="text-slate-500 block uppercase tracking-wider text-[8px]">Cursor Coords</span>
            <span className="font-bold text-sky-400">
              {cursorGeo ? formatCoordinates(cursorGeo.lon, cursorGeo.lat, 'dd') : '0.0000° N, 0.0000° E'}
            </span>
          </div>
          <div>
            <span className="text-slate-500 block uppercase tracking-wider text-[8px]">DMS</span>
            <span className="text-slate-400 text-[9px]">
              {cursorGeo ? formatCoordinates(cursorGeo.lon, cursorGeo.lat, 'dms') : 'N/A'}
            </span>
          </div>
          <div className="text-slate-500 text-[9px] pt-1 border-t border-slate-800">
            Zoom: <span className="text-slate-200">{zoom.toFixed(1)}x</span> • Drag to Pan
          </div>
        </div>
      </div>

      {/* Floating Scale Bar (Bottom Left) */}
      <div className="absolute bottom-3 left-3 z-20 font-mono text-[10px] select-none bg-slate-900/80 backdrop-blur-md border border-slate-800 rounded px-2.5 py-1 text-slate-400">
        <div className="flex items-center gap-2">
          <span>Scale:</span>
          <div className="flex flex-col items-center">
            <div
              className="h-1 bg-sky-400 border-x border-slate-100"
              style={{ width: `${Math.max(20, Math.min(120, scaleBarPx))}px` }}
            />
            <span className="text-[9px] text-slate-300 mt-0.5">1.0 km</span>
          </div>
        </div>
      </div>

      {/* Synthetic Demonstration Watermark (Bottom Right) */}
      <div className="absolute bottom-3 right-3 z-10 pointer-events-none font-mono text-[10px] text-slate-600 tracking-wider uppercase">
        SENTINEL EYE • SYNTHETIC SAR SIMULATION
      </div>
    </div>
  )
}
