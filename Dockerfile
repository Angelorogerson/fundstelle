# The application with its embedding model, so that a running container needs no access to
# Hugging Face (ADR-0010). The final stage contains neither uv nor pip and runs without root.

FROM ghcr.io/astral-sh/uv:0.13.14@sha256:c27ad011934a5ce853963fef628d402706dac38f6621bf9ccdae416e8fb225e8 AS uv

FROM python:3.13-slim@sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f AS build
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY README.md LICENSE ./
COPY src ./src
# The project stays editable, so files are found as in the repository. Its bytecode is written
# here, because the application may not write it and would compile at every cold start.
RUN uv sync --locked --no-dev \
    && .venv/bin/python -m compileall -q --invalidation-mode unchecked-hash src

FROM build AS model
ENV HF_HOME=/models HF_HUB_DISABLE_TELEMETRY=1
COPY tools/fetch_model.py ./tools/
RUN .venv/bin/python tools/fetch_model.py && chmod -R a+rX /models/hub

FROM python:3.13-slim@sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f AS runtime
LABEL org.opencontainers.image.source="https://github.com/Angelorogerson/fundstelle" \
      org.opencontainers.image.licenses="MIT"
RUN pip uninstall --yes pip && useradd --uid 10001 --create-home fundstelle
WORKDIR /app
COPY --from=model /models/hub /models/hub
COPY --from=build /app/.venv ./.venv
COPY --from=build /app/src ./src
COPY LICENSE docs/licenses.md alembic.ini ./
COPY migrations ./migrations
COPY prompts ./prompts
COPY data ./data
# One worker: the free host has 512 MB and a tenth of a CPU.
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1 WEB_CONCURRENCY=1 \
    HF_HOME=/models HF_HUB_OFFLINE=1 FUNDSTELLE_ENV=production
USER fundstelle
EXPOSE 8000
CMD ["sh", "-c", "exec fundstelle serve --host 0.0.0.0 --port ${PORT:-8000}"]
