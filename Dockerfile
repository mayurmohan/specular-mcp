# ── Stage 1: Java 21 for TLC ──────────────────────────────────────────────────
FROM eclipse-temurin:21-jre-jammy AS java-base


# ── Stage 2: final image ──────────────────────────────────────────────────────
FROM python:3.12-slim

# Java runtime (needed by TLC inside Specular)
COPY --from=java-base /opt/java/openjdk /opt/java/openjdk
ENV JAVA_HOME=/opt/java/openjdk
ENV PATH="${JAVA_HOME}/bin:${PATH}"

# Specular scripts — copied from local source at build time
COPY specular/ /opt/specular/

# MCP server Python dependencies
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# MCP server source
COPY server.py report_renderer.py ./

# Job state directory (overridden by an emptyDir volume in k8s)
ENV JOBS_DIR=/tmp/specular-jobs
ENV SPECULAR_PIPELINE=/opt/specular/scripts/launch/launch_pipeline.sh
ENV SPECULAR_CODE_ANALYSIS=/opt/specular/scripts/launch/launch_code_analysis.sh

EXPOSE 8000

# Run as non-root
RUN useradd -m -u 1001 appuser && chown -R appuser /app
USER appuser

CMD ["python", "server.py"]
