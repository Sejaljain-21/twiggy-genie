# Built from the top of the repo, because the dataset lives beside the code:  docker build -f api/Dockerfile .
FROM python:3.14-slim
COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /bin/uv

WORKDIR /app/api
COPY api/pyproject.toml api/uv.lock ./
RUN uv sync --frozen --no-dev --no-cache
COPY api/migrations migrations
COPY api/twiggy twiggy
COPY data /app/data

RUN useradd twiggy
USER twiggy
EXPOSE 8010
HEALTHCHECK --interval=5s --start-period=30s CMD \
  [".venv/bin/python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8010/api/health')"]

# One process on purpose: the rate limits and the queue of each chat live in its memory.
# The caller's address is read by our own code, see PROXY_HOPS.
CMD [".venv/bin/uvicorn", "twiggy.app:app", "--host", "0.0.0.0", "--port", "8010", \
  "--no-proxy-headers", "--timeout-graceful-shutdown", "5"]
