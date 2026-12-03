# Add Foundation's guarded pytest runtime to a prepared SWE-bench task image.
ARG TASK_IMAGE=swebench-easy-indexed:harbor-r2
FROM ${TASK_IMAGE}

RUN uv pip install --system --python /opt/miniconda3/bin/python pytest==8.4.2 \
    && /opt/miniconda3/bin/python -m pytest --version
