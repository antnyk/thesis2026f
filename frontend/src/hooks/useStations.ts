import { fetchLines, fetchStations } from '../api'
import { useFetchOnce } from './useFetchOnce'

// The stations from the API, fetched once when the page opens
export function useStations() {
  return useFetchOnce(fetchStations)
}

// The metro line routes (GeoJSON) from the API, fetched once when the page opens
export function useLines() {
  return useFetchOnce(fetchLines)
}
