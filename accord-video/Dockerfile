FROM node:22-bookworm-slim

ENV DEBIAN_FRONTEND=noninteractive \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright

# System media, fonts (including ₹ rupee & ⏩ emoji glyphs), and certs
RUN apt-get update && apt-get install -y --no-install-recommends \
      ca-certificates \
      ffmpeg \
      fonts-dejavu-core \
      fonts-liberation \
      fonts-noto-color-emoji \
      fonts-noto-core \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Node dependencies first for optimal Docker layer caching
COPY package.json package-lock.json ./
RUN npm ci \
    && npx playwright install --with-deps chromium \
    && npx remotion browser ensure \
    && rm -rf /var/lib/apt/lists/*

# Copy pipeline source (clips/ and out/ are bind-mounted at runtime)
COPY tsconfig.json README.md ./
COPY capture ./capture
COPY film ./film

RUN mkdir -p /app/clips /app/out

CMD ["npm", "run", "render"]
