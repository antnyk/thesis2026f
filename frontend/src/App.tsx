import { useMemo } from 'react'
import { GeoJSON, MapContainer, Popup, TileLayer } from 'react-leaflet'
import { LatLngBounds } from 'leaflet'
import { StationMarker } from './components/StationMarker'
import type { StationPart } from './components/StationMarker'
import { MarkerScale } from './components/MarkerScale'
import { StationPopup } from './components/StationPopup'
import { useLines, useStations } from './hooks/useStations'
import { useKoreaHour } from './hooks/useKoreaHour'
import { useNetwork } from './hooks/useNetwork'
import { toMapStations } from './stations'
import { LINE_COLORS } from './styles/colors'
import type { StationState } from './styles/colors'
import { FIRST_HOUR } from './time'
import type { KoreaHour } from './time'
import './App.css'

// Daegu metro area with some margin
const DAEGU_BOUNDS = new LatLngBounds([35.70, 128.28], [36.09, 128.92])

const pad = (hour: number) => String(hour).padStart(2, '0')

type AppProps = {
  // A fixed hour instead of the clock, for the demo page (demo.html). The real page leaves it out
  at?: KoreaHour
}

function App({ at }: AppProps) {
  const stations = useStations()
  const lines = useLines()
  const now = useKoreaHour()
  const { date, hour } = at ?? now
  const network = useNetwork(date, hour)

  // Transfer stations merged into one marker, recomputed only when the stations change
  const mapStations = useMemo(
    () => (stations.status === 'ready' ? toMapStations(stations.data) : []),
    [stations],
  )

  // station_id -> what its ring shows this hour. Closed at night; usual (white) while the hour is still loading
  const stateOf = useMemo(() => {
    const labels = new Map<number, StationState>()
    if (network.status === 'ready') {
      for (const s of network.network.stations) labels.set(s.station_id, s.label)
    }
    return (stationId: number): StationState =>
      network.status === 'closed' ? 'closed' : labels.get(stationId) ?? 'usual'
  }, [network])

  const hourText = `${date} ${pad(hour)}:00–${pad((hour + 1) % 24)}:00 KST`
  const holiday = network.status === 'ready' && network.network.holiday ? ` · ${network.network.holiday}` : ''

  return (
    <div className="app">
      <MapContainer
        className="map"
        bounds={DAEGU_BOUNDS}
        maxBounds={DAEGU_BOUNDS}
        maxBoundsViscosity={1.0}
        minZoom={11}
        maxZoom={17}
      >
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        <MarkerScale />
        {/* The line routes under the stations, in each line's colour. Leaflet draws them in the overlay pane,
            which sits below the markers, so the stations always stay on top */}
        {lines.status === 'ready' && (
          <GeoJSON
            data={lines.data}
            style={(feature) => ({
              color: LINE_COLORS[feature?.properties.line] ?? feature?.properties.colour,
              weight: 4,
              opacity: 0.85,
            })}
            interactive={false}
          />
        )}
        {mapStations.map((s) => (
          <StationMarker
            key={s.key}
            center={[s.lat, s.lon]}
            // One part per line, each with its own busyness (a transfer station has a prediction per line)
            parts={s.lines.map((line) => ({ color: LINE_COLORS[line.line], busyness: stateOf(line.station_id) })) as [StationPart] | [StationPart, StationPart]}
            label={s.label}
          >
            {/* Opens on click. Its content only renders while open, so a station's day is fetched when it's clicked.
                Wide enough for a transfer station's two cards */}
            <Popup className="station-popup-frame" maxWidth={600}>
              <StationPopup lines={s.lines} date={date} hour={hour} />
            </Popup>
          </StationMarker>
        ))}
      </MapContainer>

      <footer className="footer">
        {stations.status === 'loading' && 'Loading stations…'}
        {stations.status === 'error' && `Could not load the stations: ${stations.message}`}
        {stations.status === 'ready' && (
          <>
            {network.status === 'closed' && `Metro not running · opens at ${pad(FIRST_HOUR)}:00 KST`}
            {network.status === 'loading' && `Loading predictions for ${hourText}…`}
            {network.status === 'error' && `Could not load the predictions: ${network.message}`}
            {network.status === 'ready' && `Predicted busyness · ${hourText}${holiday}`}
          </>
        )}
      </footer>
    </div>
  )
}

export default App
