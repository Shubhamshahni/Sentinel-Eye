/**
 * Centralized API Client Service for Sentinel Eye (P-Senti).
 * Communicates directly with Phase 6 FastAPI backend endpoints under /api/v1.
 */

import {
  GeoJsonFeatureCollection,
  HealthResponse,
  InvestigationCreateRequest,
  InvestigationDetailResponse,
  InvestigationListResponse,
  SceneDetailResponse,
  SceneListResponse,
  StandardErrorResponse,
} from '../types'

const BASE_URL = '/api/v1'

export class ApiError extends Error {
  public status: number
  public code?: string
  public details?: Record<string, unknown>

  constructor(status: number, message: string, code?: string, details?: Record<string, unknown>) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.details = details
  }
}

/**
 * Handle HTTP response and parse JSON or raise descriptive ApiError.
 */
async function handleResponse<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let errorMessage = `HTTP error ${res.status}: ${res.statusText}`
    let errorCode: string | undefined
    let errorDetails: Record<string, unknown> | undefined

    try {
      const data = await res.json()
      if (data && typeof data === 'object') {
        if ('error' in data && data.error && typeof data.error === 'object') {
          const errWrapper = data as StandardErrorResponse
          errorMessage = errWrapper.error.message || errorMessage
          errorCode = errWrapper.error.code
          errorDetails = errWrapper.error.details
        } else if ('detail' in data) {
          // Standard FastAPI detail (string or array of validation errors)
          if (typeof data.detail === 'string') {
            errorMessage = data.detail
          } else if (Array.isArray(data.detail)) {
            errorMessage = data.detail.map((d: { msg?: string }) => d.msg || JSON.stringify(d)).join('; ')
          }
        }
      }
    } catch {
      // response wasn't JSON, retain statusText
    }

    throw new ApiError(res.status, errorMessage, errorCode, errorDetails)
  }

  return res.json() as Promise<T>
}

// ----------------------------------------------------------------------
// System Health
// ----------------------------------------------------------------------

export async function getHealth(): Promise<HealthResponse> {
  const res = await fetch(`${BASE_URL}/health`, {
    headers: { Accept: 'application/json' },
  })
  return handleResponse<HealthResponse>(res)
}

// ----------------------------------------------------------------------
// SAR Scenarios
// ----------------------------------------------------------------------

export async function getScenes(): Promise<SceneListResponse> {
  const res = await fetch(`${BASE_URL}/scenes`, {
    headers: { Accept: 'application/json' },
  })
  return handleResponse<SceneListResponse>(res)
}

export async function getScene(sceneId: string): Promise<SceneDetailResponse> {
  const res = await fetch(`${BASE_URL}/scenes/${encodeURIComponent(sceneId)}`, {
    headers: { Accept: 'application/json' },
  })
  return handleResponse<SceneDetailResponse>(res)
}

export function getScenePreviewUrl(sceneId: string): string {
  return `${BASE_URL}/scenes/${encodeURIComponent(sceneId)}/preview`
}

// ----------------------------------------------------------------------
// Investigations Lifecycle
// ----------------------------------------------------------------------

export interface ListInvestigationsParams {
  limit?: number
  offset?: number
  status?: string
  scene_id?: string
}

export async function listInvestigations(
  params: ListInvestigationsParams = {}
): Promise<InvestigationListResponse> {
  const searchParams = new URLSearchParams()
  if (params.limit !== undefined) searchParams.set('limit', String(params.limit))
  if (params.offset !== undefined) searchParams.set('offset', String(params.offset))
  if (params.status) searchParams.set('status', params.status)
  if (params.scene_id) searchParams.set('scene_id', params.scene_id)

  const query = searchParams.toString()
  const url = `${BASE_URL}/investigations${query ? `?${query}` : ''}`
  const res = await fetch(url, {
    headers: { Accept: 'application/json' },
  })
  return handleResponse<InvestigationListResponse>(res)
}

export async function getInvestigation(
  investigationId: string
): Promise<InvestigationDetailResponse> {
  const res = await fetch(`${BASE_URL}/investigations/${encodeURIComponent(investigationId)}`, {
    headers: { Accept: 'application/json' },
  })
  return handleResponse<InvestigationDetailResponse>(res)
}

export async function runInvestigation(
  req: InvestigationCreateRequest
): Promise<InvestigationDetailResponse> {
  const res = await fetch(`${BASE_URL}/investigations/run`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'application/json',
    },
    body: JSON.stringify(req),
  })
  return handleResponse<InvestigationDetailResponse>(res)
}

export async function getInvestigationLayer(
  investigationId: string,
  layerName: string
): Promise<GeoJsonFeatureCollection> {
  const res = await fetch(
    `${BASE_URL}/investigations/${encodeURIComponent(investigationId)}/layers/${encodeURIComponent(layerName)}`,
    {
      headers: { Accept: 'application/geo+json' },
    }
  )
  return handleResponse<GeoJsonFeatureCollection>(res)
}

export function getInvestigationImageUrl(
  investigationId: string,
  imageName: 'preview' | 'detection_overlay' | string
): string {
  return `${BASE_URL}/investigations/${encodeURIComponent(investigationId)}/images/${encodeURIComponent(imageName)}`
}

export function getInvestigationPdfReportUrl(
  investigationId: string,
  forceRecompute: boolean = false
): string {
  const query = forceRecompute ? '?force_recompute=true' : ''
  return `${BASE_URL}/investigations/${encodeURIComponent(investigationId)}/report.pdf${query}`
}

export async function deleteInvestigation(
  investigationId: string
): Promise<{ deleted: boolean; investigation_id: string; message: string }> {
  const res = await fetch(`${BASE_URL}/investigations/${encodeURIComponent(investigationId)}`, {
    method: 'DELETE',
    headers: { Accept: 'application/json' },
  })
  return handleResponse<{ deleted: boolean; investigation_id: string; message: string }>(res)
}
