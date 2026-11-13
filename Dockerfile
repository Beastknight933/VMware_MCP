# Multi-Stage Production Dockerfile for Universal VMware Workstation MCP Server
# Exposes Streamable HTTP / Server-Sent Events (SSE) on port 8000
# Interfaces with Windows Host Bridge for host-dependent operations

FROM python:3.12-slim AS builder

WORKDIR /build

# Install build prerequisites
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    && rm -rf /var/lib/apt/lists/*

# Install python dependencies into a wheel cache
COPY pyproject.toml .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir build && \
    pip wheel --no-cache-dir --wheel-dir /build/wheels .

# Final minimal runtime image
FROM python:3.12-slim AS runtime

LABEL maintainer="Universal VMware MCP Team"
LABEL description="Universal VMware Workstation Pro Model Context Protocol Server (Docker Runtime)"

# Security: Create non-root system user and group
RUN groupadd -g 10001 mcpuser && \
    useradd -u 10001 -g mcpuser -s /bin/sh -m mcpuser

WORKDIR /app

# Copy built wheels from builder and install
COPY --from=builder /build/wheels /wheels
RUN pip install --no-cache-dir /wheels/* && rm -rf /wheels

# Copy application source code
COPY vmware_mcp /app/vmware_mcp
COPY pyproject.toml /app/

# Environment Configuration
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    VMWARE_MCP_DEPLOYMENT_MODE=docker \
    VMWARE_MCP_TRANSPORT=http \
    VMWARE_MCP_HTTP_HOST=0.0.0.0 \
    VMWARE_MCP_HTTP_PORT=8000 \
    VMWARE_MCP_BRIDGE_URL=http://host.docker.internal:8698

# Create directory for non-root user configuration
RUN mkdir -p /home/mcpuser/.vmware_mcp/logs && \
    chown -R mcpuser:mcpuser /home/mcpuser /app

USER mcpuser

# Expose Streamable HTTP / SSE port
EXPOSE 8000

# Health check verifies HTTP /health or MCP responsiveness
HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)" || exit 1

ENTRYPOINT ["python", "-m", "vmware_mcp", "--transport", "http"]
