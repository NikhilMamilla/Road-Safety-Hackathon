# Third-party software and data

## Data

The UAV trajectory dataset is by Ali, Rao, Bhaskar and Chatterjee (arXiv 2512.11898), published on
Zenodo under CC BY 4.0. See [DATA.md](DATA.md) for record ids and the attribution text.

## Python packages

Licences are read from each package's installed metadata, at the versions pinned in
`constraints.txt`. Transitive dependencies are pinned there too.

| Package | Version | Licence | Used for |
|---|---|---|---|
| numpy | 2.4.6 | BSD-3-Clause (bundled parts 0BSD, MIT, Zlib, CC0-1.0) | arrays |
| pandas | 3.1.2 | BSD-3-Clause | tables |
| PyYAML | 6.0.4 | MIT | config |
| pydantic | 2.14.4 | MIT | config validation |
| scipy | 1.17.1 | BSD-3-Clause | statistics |
| jsonschema | 4.26.0 | MIT | output validation |
| pyarrow | 26.0.1 | Apache-2.0 | parquet cache |
| psutil | 7.2.2 | BSD-3-Clause | peak-memory report (`io` extra) |
| matplotlib | 3.11.2 | Matplotlib licence (PSF-based) | figures and event plots (`plots` extra) |
| pytest | 9.2.0 | MIT | tests (`dev` extra) |
| ruff | 0.17.7 | MIT | lint (`dev` extra) |

`scripts/label_tool.py` uses only the Python standard library.

## Dashboard and deck (npm and Python)

| Name | Version | Licence | Use |
|---|---|---|---|
| react, react-dom | 19.3.1 | MIT | Dashboard UI |
| react-router | 8.5.4 | MIT | Pages and URL state |
| @fontsource/inter, inter-tight, jetbrains-mono, instrument-serif | 5.3.1 | OFL-1.1 | Self-hosted fonts |
| vite, @vitejs/plugin-react | 8.4.2, 6.3.1 | MIT | Build |
| typescript | 7.0.2 | Apache-2.0 | Type checking |
| vitest, @testing-library/react, jsdom | 5.1.2, 16.3.3, 29.1.1 | MIT | Tests |
| @playwright/test | 1.66.0 | Apache-2.0 | Browser smoke test and screenshots |
| fflate | 0.8.4 | MIT | Unzip the results release in hosted builds |
| @types/react, @types/react-dom, @types/node | 19.3.3, 19.3.0, 26.6.12 | MIT | Types |
| python-pptx | 1.0.2 | MIT | Builds the pitch deck |
