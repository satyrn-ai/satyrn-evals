FROM node:24-bookworm AS node

FROM python:3.14-bookworm

COPY --from=node /usr/local/ /usr/local/

RUN python -m pip install --no-cache-dir uv==0.12.19 \
    && npm install -g --ignore-scripts @earendil-works/pi-coding-agent@1.6.1 \
    && pi --version

COPY suite/base/pyproject.toml suite/base/uv.lock /opt/agentclinic/
RUN cd /opt/agentclinic \
    && UV_PROJECT_ENVIRONMENT=/opt/venv uv sync --frozen

WORKDIR /app
COPY suite/base/ .
