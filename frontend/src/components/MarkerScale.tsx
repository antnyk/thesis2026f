import { useEffect } from 'react'
import { useMap, useMapEvents } from 'react-leaflet'
import type { Map as LeafletMap } from 'leaflet'

// Marker size by zoom level: smaller when zoomed out, so neighbouring stations don't overlap.
// Zoom levels not listed use full size
const SCALE_BY_ZOOM: Record<number, number> = {
  11: 0.7,
  12: 0.85,
  13: 0.9,
}

// Transfer stations are taller (two dots in a capsule), so they shrink more when zoomed out.
// Zoom levels not listed use the same scale as ordinary stations
const TRANSFER_SCALE_BY_ZOOM: Record<number, number> = {
  11: 0.6,
}

// Sets the --marker-scale and --transfer-scale CSS variables on the map, which App.css uses to scale
// the station icons. Two variables instead of rebuilding all the icons on every zoom
function applyScale(map: LeafletMap) {
  const zoom = Math.round(map.getZoom())
  const scale = SCALE_BY_ZOOM[zoom] ?? 1
  const transfer = TRANSFER_SCALE_BY_ZOOM[zoom] ?? scale
  const style = map.getContainer().style
  style.setProperty('--marker-scale', String(scale))
  style.setProperty('--transfer-scale', String(transfer))
}

// Goes inside <MapContainer>: sets the scale at the start and again after every zoom
export function MarkerScale() {
  const map = useMap()
  useEffect(() => applyScale(map), [map])
  useMapEvents({ zoomend: () => applyScale(map) })
  return null
}
