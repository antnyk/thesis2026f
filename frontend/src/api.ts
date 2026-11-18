import type { FeatureCollection, MultiLineString } from 'geojson'
import type { BusynessLabel } from './styles/colors'

// The API's address, only from VITE_API_URL (frontend/.env.local).
function apiUrl() {
  const url = import.meta.env.VITE_API_URL
  if (!url) {
    throw new Error('VITE_API_URL is not set: copy frontend/.env.example to frontend/.env.local and fill in the API address')
  }
  // Without a slash at the end, the paths below add their own
  return url.replace(/\/+$/, '')
}

export const API_URL = apiUrl()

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

// GET /predict: one station's whole day, hours 5..23
export type HourPrediction = {
  hour: number
  predicted: number
  usual: number | null
  label: BusynessLabel
}

// A Samsung Lions home game in Daegu that day (the ballpark is next to 수성알파시티)
export type Game = {
  type: 'preseason' | 'regular' | 'postseason'
  start: string // "18:30", Korean time
}

export type StationDay = {
  station_id: number
  date: string
  holiday: string | null
  game: Game | null
  hours: HourPrediction[]
}

export type NetworkHour = {
  date: string
  hour: number
  holiday: string | null
  game: Game | null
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

export function fetchStationDay(stationId: number, date: string, signal?: AbortSignal) {
  return get<StationDay>(`/predict?station_id=${stationId}&date=${date}`, signal)
}
