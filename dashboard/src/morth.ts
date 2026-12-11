/** The only typed statistics in the app. Everything else is read from the engine's JSON. */
export const MORTH = {
  source: 'MoRTH, Road Accidents in India 2024',
  crashes: '4,87,707',
  deaths: '1,77,175',
  deathsPerDay: 'about 485',
  twoWheelerShareOfDeaths: '46.2%',
  pedestrianShareOfDeaths: '20.6%',
} as const

/** Analyst-chosen thresholds, as documented in docs/METRICS.md. */
export const THRESHOLDS = {
  source: 'docs/METRICS.md',
  ttcSeriousS: 1.5,
  ttcModerateS: 3,
  petSeriousS: 1,
  petModerateS: 2,
  dracMs2: 3.35,
  closePassM: 0.5,
} as const

export const DATA_CREDIT =
  'Ali, Rao, Bhaskar, Chatterjee, Microscopic Vehicle Trajectories from Heterogeneous and Area-Based Traffic, Zenodo, arXiv:2512.11898, CC BY 4.0. Derived outputs: resampled, filtered, conflicts computed.'
