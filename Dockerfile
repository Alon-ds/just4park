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
EXPOSE 8001
CMD ["uvicorn", "services.user_service.main:app", "--host", "0.0.0.0", "--port", "8001"]
