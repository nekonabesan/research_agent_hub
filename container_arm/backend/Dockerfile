FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

# System packages
RUN apt-get update && apt-get install -y \
    build-essential \
    curl \
    git \
    && rm -rf /var/lib/apt/lists/*

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

# Copy project files first
COPY backend/ .

# Install dependencies
RUN uv sync --no-dev --frozen

# FastAPI port
EXPOSE 8000

CMD ["uv", \
    "run", \
    "uvicorn", \
    "src.research_agent.main:app", \
    "--host", \
    "0.0.0.0", \
    "--port", \
    "8000", \
    "--reload" \
]