FROM node:26-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
# The build writes this address into the rewrites.
ARG API_URL=http://api:8010
RUN API_URL=$API_URL npm run build

FROM node:26-alpine
WORKDIR /app
COPY --from=build /app/.next/standalone ./
COPY --from=build /app/.next/static .next/static
COPY --from=build /app/public public
# The server also reads it, for the pages it draws itself.
ARG API_URL=http://api:8010
ENV NODE_ENV=production HOSTNAME=0.0.0.0 PORT=3000 API_URL=$API_URL
USER node
EXPOSE 3000
CMD ["node", "server.js"]
