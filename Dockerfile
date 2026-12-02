# One image: the API, the snapshot's SWC files, and the precomputed results (SPEC §6).
FROM python:3.14-slim

# 1. uv, copied from its official image. Match the version to `uv --version` on your machine.
COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /bin/uv

# 2. Compile Python files at build time, copy files instead of linking them, skip the dev group.
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_NO_DEV=1

WORKDIR /app

# 3. Dependencies first. This layer is rebuilt only when the lockfile changes.
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-install-project

# 4. The project itself.
COPY README.md ./
COPY src/ src/
COPY api/ api/
RUN uv sync --locked

# 5. The data the API serves. Both folders are gitignored, so CI builds with them empty.
COPY data/snapshot/swc/ data/snapshot/swc/
COPY results/ results/

# 6. Run as a user with no write access, on port 8000.
ENV PATH="/app/.venv/bin:$PATH"
USER nobody
EXPOSE 8000
CMD ["uvicorn", "api.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]