import { useMemo } from 'react'
import type { ReactNode } from 'react'
import { Marker, Tooltip } from 'react-leaflet'
import { divIcon } from 'leaflet'
import type { LatLngExpression } from 'leaflet'
import { BUSYNESS_STYLE } from '../styles/colors'
import type { StationState } from '../styles/colors'

// One line at the station: its colour in the centre, and how busy it is
export type StationPart = {
  color: string
  busyness?: StationState // usual by default
}

type Props = {
  center: LatLngExpression
  // One part for an ordinary station, two for a transfer station (top and bottom, in line order)
  parts: [StationPart] | [StationPart, StationPart]
  label: string
  // Shown inside the marker, e.g. a <Popup> that opens when the station is clicked
  children?: ReactNode
}

// Sizes in pixels
const RADIUS = 6 // the line colour in the centre
const RING = 4 // the ring 6..10 px, white or tinted by busyness
const DOT = RADIUS + RING // outer edge of the ring
const LINE = 1 // thin black outlines
const PAD = 1 // space between a dot and the capsule's edge
const GAP = 1 // space between the two dots in a capsule

const WHITE = '#fff'
const BLACK = '#000'

// A dot: the ring with a thin black outline on its edge, the line colour in the centre.
// The ring is white for usual, tinted red or blue for busier and less, and solid black when closed.
// The tint stops at the outline's inner edge and the line colour is drawn over it, so only the ring takes the colour
function dot(cx: number, cy: number, r: number, part: StationPart) {
  const ring = part.busyness === 'closed' ? BUSYNESS_STYLE.closedColor : WHITE
  const tint =
    part.busyness === 'busier' ? BUSYNESS_STYLE.busierColor
    : part.busyness === 'less' ? BUSYNESS_STYLE.lessColor
    : null
  return `<circle cx="${cx}" cy="${cy}" r="${r}" fill="${ring}" stroke="${BLACK}" stroke-width="${LINE}"/>
    ${tint ? `<circle cx="${cx}" cy="${cy}" r="${r - LINE / 2}" fill="${tint}" fill-opacity="${BUSYNESS_STYLE.tintOpacity}"/>` : ''}
    <circle cx="${cx}" cy="${cy}" r="${RADIUS}" fill="${part.color}"/>`
}

// Width, height and the inside of the SVG
function shape(parts: Props['parts']): [number, number, string] {
  // Each dot with its outline: an ordinary station's outline sits just outside the ring (10..11 px)
  const r = DOT + LINE / 2

  if (parts.length === 1) {
    const size = 2 * (r + LINE / 2)
    const c = size / 2
    return [size, size, dot(c, c, r, parts[0])]
  }

  // A transfer station: a white capsule with the two dots stacked inside
  const width = 2 * (r + LINE / 2 + PAD + LINE)
  const step = 2 * (r + LINE / 2) + GAP // from the centre of the top dot to the bottom one
  const height = width + step
  const x = width / 2
  const body = `<rect x="${LINE / 2}" y="${LINE / 2}" width="${width - LINE}" height="${height - LINE}" rx="${(width - LINE) / 2}" fill="${WHITE}" stroke="${BLACK}" stroke-width="${LINE}"/>
    ${dot(x, width / 2, r, parts[0])}
    ${dot(x, width / 2 + step, r, parts[1])}`
  return [width, height, body]
}

// A station as a small SVG icon (divIcon). Marker's default icon images break with Vite,
// and a CircleMarker can't draw the capsule. The SVG is built from the data, so it updates when the busyness changes
export function StationMarker({ center, parts, label, children }: Props) {
  // A new icon only when a colour or busyness changes, not on every render. parts is a new array
  // on every render, so the memo goes by its values as a string
  const key = JSON.stringify(parts)
  const icon = useMemo(() => {
    const parsed: Props['parts'] = JSON.parse(key)
    const [width, height, body] = shape(parsed)
    return divIcon({
      html: `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}">${body}</svg>`,
      // Own class: Leaflet's default divIcon class adds a white box and border
      // A transfer station also gets its own class, so it can be scaled separately (App.css)
      className: parsed.length === 2 ? 'station-icon station-icon--transfer' : 'station-icon',
      iconSize: [width, height],
      // The middle of the icon on the station's position
      iconAnchor: [width / 2, height / 2],
      tooltipAnchor: [0, -height / 2],
    })
  }, [key])

  return (
    <Marker position={center} icon={icon}>
      <Tooltip direction="top">{label}</Tooltip>
      {children}
    </Marker>
  )
}
