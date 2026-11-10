import type { HourPrediction } from '../api'
import { BUSYNESS_STYLE } from '../styles/colors'

type Props = {
  hours: HourPrediction[]
  // The hour to mark (the current hour in Korea), if it's part of the day
  currentHour?: number
}

// Chart size in pixels, inside an SVG that scales with the card
const WIDTH = 250
const BARS_HEIGHT = 100
const MARK_HEIGHT = 7 // the small triangle under the current hour
const LABEL_HEIGHT = 14
const GAP = 3

// The predicted bar's fill by busyness, the same meaning as the rings on the map
const FILL = {
  busier: BUSYNESS_STYLE.busierColor,
  less: BUSYNESS_STYLE.lessColor,
  usual: '#6B7280', // dark grey
}
const USUAL_OUTLINE = '#111827'

const pad = (hour: number) => String(hour).padStart(2, '0')
const hourRange = (hour: number) => `${pad(hour)}–${pad((hour + 1) % 24)}`

// The day hour by hour (05-06 ... 23-00), two bars on top of each other per hour:
// filled = the prediction for this day, outline = a usual day. A filled bar above its outline is busier than usual.
// Plain SVG instead of a chart library, it's only 19 hours
export function HourChart({ hours, currentHour }: Props) {
  const max = Math.max(...hours.map((h) => Math.max(h.predicted, h.usual ?? 0)), 1)
  const scale = (value: number) => Math.max((value / max) * BARS_HEIGHT, 1)
  const step = WIDTH / hours.length
  const barWidth = step - GAP
  const height = BARS_HEIGHT + MARK_HEIGHT + LABEL_HEIGHT

  return (
    <div className="hour-chart">
      <svg viewBox={`0 0 ${WIDTH} ${height}`} role="img" aria-label="Predicted and usual riders per hour">
        {hours.map((h, i) => {
          const x = i * step + GAP / 2
          const predicted = scale(h.predicted)
          const usual = h.usual === null ? null : scale(h.usual)
          return (
            <g key={h.hour}>
              {/* Filled first, the usual outline on top, so the outline shows inside a taller filled bar too */}
              <rect x={x} y={BARS_HEIGHT - predicted} width={barWidth} height={predicted} fill={FILL[h.label]} />
              {usual !== null && (
                <rect x={x + 0.5} y={BARS_HEIGHT - usual + 0.5} width={barWidth - 1} height={usual - 0.5}
                  fill="none" stroke={USUAL_OUTLINE} strokeWidth={1} />
              )}
              {h.hour === currentHour && (
                <path d={`M ${x + barWidth / 2} ${BARS_HEIGHT + 1} l 4 ${MARK_HEIGHT - 1} h -8 Z`} fill={USUAL_OUTLINE} />
              )}
              {/* Hovering an hour shows its numbers; the transparent box covers the whole column */}
              <rect x={i * step} y={0} width={step} height={BARS_HEIGHT} fill="transparent">
                <title>
                  {`${hourRange(h.hour)}: ${h.predicted.toLocaleString()} riders predicted` +
                    (h.usual === null ? '' : `, usual ${Math.round(h.usual).toLocaleString()}`)}
                </title>
              </rect>
            </g>
          )
        })}
        <text x={0} y={height - 2} className="hour-chart__label">{hourRange(hours[0].hour)}</text>
        <text x={WIDTH} y={height - 2} textAnchor="end" className="hour-chart__label">
          {hourRange(hours[hours.length - 1].hour)}
        </text>
      </svg>

      {/* The key, like in the sketch: outline = usual, filled = this day */}
      <div className="hour-chart__key">
        <span><i className="hour-chart__swatch hour-chart__swatch--usual" /> Usual</span>
        <span><i className="hour-chart__swatch hour-chart__swatch--current" /> Predicted</span>
        <span><i className="hour-chart__now" /> Now</span>
      </div>
    </div>
  )
}
