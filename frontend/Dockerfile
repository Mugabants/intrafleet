FROM node:22-alpine
WORKDIR /app
RUN chown node:node /app
# Not root: a break-in through the website stays inside this unprivileged account.
USER node
COPY --chown=node:node package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY --chown=node:node . .
# next.config.mjs reads BACKEND_URL when the site is built, to forward /api/v1 calls to the API.
ARG BACKEND_URL=http://backend:8000
ENV BACKEND_URL=$BACKEND_URL
RUN npm run build
EXPOSE 3000
CMD ["npm", "start"]
