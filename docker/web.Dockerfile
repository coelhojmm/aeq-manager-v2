# Interface (React) compilada e servida por nginx, que também encaminha /api para a API.
# Assim o navegador vê uma só origem (o cookie de sessão SameSite=Strict funciona).
FROM node:22-alpine AS build
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend ./
RUN npm run build

FROM nginx:1.29-alpine
COPY docker/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /web/dist /usr/share/nginx/html
EXPOSE 80
