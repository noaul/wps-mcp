# syntax=docker/dockerfile:1
# ---- stage 1: fetch the official kdocs-cli binary and reference docs --------
FROM debian:bookworm-slim AS kdocs
ARG KDOCS_VERSION=2.7.1
ARG KDOCS_CDN=https://wpsai.wpscdn.cn/skillhub/pro
ARG KDOCS_SKILL_REF=master
ARG TARGETARCH
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /dl
RUN set -eux; \
    arch="${TARGETARCH:-amd64}"; \
    file="kdocs-cli-${KDOCS_VERSION}-linux-${arch}.tar.gz"; \
    curl -fsSL -o "$file" "${KDOCS_CDN}/v${KDOCS_VERSION}/releases/${file}"; \
    curl -fsSL -o checksums.txt "${KDOCS_CDN}/v${KDOCS_VERSION}/releases/checksums.txt"; \
    awk -v f="$file" '$2 == f' checksums.txt | sha256sum -c -; \
    tar -xzf "$file"; \
    install -m 0755 kdocs-cli /usr/local/bin/kdocs-cli; \
    /usr/local/bin/kdocs-cli version
# Reference docs are fetched at build time (the upstream repo declares no
# license, so they are not vendored into this repository).
RUN set -eux; \
    curl -fsSL "https://codeload.github.com/kdocs-app/kdocs-skill/tar.gz/${KDOCS_SKILL_REF}" | tar -xz; \
    mkdir -p /refs; mv kdocs-skill-*/SKILL.md kdocs-skill-*/references /refs/

# ---- stage 2: runtime ---------------------------------------------------------
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    WPS_MCP_DATA_DIR=/data WPS_MCP_KDOCS_REFS_DIR=/opt/kdocs-refs \
    HOME=/data
COPY --from=kdocs /usr/local/bin/kdocs-cli /usr/local/bin/kdocs-cli
COPY --from=kdocs /refs /opt/kdocs-refs
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir . \
    && useradd --system --uid 10001 --home-dir /data wpsmcp \
    && mkdir -p /data && chown wpsmcp /data
USER wpsmcp
VOLUME ["/data"]
EXPOSE 8787
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8787/healthz',timeout=4).status==200 else 1)"
CMD ["wps-mcp", "serve"]
