FROM ghcr.io/astral-sh/uv:python3.14-trixie@sha256:aacd0adc5a22550481e9f2d0d74bf221b55f4d6180c65a6f9fe137314ed130ba

WORKDIR /app

RUN apt-get update && apt-get install -y \
    curl \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

RUN curl -sSf https://atlasgo.sh | sh

COPY pyproject.toml uv.lock ./

RUN uv sync --frozen --no-dev

COPY . .

RUN mkdir -p migrations

ENV ENVIRONMENT=docker

CMD ["uv", "run", "main.py"]