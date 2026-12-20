import { Suspense, lazy, useEffect, useState } from 'react'
import { Link, NavLink, Route, Routes, useLocation } from 'react-router'
import { useData } from './data'
import { DATA_CREDIT } from './morth'
import { TEAM, TEAM_NAME } from './team'
import Overview from './pages/Overview'
import type { Index } from './types'
import { Status } from './ui'

const Sites = lazy(() => import('./pages/Sites'))
const SitePage = lazy(() => import('./pages/Site'))
const Robustness = lazy(() => import('./pages/Robustness'))
const Method = lazy(() => import('./pages/Method'))
const Interventions = lazy(() => import('./pages/Actions').then((m) => ({ default: m.Interventions })))
const Counterfactual = lazy(() => import('./pages/Actions').then((m) => ({ default: m.Counterfactual })))

const NAV = [['/', 'Overview'], ['/sites', 'Sites'], ['/robustness', 'Robustness'], ['/interventions', 'Interventions'], ['/counterfactual', 'Counterfactual'], ['/method', 'Method + limits']]

function ThemeToggle() {
  const [theme, setTheme] = useState(() => document.documentElement.dataset.theme ?? (window.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'))
  const toggle = () => {
    const next = theme === 'dark' ? 'light' : 'dark'
    document.documentElement.dataset.theme = next
    try { localStorage.setItem('theme', next) } catch { /* private mode: the choice lasts this visit */ }
    setTheme(next)
  }
  return <button onClick={toggle} aria-label={`Switch to ${theme === 'dark' ? 'light' : 'dark'} theme`}>{theme === 'dark' ? 'Light' : 'Dark'}</button>
}

export default function App() {
  const { data: index, error } = useData<Index>('index.json')
  const { pathname } = useLocation()
  useEffect(() => { window.scrollTo?.(0, 0) }, [pathname])
  return (
    <>
      <a className="skip" href="#main">Skip to content</a>
      <header className="top">
        <div className="wrap">
          <Link to="/" className="mono brand">nearmiss / two-wheeler safety</Link>
          {index && <span className="mono badge">{index.kind}</span>}
          <nav aria-label="Main" className="mono">{NAV.map(([to, name]) => <NavLink key={to} to={to} end={to === '/'}>{name}</NavLink>)}</nav>
          <ThemeToggle />
        </div>
      </header>
      <main id="main" className="wrap">
        {!index ? <Status error={error} /> : (
          <>
            {index.kind === 'SAMPLE' && <p className="notice">SAMPLE data: 120 seconds of one site. Rates, rankings and intervals here mean nothing; do not quote them.</p>}
            <Suspense fallback={<Status />}>
              <Routes>
                <Route path="/" element={<Overview index={index} />} />
                <Route path="/sites" element={<Sites index={index} />} />
                <Route path="/sites/:id" element={<SitePage index={index} />} />
                <Route path="/robustness" element={<Robustness index={index} />} />
                <Route path="/interventions" element={<Interventions index={index} />} />
                <Route path="/counterfactual" element={<Counterfactual index={index} />} />
                <Route path="/method" element={<Method index={index} />} />
                <Route path="*" element={<section><h1>Page not found</h1><p><Link to="/">Back to the overview</Link></p></section>} />
              </Routes>
            </Suspense>
          </>
        )}
      </main>
      <footer>
        <div className="wrap">
          <div className="cols">
            <div>
              <p className="brandline">nearmiss</p>
              <p className="small">Finds where two-wheeler conflicts concentrate, from trajectory data, before a crash is recorded.</p>
            </div>
            <nav aria-label="Pages">
              <h2>Pages</h2>
              <ul>{NAV.map(([to, name]) => <li key={to}><Link to={to}>{name}</Link></li>)}</ul>
            </nav>
            <div className="team">
              <h2>{TEAM_NAME}</h2>
              <ul>{TEAM.map(([name, role]) => <li key={name}><strong>{name}</strong><span>{role}</span></li>)}</ul>
            </div>
            <div>
              <h2>Read this first</h2>
              <p><Link to="/method#limitations">Limitations</Link>. Not validated against crashes. Risk figures are a relative screening index, not a probability.</p>
              <p className="small">{DATA_CREDIT}</p>
            </div>
          </div>
          <div className="base small">
            <p>Road Safety Hackathon 2027, Theme 2: safer two-wheeler riders</p>
            <p><a href="https://github.com/NikhilMamilla/Road-Safety-Hackathon" rel="noreferrer">Source code on GitHub</a></p>
          </div>
        </div>
      </footer>
    </>
  )
}
