# Add a persistent index to an image with the pinned Foundation runtime and task checkout.
ARG TASK_IMAGE
FROM ${TASK_IMAGE}

ARG FOUNDATION_ROOT=/opt/app-foundation
ARG SEMBLE_REPO=/app
ENV SEMBLE_CACHE_LOCATION=/opt/benchmark-cache/semble
RUN uv run --project "${FOUNDATION_ROOT}" --no-sync semble search "index warmup" "${SEMBLE_REPO}" \
    --content all -k 1 --max-snippet-lines 0

ENV HF_HUB_OFFLINE=1
RUN --network=none uv run --project "${FOUNDATION_ROOT}" --no-sync python -c \
    'import sys; from semble.index.index import SembleIndex; from semble.types import ContentType; assert SembleIndex.from_path(sys.argv[1], content=list(ContentType)).loaded_from_disk, "Semble rebuilt the index"' \
    "${SEMBLE_REPO}"
