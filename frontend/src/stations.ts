import type { Station } from './api'

// One marker on the map: an ordinary station, or a transfer station with one entry per line
export type MapStation = {
  key: string
  lat: number
  lon: number
  label: string
  // One station_id per line, in line order (a transfer station has two)
  lines: Station[]
}

// The API has one row per station_id, so a transfer station (반월당, 명덕, 청라언덕) comes as two rows.
// Rows with the same name become one marker at the middle of the pair, with the lines in line order
export function toMapStations(stations: Station[]): MapStation[] {
  const byName = new Map<string, Station[]>()
  for (const s of stations) {
    byName.set(s.name_ko, [...(byName.get(s.name_ko) ?? []), s])
  }
  return [...byName.values()].map((rows) => {
    const lines = [...rows].sort((a, b) => a.line - b.line)
    const first = lines[0]
    return {
      key: lines.map((s) => s.station_id).join('-'),
      lat: lines.reduce((sum, s) => sum + s.lat, 0) / lines.length,
      lon: lines.reduce((sum, s) => sum + s.lon, 0) / lines.length,
      label: first.name_en ? `${first.name_ko} / ${first.name_en}` : first.name_ko,
      lines,
    }
  })
}
