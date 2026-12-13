# nearmiss pipeline image: no data is baked in; mount ./data and ./results at run time.
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 \
    MPLBACKEND=Agg MPLCONFIGDIR=/tmp/mpl
RUN useradd --create-home --uid 1000 app
WORKDIR /app

# dependency layer: only re-built when pyproject.toml changes (a stub package satisfies the editable install)
COPY pyproject.toml README.md constraints.txt ./
RUN mkdir -p src/nearmiss && echo '__version__ = "0"' > src/nearmiss/__init__.py \
    && pip install -c constraints.txt -e ".[dev,io,plots]"

COPY src ./src
COPY config ./config
COPY docs/schema ./docs/schema
COPY scripts ./scripts
COPY tests ./tests
RUN mkdir -p data results && chown -R app:app /app
USER app

ENTRYPOINT ["python", "-m", "nearmiss.pipeline"]
CMD ["--help"]
