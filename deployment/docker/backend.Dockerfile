# One image for the API, the MCP server and the pipeline job; each service overrides the command.
FROM python:3.12-slim AS build
WORKDIR /build
COPY requirements.txt .
RUN pip install --no-cache-dir --no-compile --prefix=/install -r requirements.txt

FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
RUN useradd --uid 10001 --no-create-home app && mkdir /data && chown app /data
COPY --from=build /install /usr/local
WORKDIR /app
COPY core core
COPY pipelines pipelines
COPY agents agents
COPY mcp_server mcp_server
COPY backend backend
COPY data_generator data_generator
COPY sql sql
USER 10001
EXPOSE 8080
CMD ["sh", "-c", "exec uvicorn backend.main:create_app --factory --host 0.0.0.0 --port ${PORT:-8080} --no-access-log"]
