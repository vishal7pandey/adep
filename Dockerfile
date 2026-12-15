# ADEP Backend Dockerfile [BLK-063]
# Python 3.11 + uv (deps installed from uv.lock), uvicorn entrypoint.
# The app runs from the source layout (src/, skills/, scripts/ at /app) —
# engine code resolves SKILLS_DIR relative to its source path, so the project
# itself is NOT pip-installed into the venv.

FROM ghcr.io/astral-sh/uv:python3.11-bookworm-slim

WORKDIR /app

# System dependencies for image processing (OpenCV/PyMuPDF)
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

# Install dependencies from the lockfile into /app/.venv (project itself excluded)
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --extra engine --no-install-project
ENV PATH="/app/.venv/bin:$PATH"

# Application source (skills/ is runtime data for the engine's skill loader)
COPY src/ ./src/
COPY skills/ ./skills/
COPY scripts/ ./scripts/
COPY .env.example .

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')" || exit 1

CMD ["uvicorn", "src.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
