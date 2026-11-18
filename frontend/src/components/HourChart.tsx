import { useEffect, useState } from 'react'
import { createPortal } from 'react-dom'
import type { HourPrediction } from '../api'
import { BUSYNESS_STYLE } from '../styles/colors'

type Props = {
  hours: HourPrediction[]
  // The hour to mark (the current hour in Korea), if it's part of the day
  currentHour?: number
  // Heading of the enlarged chart, e.g. the station and the date
  title: string
}

// Chart sizes in SVG units; the SVG scales to its container, so text grows with the chart
type Size = {
  width: number
  barsHeight: number
  // Every full hour gets a mark, every labelEvery:th also its number
  labelEvery: number
  // Numbers also at the two ends (05 and 00)
  edgeLabels: boolean
}
// In the card a bar is only about 13 px wide, so a number at every third hour: 06, 09, 12, 15, 18, 21
const COMPACT: Size = { width: 250, barsHeight: 100, labelEvery: 3, edgeLabels: false }
// The enlarged chart has room for every hour
const LARGE: Size = { width: 640, barsHeight: 260, labelEvery: 1, edgeLabels: true }

const MARK_HEIGHT = 7 // the small triangle under the current hour
const LABEL_HEIGHT = 14
const GAP = 3
const TICK = 3 // the mark between two bars, at the full hour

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
function Bars({ hours, currentHour, size }: { hours: HourPrediction[]; currentHour?: number; size: Size }) {
  const { width, barsHeight, labelEvery, edgeLabels } = size
  const max = Math.max(...hours.map((h) => Math.max(h.predicted, h.usual ?? 0)), 1)
  const scale = (value: number) => Math.max((value / max) * barsHeight, 1)
  const step = width / hours.length
  const barWidth = step - GAP
  const height = barsHeight + MARK_HEIGHT + LABEL_HEIGHT
  const first = hours[0].hour
  const last = (hours[hours.length - 1].hour + 1) % 24

  return (
    <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label="Predicted and usual riders per hour">
      {hours.map((h, i) => {
        const x = i * step + GAP / 2
        const predicted = scale(h.predicted)
        const usual = h.usual === null ? null : scale(h.usual)
        return (
          <g key={h.hour}>
            {/* Filled first, the usual outline on top, so the outline shows inside a taller filled bar too */}
            <rect x={x} y={barsHeight - predicted} width={barWidth} height={predicted} fill={FILL[h.label]} />
            {usual !== null && (
              <rect x={x + 0.5} y={barsHeight - usual + 0.5} width={barWidth - 1} height={usual - 0.5}
                fill="none" stroke={USUAL_OUTLINE} strokeWidth={1} />
            )}
            {h.hour === currentHour && (
              <path d={`M ${x + barWidth / 2} ${barsHeight + 1} l 4 ${MARK_HEIGHT - 1} h -8 Z`} fill={USUAL_OUTLINE} />
            )}
            {/* Hovering an hour shows its numbers; the transparent box covers the whole column */}
            <rect x={i * step} y={0} width={step} height={barsHeight} fill="transparent">
              <title>
                {`${hourRange(h.hour)}: ${h.predicted.toLocaleString()} riders predicted` +
                  (h.usual === null ? '' : `, usual ${Math.round(h.usual).toLocaleString()}`)}
              </title>
            </rect>
          </g>
        )
      })}
      {/* The full hours sit between the bars: bar 05–06 ends where 06:00 begins */}
      {hours.slice(0, -1).map((h, i) => {
        const x = (i + 1) * step
        const fullHour = h.hour + 1
        return (
          <g key={`tick-${fullHour}`}>
            <line x1={x} x2={x} y1={barsHeight} y2={barsHeight + TICK} className="hour-chart__tick" />
            {fullHour % labelEvery === 0 && (
              <text x={x} y={height - 2} textAnchor="middle" className="hour-chart__label">{pad(fullHour)}</text>
            )}
          </g>
        )
      })}
      {edgeLabels && (
        <>
          <text x={0} y={height - 2} className="hour-chart__label">{pad(first)}</text>
          <text x={width} y={height - 2} textAnchor="end" className="hour-chart__label">{pad(last)}</text>
        </>
      )}
    </svg>
  )
}

// The key, like in the sketch: outline = usual, filled = this day
function Key() {
  return (
    <div className="hour-chart__key">
      <span><i className="hour-chart__swatch hour-chart__swatch--usual" /> Usual</span>
      <span><i className="hour-chart__swatch hour-chart__swatch--current" /> Predicted</span>
      <span><i className="hour-chart__now" /> Now</span>
    </div>
  )
}

// The small chart in the card; clicking it opens the same chart enlarged on top of the map, with every hour
// numbered. The popup can't grow (a transfer station already has two cards side by side), so it opens over it
export function HourChart({ hours, currentHour, title }: Props) {
  const [expanded, setExpanded] = useState(false)
  // The day's busiest hour by the prediction, shown above the enlarged chart
  const peak = hours.reduce((a, b) => (b.predicted > a.predicted ? b : a))
  // The whole day predicted vs a usual day. Compared over the hours that have a usual value,
  // so a missing usual hour can't make the day look busier than it is
  const sum = (values: number[]) => values.reduce((a, b) => a + b, 0)
  const dayPredicted = sum(hours.map((h) => h.predicted))
  const withUsual = hours.filter((h) => h.usual !== null)
  const dayUsual = sum(withUsual.map((h) => h.usual ?? 0))
  const vsUsual = dayUsual > 0 ? (sum(withUsual.map((h) => h.predicted)) / dayUsual - 1) * 100 : null

  // Esc closes the enlarged chart
  useEffect(() => {
    if (!expanded) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setExpanded(false)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [expanded])

  return (
    <div className="hour-chart">
      <button type="button" className="hour-chart__open" onClick={() => setExpanded(true)}
        title="Click to enlarge" aria-label="Show the chart larger">
        <Bars hours={hours} currentHour={currentHour} size={COMPACT} />
      </button>
      <Key />

      {/* On document.body, outside the map, so the popup's size and the map's clicks don't affect it */}
      {expanded && createPortal(
        <div className="chart-modal" onClick={() => setExpanded(false)} role="dialog" aria-modal="true" aria-label={title}>
          <div className="chart-modal__panel" onClick={(e) => e.stopPropagation()}>
            <div className="chart-modal__header">
              <span>{title}</span>
              {/* The day in numbers: predicted vs usual for the whole day, and the busiest hour */}
              <span className="chart-modal__stats">
                <span>
                  Day <strong>{dayPredicted.toLocaleString()}</strong> riders
                  {vsUsual !== null && (
                    <> · usual {Math.round(dayUsual).toLocaleString()}{' '}
                      ({vsUsual >= 0 ? '+' : '−'}{Math.abs(vsUsual).toFixed(0)} %)</>
                  )}
                </span>
                <span>Max <strong>{peak.predicted.toLocaleString()}</strong> riders/h · {hourRange(peak.hour)}</span>
              </span>
              <button type="button" className="chart-modal__close" onClick={() => setExpanded(false)}
                aria-label="Close">×</button>
            </div>
            <div className="hour-chart hour-chart--large">
              <Bars hours={hours} currentHour={currentHour} size={LARGE} />
              <Key />
            </div>
          </div>
        </div>,
        document.body,
      )}
    </div>
  )
}
