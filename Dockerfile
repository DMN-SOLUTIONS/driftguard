# =============================================================================
# DriftGuard Dockerfile
# Multi-stage build for production-ready containerization
# Base: python:3.12-slim (avoids numpy/pandas segfault issues on 3.13)
# =============================================================================

# ---------------------------------------------------------------------------
# Stage 1: Builder - install dependencies
# ---------------------------------------------------------------------------
FROM python:3.12-slim AS builder

# Install build dependencies required for scikit-learn compilation
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        gcc \
        g++ \
        libc-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /build

# Copy requirements first for Docker layer caching
COPY requirements.txt .

# Install Python dependencies into a virtual environment
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# ---------------------------------------------------------------------------
# Stage 2: Runtime - lean production image
# ---------------------------------------------------------------------------
FROM python:3.12-slim AS runtime

# Install minimal runtime dependencies
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        curl \
        tini \
    && rm -rf /var/lib/apt/lists/*

# Copy virtual environment from builder stage
COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Create non-root user for security
RUN groupadd -r driftguard && \
    useradd -r -g driftguard -d /app -s /sbin/nologin driftguard

WORKDIR /app

# Copy application code
COPY --chown=driftguard:driftguard driftguard/ ./driftguard/
COPY --chown=driftguard:driftguard dashboard/ ./dashboard/
COPY --chown=driftguard:driftguard assets/ ./assets/
COPY --chown=driftguard:driftguard run_demo.py ./
COPY --chown=driftguard:driftguard pyproject.toml ./

# Copy and set up entrypoint script
COPY --chown=driftguard:driftguard scripts/start.sh ./scripts/start.sh
RUN chmod +x ./scripts/start.sh

# Create input-data directory (will be mounted as volume)
RUN mkdir -p /app/input-data && chown driftguard:driftguard /app/input-data

# Expose ports for Streamlit and FastAPI
EXPOSE 8501 8000

# Environment defaults
ENV SERVICE_TYPE=dashboard \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app

# Switch to non-root user
USER driftguard

# Health check - checks appropriate service based on SERVICE_TYPE
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD curl -f http://localhost:${SERVICE_TYPE:+$([ "$SERVICE_TYPE" = "api" ] && echo 8000 || echo 8501)}/ || exit 1

# Use tini as init process for proper signal handling
ENTRYPOINT ["tini", "--"]

# Default command: run the entrypoint script
CMD ["./scripts/start.sh"]
