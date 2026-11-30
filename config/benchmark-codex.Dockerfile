# Extend an existing Harbor task image with a shared, preinstalled Codex toolchain.
ARG TASK_BASE_IMAGE
FROM node:22.22.0-bookworm-slim@sha256:dd9d21971ec4395903fa6143c2b9267d048ae01ca6d3ea96f16cb30df6187d94 AS toolchain

RUN apt-get update \
    && apt-get install -y --no-install-recommends ripgrep=13.0.0-4+b2 \
    && rm -rf /var/lib/apt/lists/*
RUN npm install --global --prefix /opt/benchmark-codex --no-audit --no-fund \
        @openai/codex@0.171.0 @colbymchenry/codegraph@1.6.6 \
    && cp /usr/local/bin/node /usr/bin/rg /opt/benchmark-codex/bin/ \
    && cp -a /usr/local/lib/node_modules/npm /opt/benchmark-codex/lib/node_modules/ \
    && ln -s ../lib/node_modules/npm/bin/npm-cli.js /opt/benchmark-codex/bin/npm

FROM ${TASK_BASE_IMAGE}
COPY --from=toolchain /opt/benchmark-codex/ /usr/local/
RUN codex_check_home="$(mktemp -d "${HOME}/.benchmark-codex-check.XXXXXX")" \
    && test "$(CODEX_HOME="$codex_check_home" codex --version)" = 'codex-cli 0.171.0' \
    && test "$(node --version)" = 'v22.22.0' \
    && test "$(npm --version)" = '10.9.4' \
    && test "$(codegraph --version)" = '1.6.6' \
    && rg --version \
    && rm -rf "${codex_check_home:?}"
