FROM python:3.12-slim
ARG SOURCE_REVISION=unknown
ARG SOURCE_BRANCH=unknown
LABEL org.opencontainers.image.source="https://github.com/Alon-ds/just4park" \
      org.opencontainers.image.revision="${SOURCE_REVISION}" \
      org.opencontainers.image.ref.name="${SOURCE_BRANCH}"
ENV JUST4PARK_SOURCE_REVISION=${SOURCE_REVISION} \
    JUST4PARK_SOURCE_BRANCH=${SOURCE_BRANCH}
WORKDIR /app
COPY pyproject.toml ./
COPY services ./services
COPY scripts ./scripts
COPY alembic ./alembic
COPY alembic.ini ./
COPY docs/rag ./docs/rag
RUN pip install --no-cache-dir .
# Voice search (ai-service only): ffmpeg decoder + Amazon Transcribe streaming SDK.
# --no-deps: amazon-transcribe pins an older awscrt than botocore[crt], so pip cannot resolve
# the `voice` extra; it works with the newer awscrt (verified end to end).
# Off by default so the other services keep slim images; enable with --build-arg WITH_VOICE=1.
ARG WITH_VOICE=0
RUN if [ "$WITH_VOICE" = "1" ]; then \
      apt-get update \
      && apt-get install -y --no-install-recommends ffmpeg \
      && rm -rf /var/lib/apt/lists/* \
      && pip install --no-cache-dir --no-deps "amazon-transcribe>=0.6,<1" \
      && pip install --no-cache-dir aiofile; \
    fi
EXPOSE 8001
CMD ["uvicorn", "services.user_service.main:app", "--host", "0.0.0.0", "--port", "8001"]
