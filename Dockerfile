FROM python:3.12-slim
ARG SOURCE_REVISION=unknown
LABEL org.opencontainers.image.source="https://github.com/Alon-ds/just4park" \
      org.opencontainers.image.revision="${SOURCE_REVISION}"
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
