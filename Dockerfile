FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock README.md LICENSE ./
COPY src ./src
RUN uv sync --frozen --no-dev --no-editable
ENV PATH="/app/.venv/bin:$PATH" STUDIO_HUB_HOST=0.0.0.0 STUDIO_HUB_ROOT=/workspace
USER 1000:1000
CMD ["studio-hub"]
