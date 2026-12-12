FROM node:22-alpine
ARG SOURCE_REVISION=unknown
LABEL org.opencontainers.image.source="https://github.com/Alon-ds/just4park" \
      org.opencontainers.image.revision="${SOURCE_REVISION}"
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN chmod +x /app/scripts/docker-entrypoint.sh
EXPOSE 5199
ENTRYPOINT ["/bin/sh", "/app/scripts/docker-entrypoint.sh"]
CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0", "--port", "5199", "--strictPort"]
