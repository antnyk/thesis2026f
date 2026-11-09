// Offical Daegu metro line colours
export const LINE_COLORS: Record<number, string> = {
  1: '#D93F5C', // 선홍색 line 1
  2: '#00AA80', // 춘록색 line 2
  3: '#FFB100', // 노란색 line 3
}

// 'less' | 'usual' | 'busier', the same values the API returns in "label" (busyness.py)
export type BusynessLabel = 'less' | 'usual' | 'busier'

// How busyness shows on a station: red for busier and blue for less, and stays white for usual
export const BUSYNESS_STYLE = {
  busierColor: '#EF4444', // red
  lessColor: '#3B82F6', // blue
  tintOpacity: 0.55,
  closedColor: '#000000', // the ring when the metro isn't running (00:00-05:00), a solid colour, not a tint
}

// What a station's ring shows: a busyness label from the API, or closed when the metro isn't running
export type StationState = BusynessLabel | 'closed'
