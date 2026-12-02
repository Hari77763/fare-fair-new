FROM node:20-alpine AS build
WORKDIR /web
COPY frontend/package*.json ./
RUN npm ci
COPY frontend ./
ARG API_INTERNAL_URL=http://backend:8000
ENV API_INTERNAL_URL=$API_INTERNAL_URL
RUN npm run build

FROM node:20-alpine
WORKDIR /web
ENV NODE_ENV=production API_INTERNAL_URL=http://backend:8000
COPY --from=build /web ./
EXPOSE 3000
CMD ["npm", "run", "start"]
