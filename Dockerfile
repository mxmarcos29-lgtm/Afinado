FROM node:22-slim AS web
WORKDIR /web
RUN npm i -g pnpm@10
COPY web/package.json web/pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile
COPY web/ ./
RUN pnpm build

FROM python:3.13-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg tini && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY servidor/requirements.txt servidor/
RUN pip install --no-cache-dir -r servidor/requirements.txt
COPY servidor/cantoria servidor/cantoria
COPY pc pc
COPY --from=web /web/dist web/dist
ENV CANTORIA_DADOS=/data PYTHONUNBUFFERED=1 HOME=/data
WORKDIR /app/servidor
VOLUME /data
EXPOSE 8420
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8420/api/saude', timeout=4)"]
ENTRYPOINT ["tini", "--"]
CMD ["python", "-m", "cantoria"]
