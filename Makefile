# Targets assume a POSIX shell (Linux, macOS, Git Bash / WSL on Windows).
PY ?= python
SITE ?= DEL5

.PHONY: setup test lint data sample pipeline robustness docker-build docker-test

setup:          ## install the package with dev, io and plot extras
	$(PY) -m pip install -c constraints.txt -e ".[dev,io,plots]"

test:           ## run the test suite
	$(PY) -m pytest -q

lint:           ## ruff
	$(PY) -m ruff check .

data:           ## download all six sites from Zenodo into data/raw/ (about 840 MB)
	for s in DEL2 DEL3 DEL4 DEL5 NDA1 NDA2; do $(PY) scripts/download_data.py $$s; done

sample:         ## pipeline on the committed NDA_1 excerpt -> data/sample/results
	$(PY) -m nearmiss.pipeline --sample --with-robustness --with-counterfactual

pipeline:       ## one site (make pipeline SITE=NDA_1) -> results/
	$(PY) -m nearmiss.pipeline --site $(SITE)

robustness:     ## all six sites with the sensitivity suite and top-hotspot counterfactual (slow: hours)
	$(PY) -m nearmiss.pipeline --all --with-robustness --with-counterfactual --keep-going

docker-build:
	docker compose build

docker-test:
	docker compose run --rm test
