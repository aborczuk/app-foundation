# Layer the pinned Foundation runtime into an existing task image.
ARG TASK_IMAGE
FROM ${TASK_IMAGE}

ARG FOUNDATION_ROOT=/opt/app-foundation
COPY pyproject.toml uv.lock README.md uv_env.py ${FOUNDATION_ROOT}/
COPY src/ ${FOUNDATION_ROOT}/src/
COPY scripts/ ${FOUNDATION_ROOT}/scripts/

RUN uv sync --project "${FOUNDATION_ROOT}" --locked --extra benchmark
