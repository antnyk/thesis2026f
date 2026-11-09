// Calls to the backend API (FastAPI on Cloud Run). The types match the backend's response models
import type { FeatureCollection, MultiLineString } from 'geojson'
import type { BusynessLabel } from './styles/colors'

// The API's address: VITE_API_URL in .env, the Cloud Run service by default
export const API_URL = import.meta.env.VITE_API_URL ?? 'https://metro-api-w6cs4dlznq-an.a.run.app'

// GET /stations, one row per station_id. A transfer station has one row per line
export type Station = {
  station_id: number
  station_name: string // the name in the metro data
  name_ko: string // current name (OpenStreetMap)
  name_en: string
  line: number
  lat: number
  lon: number
}

// GET /lines: the metro lines as GeoJSON, one feature per line (from OpenStreetMap)
export type LineProperties = {
  line: number
  name: string
  name_en: string
  colour: string
}
export type MetroLines = FeatureCollection<MultiLineString, LineProperties>

// GET /network: every station at one hour
export type StationPrediction = {
  station_id: number
  predicted: number // riders that hour, boardings + alightings
  usual: number | null // null when there's no usual value for that hour
  label: BusynessLabel
}

export type NetworkHour = {
  date: string
  hour: number
  holiday: string | null
  stations: StationPrediction[]
}

async function get<T>(path: string, signal?: AbortSignal): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, { signal })
  if (!response.ok) {
    // FastAPI puts the reason in "detail", e.g. a date outside the holiday data
    const body = await response.json().catch(() => null)
    const detail = typeof body?.detail === 'string' ? body.detail : response.statusText
    throw new Error(`${path}: ${response.status} ${detail}`)
  }
  return response.json() as Promise<T>
}

export function fetchStations(signal?: AbortSignal) {
  return get<Station[]>('/stations', signal)
}

export function fetchLines(signal?: AbortSignal) {
  return get<MetroLines>('/lines', signal)
}

export function fetchNetwork(date: string, hour: number, signal?: AbortSignal) {
  return get<NetworkHour>(`/network?date=${date}&hour=${hour}`, signal)
}
