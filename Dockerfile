FROM node:24-bookworm-slim AS ui
WORKDIR /ui
COPY frontend/package*.json ./
RUN --mount=type=secret,id=proxy_ca if [ -s /run/secrets/proxy_ca ]; then export NODE_EXTRA_CA_CERTS=/run/secrets/proxy_ca; fi && npm ci --no-audit --no-fund
COPY frontend/ .
RUN npm run build

FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 DATABASE_PATH=/data/shadowintel.db
WORKDIR /app
COPY requirements.txt .
RUN --mount=type=secret,id=proxy_ca \
    if [ -s /run/secrets/proxy_ca ]; then export PIP_CERT=/run/secrets/proxy_ca; fi && \
    pip install --no-cache-dir -r requirements.txt && \
    useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin intel && \
    install -d -m 0700 -o intel /data
COPY --chown=intel:intel *.py schema.sql ./
COPY --from=ui --chown=intel:intel /ui/dist frontend/dist
USER intel
EXPOSE 3000
HEALTHCHECK --interval=30s --timeout=4s --start-period=10s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:3000/health',timeout=3)"
CMD ["gunicorn","--no-control-socket","--bind","0.0.0.0:3000","--workers","1","--threads","4","--timeout","180","--umask","0077","corporate:create_app()"]
