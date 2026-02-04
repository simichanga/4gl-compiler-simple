# Dockerfile for 4GL Compiler
# A scalable compiler implementation for Informix 4GL language

FROM python:3.11-slim AS base

# Set environment variables
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app/src

# Install system dependencies required for llvmlite and native compilation
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    llvm \
    llvm-dev \
    clang \
    lld \
    && rm -rf /var/lib/apt/lists/*

# Set working directory
WORKDIR /app

# Copy requirements first for better caching
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy source code
COPY src/ ./src/
COPY typings/ ./typings/
COPY test_cases/ ./test_cases/
COPY tests/ ./tests/

# Copy build scripts
COPY scripts/ ./scripts/

# Create output directory
RUN mkdir -p /app/output

# Make scripts executable
RUN chmod +x /app/scripts/*.sh

# Set default command
ENTRYPOINT ["python", "src/main.py"]
CMD ["--help"]
