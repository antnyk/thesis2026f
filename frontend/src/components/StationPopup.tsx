import type { Game, Station } from '../api'
import { useStationDay } from '../hooks/useStationDay'
import { LINE_COLORS } from '../styles/colors'
import { HourChart } from './HourChart'
import './StationPopup.css'

type Props = {
  // One station_id per line, a transfer station has two and gets two cards side by side
  lines: Station[]
  date: string
  hour: number
}

// Line 3's yellow is light, so its strip needs dark text; white text on the red and green
const STRIP_TEXT: Record<number, string> = { 1: '#fff', 2: '#fff', 3: '#1f2937' }

function weekday(date: string) {
  // The date is already Korea's, read it as UTC so the user's own time zone can't shift the day
  return new Date(`${date}T00:00:00Z`).toLocaleDateString('en-GB', { weekday: 'short', timeZone: 'UTC' })
}

// "명덕 / Myeongdeok", same as the station search; only the Korean name if there is no English one
function stationName(station: Station) {
  return station.name_en ? `${station.name_ko} / ${station.name_en}` : station.name_ko
}

// 수성알파시티, next to Daegu Samsung Lions Park: the only station that shows the day's home game
const BALLPARK_STATION = 2380

// "Samsung Lions home game 18:30", the season part only when it isn't the regular season
function gameText(game: Game) {
  const season = game.type === 'regular' ? '' : ` (${game.type})`
  return `⚾ Samsung Lions home game ${game.start}${season}`
}

// One line's card: line colour strip, name, number, the day's hourly chart, date, holiday and game
function StationCard({ station, date, hour }: { station: Station; date: string; hour: number }) {
  const day = useStationDay(station.station_id, date)

  return (
    <div className="station-card">
      <div className="station-card__strip"
        style={{ background: LINE_COLORS[station.line], color: STRIP_TEXT[station.line] ?? '#fff' }}>
        Line {station.line} · {station.line}호선
      </div>
      <div className="station-card__body">
        <div className="station-card__name">{station.name_ko}</div>
        {station.name_en && <div className="station-card__name-en">{station.name_en}</div>}
        <div className="station-card__muted">Station {station.station_id}</div>

        <div className="station-card__chart">
          {day.status === 'loading' && <div className="station-card__muted">Loading predictions…</div>}
          {day.status === 'error' && <div className="station-card__error">{day.message}</div>}
          {day.status === 'ready' && (
            <HourChart hours={day.day.hours} currentHour={hour}
              title={`${stationName(station)} · ${station.line}호선 · ${date} (${weekday(date)})`} />
          )}
        </div>

        <div>{date} ({weekday(date)})</div>
        {/* The holiday's name, empty on an ordinary day */}
        <div className="station-card__holiday">{day.status === 'ready' ? day.day.holiday ?? '' : ''}</div>
        {/* A home game that day, only at the ballpark's station */}
        {station.station_id === BALLPARK_STATION && day.status === 'ready' && day.day.game && (
          <div className="station-card__game">{gameText(day.day.game)}</div>
        )}
      </div>
    </div>
  )
}

// What opens when a station is clicked: one card per line, side by side for a transfer station
export function StationPopup({ lines, date, hour }: Props) {
  return (
    <div className="station-popup">
      {lines.map((station) => (
        <StationCard key={station.station_id} station={station} date={date} hour={hour} />
      ))}
    </div>
  )
}
