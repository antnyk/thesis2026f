import { MapContainer, TileLayer } from 'react-leaflet'
import { LatLngBounds } from 'leaflet'
import { StationMarker } from './components/StationMarker'
import { MarkerScale } from './components/MarkerScale'
import { LINE_COLORS } from './styles/colors'
import './App.css'

// Daegu metro area with some margin
const DAEGU_BOUNDS = new LatLngBounds([35.70, 128.28], [36.09, 128.92])

function App() {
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
        {/* Test points for all three states: usual, busier, less, and a transfer station with line 1 quieter and line 2 busier */}
        {/* Line 1 (red) side by side: 신천 usual, 동대구역 busier, 동구청 less */}
        <StationMarker center={[35.874622, 128.617565]} parts={[{ color: LINE_COLORS[1] }]} label="신천 / Sincheon" />
        <StationMarker center={[35.8797, 128.6286]} parts={[{ color: LINE_COLORS[1], busyness: 'busier' }]} label="동대구역 / Dongdaegu" />
        <StationMarker center={[35.884406, 128.632217]} parts={[{ color: LINE_COLORS[1], busyness: 'less' }]} label="동구청 / Dong-gu Office" />
        <StationMarker center={[35.84263, 128.680265]} parts={[{ color: LINE_COLORS[2], busyness: 'busier' }]} label="수성알파시티 / Suseong Alpha City" />
        <StationMarker center={[35.840845, 128.704979]} parts={[{ color: LINE_COLORS[2], busyness: 'less' }]} label="신매 / Sinmae" />
        <StationMarker
          center={[35.865511, 128.59341]}
          parts={[{ color: LINE_COLORS[1], busyness: 'less' }, { color: LINE_COLORS[2], busyness: 'busier' }]}
          label="반월당 / Banwoldang"
        />
      </MapContainer>

      <footer className="footer">Daegu Subway Usage</footer>
    </div>
  )
}

export default App
