# Add a persistent index to an image with the pinned Foundation runtime and task checkout.
ARG TASK_IMAGE
FROM ${TASK_IMAGE}

ARG FOUNDATION_ROOT=/opt/app-foundation
ARG SEMBLE_REPO=/app
# The benchmark forwards the image's cache environment to Codex's stdio server.
RUN uv run --project "${FOUNDATION_ROOT}" --no-sync semble search "index warmup" "${SEMBLE_REPO}" \
    --content all -k 1 --max-snippet-lines 0

RUN --network=none env HF_HUB_OFFLINE=1 \
    uv run --project "${FOUNDATION_ROOT}" --no-sync python -c \
    'import sys; from semble.index.index import SembleIndex; from semble.types import ContentType; assert SembleIndex.from_path(sys.argv[1], content=list(ContentType)).loaded_from_disk, "Semble rebuilt the index"' \
    "${SEMBLE_REPO}"

# Initialize the structural index for the same task checkout used by Semble.
RUN cd "${SEMBLE_REPO}" && codegraph init --yes --local-only .
