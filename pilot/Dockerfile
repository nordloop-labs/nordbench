FROM node:22-bookworm
ARG CODEX_VERSION
ARG FREEHAND_VERSION
RUN test -n "$CODEX_VERSION" && test -n "$FREEHAND_VERSION" && apt-get update && apt-get install -y --no-install-recommends python3-venv git && rm -rf /var/lib/apt/lists/* && python3 -m venv /opt/freehand && /opt/freehand/bin/pip install "freehand-ai==$FREEHAND_VERSION" && npm install -g "@openai/codex@$CODEX_VERSION"
ENV PATH="/opt/freehand/bin:$PATH"
