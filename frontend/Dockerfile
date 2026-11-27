# Voxline website (Next.js). /api/* is proxied to the backend; the backend address is baked in at build time.
FROM node:20-alpine AS build
WORKDIR /app
ARG BACKEND_URL=http://backend:8000
ENV BACKEND_URL=$BACKEND_URL NEXT_TELEMETRY_DISABLED=1
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
# Dev dependencies stay: `next start` needs TypeScript to read next.config.ts.
RUN npm run build

FROM node:20-alpine
WORKDIR /app
ARG BACKEND_URL=http://backend:8000
ENV NODE_ENV=production BACKEND_URL=$BACKEND_URL NEXT_TELEMETRY_DISABLED=1
COPY --from=build --chown=node:node /app/package.json /app/next.config.ts ./
COPY --from=build --chown=node:node /app/node_modules ./node_modules
COPY --from=build --chown=node:node /app/.next ./.next
COPY --from=build --chown=node:node /app/public ./public
USER node
EXPOSE 3000
CMD ["npx", "next", "start", "-H", "0.0.0.0", "-p", "3000"]
