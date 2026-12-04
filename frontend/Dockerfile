FROM node:24-alpine AS build
WORKDIR /srv
ARG VITE_TRUSTREFUND_AUTH_MODE=local
ARG VITE_ENTRA_CLIENT_ID=
ARG VITE_ENTRA_TENANT_ID=
ARG VITE_ENTRA_API_SCOPE=
ENV VITE_TRUSTREFUND_AUTH_MODE=$VITE_TRUSTREFUND_AUTH_MODE \
    VITE_ENTRA_CLIENT_ID=$VITE_ENTRA_CLIENT_ID \
    VITE_ENTRA_TENANT_ID=$VITE_ENTRA_TENANT_ID \
    VITE_ENTRA_API_SCOPE=$VITE_ENTRA_API_SCOPE
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM nginxinc/nginx-unprivileged:1.29-alpine
COPY nginx.conf /etc/nginx/templates/default.conf.template
COPY --from=build /srv/dist /usr/share/nginx/html
ENV TRUSTREFUND_API_HOST=agent
EXPOSE 8080
