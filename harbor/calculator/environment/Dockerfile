FROM node:24-bookworm

RUN npm install -g --ignore-scripts @earendil-works/pi-coding-agent@1.6.1 \
    && pi --version

WORKDIR /app
COPY calculator.js calculator.test.js package.json ./
