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
