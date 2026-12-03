FROM node:22-bookworm-slim AS viewer
WORKDIR /build
COPY package.json package-lock.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund
COPY src ./src
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
COPY catalog.py catalog_features.py local_trash.py studio_launch.py ./
COPY web ./web
COPY --from=viewer /build/web/viewer.bundle.js /build/web/viewer.bundle.js.LEGAL.txt ./web/
COPY LICENSE THIRD_PARTY_NOTICES.txt ./
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
USER 10001:10001
EXPOSE 8068
CMD ["python", "-B", "catalog.py", "--root", "/models", "--host", "0.0.0.0", "--locked-root", "--no-open", "--read-only"]
