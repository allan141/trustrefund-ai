FROM node:24-alpine AS build
WORKDIR /srv
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM nginxinc/nginx-unprivileged:1.29-alpine
COPY nginx.conf /etc/nginx/templates/default.conf.template
COPY --from=build /srv/dist /usr/share/nginx/html
ENV TRUSTREFUND_API_HOST=agent
EXPOSE 8080
