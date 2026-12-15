# One image: the API, the built viewer, the snapshot's SWC files, and the precomputed results (SPEC §6, SPEC_V2 §8).

# Stage 1: build the viewer. Node is needed only here; nothing from this stage but dist/ reaches the image.
FROM node:26-slim AS viewer
WORKDIR /viewer

# Dependencies first. This layer is rebuilt only when the lockfile changes.
COPY viewer/package.json viewer/package-lock.json ./
RUN npm ci

COPY viewer/ ./
RUN npm run build

# Stage 2: the image that runs.
FROM python:3.14-slim

# 1. uv, copied from its official image. Match the version to `uv --version` on your machine.
COPY --from=ghcr.io/astral-sh/uv:0.13.4 /uv /bin/uv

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

# 5. The viewer, as built in stage 1. The API serves it because DENDROMETER_VIEWER points at it.
COPY --from=viewer /viewer/dist viewer/dist
ENV DENDROMETER_VIEWER=viewer/dist

# 6. The data the API serves. Both folders are gitignored, so CI builds with them empty.
#    results/ includes results/microns/: every MICrONS cell's numbers, and the skeletons of the cells the viewer draws.
#    .dockerignore leaves out results/microns/cells/, because cells.json holds the same numbers in one file.
COPY data/snapshot/swc/ data/snapshot/swc/
COPY results/ results/

# 7. Run as a user with no write access. Hosts that choose the port pass it as PORT; otherwise 8000.
#    `exec` hands the shell's place to uvicorn, so the stop signal from `docker stop` reaches it.
ENV PATH="/app/.venv/bin:$PATH"
USER nobody
EXPOSE 8000
CMD ["sh", "-c", "exec uvicorn api.main:create_app --factory --host 0.0.0.0 --port ${PORT:-8000}"]