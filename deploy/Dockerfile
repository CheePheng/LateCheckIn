# One image for the desk, its workers and the stand-ins.
FROM python:3.14-slim
COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /bin/uv
WORKDIR /desk
ENV UV_COMPILE_BYTECODE=1 PYTHONUNBUFFERED=1 PATH="/desk/.venv/bin:$PATH"
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --extra server --no-install-project
COPY world world
COPY recordings recordings
COPY exam exam
COPY standins standins
COPY nightdesk nightdesk
RUN useradd --create-home desk && chown -R desk /desk
USER desk
