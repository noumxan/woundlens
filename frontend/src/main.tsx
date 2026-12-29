import '@fontsource-variable/atkinson-hyperlegible-next'
import '@fontsource-variable/bricolage-grotesque'
import './styles.css'
import './views.css'
import { MotionConfig } from 'motion/react'
import { lazy, StrictMode, Suspense } from 'react'
import { createRoot } from 'react-dom/client'
import { HashRouter, MemoryRouter, Navigate, Route, Routes } from 'react-router-dom'
import { DEMO } from './api'
import Landing from './pages/Landing'
import { Shell } from './ui/Shell'

const Patients = lazy(() => import('./pages/Patients'))
const EpisodePage = lazy(() => import('./pages/Episode'))
const Visit = lazy(() => import('./pages/Visit'))
const Lab = lazy(() => import('./pages/Lab'))
const Audit = lazy(() => import('./pages/Audit'))
const Login = lazy(() => import('./pages/Login'))
const Try = lazy(() => import('./pages/Try'))
const Study = lazy(() => import('./pages/Study'))
const Test = lazy(() => import('./pages/Test'))
const Cards = lazy(() => import('./pages/Cards'))
const Fest = lazy(() => import('./pages/Fest'))
const Glass = lazy(() => import('./pages/Glass'))

// inside an embedded preview the address bar is not ours, so keep the route in memory
const Router = window.self === window.top ? HashRouter : MemoryRouter

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <MotionConfig reducedMotion="user">
      <Router>
        <Suspense fallback={null}>
          <Routes>
            <Route path="/" element={<Landing />} />
            <Route path="/login" element={<Login />} />
            <Route path="/try" element={<Try />} />
            <Route path="/study" element={<Study />} />
            <Route path="/test" element={<Test />} />
            <Route path="/cards" element={<Cards />} />
            <Route path="/fest" element={<Fest />} />
            <Route path="/glass" element={<Glass />} />
            <Route path="/visit/:id" element={<Visit />} />
            <Route element={<Shell />}>
              <Route path="/patients" element={<Patients />} />
              <Route path="/episode/:id" element={<EpisodePage />} />
              <Route path="/lab" element={<Lab />} />
              <Route path="/audit" element={<Audit />} />
            </Route>
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </Suspense>
      </Router>
    </MotionConfig>
  </StrictMode>,
)

// lets the app open from the home screen, even with a weak signal
if (import.meta.env.PROD && !DEMO && window.self === window.top) navigator.serviceWorker?.register('sw.js').catch(() => {})
