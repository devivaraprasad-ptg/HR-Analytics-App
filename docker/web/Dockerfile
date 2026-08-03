# HR Analytics — Phase 5 React UI (static nginx)
# Build from repo root (hr_project/HR):
#   docker build -f docker/web/Dockerfile -t hr-analytics-web:latest .

FROM node:20-alpine AS build
WORKDIR /app
COPY phase5/web/package.json phase5/web/package-lock.json ./
RUN npm ci
COPY phase5/web/ ./
RUN npm run build

FROM nginx:1.27-alpine
COPY docker/web/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
HEALTHCHECK --interval=15s --timeout=5s --start-period=10s --retries=5 \
  CMD wget -qO- http://127.0.0.1/ >/dev/null || exit 1
