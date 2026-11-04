/**
 * Geospatial projection, coordinate conversion, and tactical grid math.
 * Standard Equirectangular / Web Mercator transforms for Sentinel Eye.
 * Strictly zero external dependencies.
 */

import { SceneBoundingBox } from '../types'

export interface Point2D {
  x: number
  y: number
}

export interface LonLat {
  lon: number
  lat: number
}

export interface ViewportTransform {
  width: number
  height: number
  zoom: number
  pan: Point2D
}

export interface GraticuleLine {
  type: 'meridian' | 'parallel'
  value: number // lon or lat
  label: string
  points: Point2D[]
}

export interface RangeRing {
  radiusKm: number
  center: Point2D
  pixelRadius: number
  label: string
}

/**
 * Projects a geographic (lon, lat) coordinate to unzoomed base pixel space [0..width, 0..height]
 * using the scene bounding box.
 * Note: Longitude maps to X (left to right), Latitude maps to Y (top to bottom, inverted).
 */
export function projectLonLat(
  lon: number,
  lat: number,
  bbox: SceneBoundingBox,
  width: number,
  height: number
): Point2D {
  const lonSpan = bbox.max_lon - bbox.min_lon
  const latSpan = bbox.max_lat - bbox.min_lat

  if (lonSpan === 0 || latSpan === 0) {
    return { x: width / 2, y: height / 2 }
  }

  const x = ((lon - bbox.min_lon) / lonSpan) * width
  const y = ((bbox.max_lat - lat) / latSpan) * height // Invert latitude: max_lat is top (y=0)

  return { x, y }
}

/**
 * Converts unzoomed base pixel space [0..width, 0..height] back to geographic (lon, lat).
 */
export function unprojectScreen(
  x: number,
  y: number,
  bbox: SceneBoundingBox,
  width: number,
  height: number
): LonLat {
  const lonSpan = bbox.max_lon - bbox.min_lon
  const latSpan = bbox.max_lat - bbox.min_lat

  const lon = bbox.min_lon + (x / width) * lonSpan
  const lat = bbox.max_lat - (y / height) * latSpan

  return { lon, lat }
}

/**
 * Transforms an unzoomed base coordinate (px, py) to the current canvas/screen coordinate
 * applying active zoom and pan.
 */
export function applyViewportTransform(
  basePt: Point2D,
  transform: ViewportTransform
): Point2D {
  const { width, height, zoom, pan } = transform
  const screenX = (basePt.x - width / 2) * zoom + width / 2 + pan.x
  const screenY = (basePt.y - height / 2) * zoom + height / 2 + pan.y
  return { x: screenX, y: screenY }
}

/**
 * Inverts the active zoom and pan transform from screen coordinates back to base coordinates.
 */
export function invertViewportTransform(
  screenPt: Point2D,
  transform: ViewportTransform
): Point2D {
  const { width, height, zoom, pan } = transform
  const baseX = (screenPt.x - width / 2 - pan.x) / zoom + width / 2
  const baseY = (screenPt.y - height / 2 - pan.y) / zoom + height / 2
  return { x: baseX, y: baseY }
}

/**
 * Converts screen cursor coordinates directly to geographic (lon, lat).
 */
export function screenToLonLat(
  screenX: number,
  screenY: number,
  bbox: SceneBoundingBox,
  transform: ViewportTransform
): LonLat {
  const basePt = invertViewportTransform({ x: screenX, y: screenY }, transform)
  return unprojectScreen(basePt.x, basePt.y, bbox, transform.width, transform.height)
}

/**
 * Calculates Great-Circle distance between two coordinates in kilometers using Haversine formula.
 */
export function haversineDistanceKm(
  lon1: number,
  lat1: number,
  lon2: number,
  lat2: number
): number {
  const R = 6371.0 // Earth radius in km
  const dLat = ((lat2 - lat1) * Math.PI) / 180
  const dLon = ((lon2 - lon1) * Math.PI) / 180
  const a =
    Math.sin(dLat / 2) * Math.sin(dLat / 2) +
    Math.cos((lat1 * Math.PI) / 180) *
      Math.cos((lat2 * Math.PI) / 180) *
      Math.sin(dLon / 2) *
      Math.sin(dLon / 2)
  const c = 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a))
  return R * c
}

/**
 * Converts a distance in kilometers to screen pixels at the given center latitude.
 */
export function kmToPixels(
  km: number,
  _centerLat: number,
  bbox: SceneBoundingBox,
  transform: ViewportTransform
): number {
  const latSpan = bbox.max_lat - bbox.min_lat
  if (latSpan === 0) return 10

  // 1 degree latitude is approx 111.132 km
  const totalHeightKm = latSpan * 111.132
  const pixelsPerKm = (transform.height / totalHeightKm) * transform.zoom
  return km * pixelsPerKm
}

/**
 * Formats decimal degrees to a human-readable string with hemisphere notation.
 */
export function formatCoordinates(lon: number, lat: number, mode: 'dd' | 'dms' = 'dd'): string {
  if (mode === 'dd') {
    const latHemi = lat >= 0 ? 'N' : 'S'
    const lonHemi = lon >= 0 ? 'E' : 'W'
    return `${Math.abs(lat).toFixed(4)}° ${latHemi}, ${Math.abs(lon).toFixed(4)}° ${lonHemi}`
  }

  // DMS format
  const toDms = (deg: number) => {
    const abs = Math.abs(deg)
    const d = Math.floor(abs)
    const minFloat = (abs - d) * 60
    const m = Math.floor(minFloat)
    const s = ((minFloat - m) * 60).toFixed(1)
    return `${d}°${m.toString().padStart(2, '0')}'${s.padStart(4, '0')}"`
  }

  const latStr = `${toDms(lat)}${lat >= 0 ? 'N' : 'S'}`
  const lonStr = `${toDms(lon)}${lon >= 0 ? 'E' : 'W'}`
  return `${latStr}  ${lonStr}`
}

/**
 * Generates graticule grid lines (parallels and meridians) across the active bounding box.
 */
export function generateGraticule(
  bbox: SceneBoundingBox,
  transform: ViewportTransform,
  targetSteps = 5
): GraticuleLine[] {
  const lines: GraticuleLine[] = []

  const latSpan = bbox.max_lat - bbox.min_lat
  const lonSpan = bbox.max_lon - bbox.min_lon

  if (latSpan <= 0 || lonSpan <= 0) return lines

  // Determine suitable step size in degrees (0.01, 0.02, 0.05, 0.1, 0.2, etc.)
  const rawStep = Math.max(latSpan, lonSpan) / targetSteps
  const magnitude = Math.pow(10, Math.floor(Math.log10(rawStep)))
  let step = magnitude
  if (rawStep / magnitude > 5) step = 5 * magnitude
  else if (rawStep / magnitude > 2) step = 2 * magnitude

  // Parallels (horizontal lines of constant latitude)
  const firstLat = Math.ceil(bbox.min_lat / step) * step
  for (let lat = firstLat; lat <= bbox.max_lat; lat += step) {
    const p1 = applyViewportTransform(
      projectLonLat(bbox.min_lon, lat, bbox, transform.width, transform.height),
      transform
    )
    const p2 = applyViewportTransform(
      projectLonLat(bbox.max_lon, lat, bbox, transform.width, transform.height),
      transform
    )

    lines.push({
      type: 'parallel',
      value: lat,
      label: `${lat.toFixed(3)}°${lat >= 0 ? 'N' : 'S'}`,
      points: [p1, p2],
    })
  }

  // Meridians (vertical lines of constant longitude)
  const firstLon = Math.ceil(bbox.min_lon / step) * step
  for (let lon = firstLon; lon <= bbox.max_lon; lon += step) {
    const p1 = applyViewportTransform(
      projectLonLat(lon, bbox.min_lat, bbox, transform.width, transform.height),
      transform
    )
    const p2 = applyViewportTransform(
      projectLonLat(lon, bbox.max_lat, bbox, transform.width, transform.height),
      transform
    )

    lines.push({
      type: 'meridian',
      value: lon,
      label: `${lon.toFixed(3)}°${lon >= 0 ? 'E' : 'W'}`,
      points: [p1, p2],
    })
  }

  return lines
}

/**
 * Generates concentric nautical range rings around an anchor coordinate (e.g. oil spill centroid).
 */
export function generateRangeRings(
  centerLonLat: LonLat,
  radiiKm: number[],
  bbox: SceneBoundingBox,
  transform: ViewportTransform
): RangeRing[] {
  const baseCenter = projectLonLat(
    centerLonLat.lon,
    centerLonLat.lat,
    bbox,
    transform.width,
    transform.height
  )
  const screenCenter = applyViewportTransform(baseCenter, transform)

  return radiiKm.map((r) => {
    const pxRadius = kmToPixels(r, centerLonLat.lat, bbox, transform)
    return {
      radiusKm: r,
      center: screenCenter,
      pixelRadius: pxRadius,
      label: `${r.toFixed(1)} km`,
    }
  })
}
