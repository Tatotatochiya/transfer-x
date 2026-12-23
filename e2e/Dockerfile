# The tag must match @playwright/test in package.json: each release drives its
# own build of the browser.
FROM mcr.microsoft.com/playwright:v1.66.1-noble
WORKDIR /e2e
COPY package.json package-lock.json tsconfig.json ./
RUN npm ci
CMD ["npm", "test"]
