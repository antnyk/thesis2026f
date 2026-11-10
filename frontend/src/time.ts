// Time in Korea (KST, UTC+9), whatever the user's own time zone is.
// The predictions are for Daegu's hours, so a visitor in Finland still sees the current hour in Daegu

export type KoreaHour = {
  date: string // YYYY-MM-DD
  hour: number // 0..23
}

// The metro runs 05:00-24:00, the API has predictions for hours 5..23
export const FIRST_HOUR = 5
export const LAST_HOUR = 23

const KOREA = new Intl.DateTimeFormat('en-CA', {
  timeZone: 'Asia/Seoul',
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
  hour: '2-digit',
  hourCycle: 'h23',
})

export function koreaNow(now = new Date()): KoreaHour {
  const parts = Object.fromEntries(KOREA.formatToParts(now).map((p) => [p.type, p.value]))
  return { date: `${parts.year}-${parts.month}-${parts.day}`, hour: Number(parts.hour) }
}

export function isRunning(hour: number) {
  return hour >= FIRST_HOUR && hour <= LAST_HOUR
}
