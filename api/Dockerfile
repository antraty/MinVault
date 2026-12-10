FROM python:3.11-slim@sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY requirements.lock /app/requirements.lock
RUN pip install --no-cache-dir --no-compile --require-hashes -r /app/requirements.lock

COPY portal /app/portal

USER 65534:65534

EXPOSE 8000

CMD ["uvicorn", "portal.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
