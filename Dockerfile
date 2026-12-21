# ── Stage 1: build statehound + specular ──────────────────────────────────────
# We use a Rust builder to compile statehound/everystate from source, then
# copy the binaries into the final image.  If you have pre-built binaries in a
# private registry, replace this stage with a plain COPY.
FROM rust:1.80-slim AS statehound-builder

# Install statehound from the official repository.
# Pin the commit/tag in production so the build is reproducible.
RUN apt-get update && apt-get install -y --no-install-recommends \
        git ca-certificates \
    && rm -rf /var/lib/apt/lists/*

RUN git clone --depth 1 https://github.com/ahelwer/statehound /build/statehound
WORKDIR /build/statehound
RUN cargo build --release --bin statehound --bin everystate


# ── Stage 2: Specular Python source ───────────────────────────────────────────
FROM python:3.12-slim AS specular-src

RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Clone or COPY your Specular repo here.
# Replace with your internal repo URL / local COPY in production.
RUN git clone --depth 1 https://github.com/your-org/specular /opt/specular


# ── Stage 3: Java 21 for TLC ──────────────────────────────────────────────────
FROM eclipse-temurin:21-jre-jammy AS java-base


# ── Stage 4: final image ──────────────────────────────────────────────────────
FROM python:3.12-slim

# Java runtime (needed by TLC / statehound's internal TLC invocations)
COPY --from=java-base /opt/java/openjdk /opt/java/openjdk
ENV JAVA_HOME=/opt/java/openjdk
ENV PATH="${JAVA_HOME}/bin:${PATH}"

# statehound + everystate binaries
COPY --from=statehound-builder /build/statehound/target/release/statehound /usr/local/bin/statehound
COPY --from=statehound-builder /build/statehound/target/release/everystate  /usr/local/bin/everystate

# Specular scripts
COPY --from=specular-src /opt/specular /opt/specular

# MCP server Python dependencies
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# MCP server source
COPY server.py .

# Job state directory (overridden by an emptyDir volume in k8s)
ENV JOBS_DIR=/tmp/specular-jobs

EXPOSE 8000

# Run as non-root
RUN useradd -m -u 1001 appuser && chown -R appuser /app
USER appuser

CMD ["python", "server.py"]
