// Demo page: the same map as the real page, fixed to one hour instead of the clock.
// Only on the dev server (npm run dev -> http://localhost:5173/demo.html), the build only has index.html.
//
// 2026-05-05 13:00-14:00 KST: 어린이날 (a holiday) and a Samsung Lions home game at 14:00, so the map shows
// all three levels: fans arriving at 수성알파시티 and the centre busier, offices closed so many stations quieter.
// Real predictions from the API, nothing made up
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import 'leaflet/dist/leaflet.css'
import './styles/global.css'
import App from './App.tsx'

const DEMO_HOUR = { date: '2026-05-05', hour: 13 }

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App at={DEMO_HOUR} />
  </StrictMode>,
)
