FROM python:3.12-slim AS builder

WORKDIR /build
COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1

COPY --from=builder /install /usr/local

WORKDIR /app
COPY app.py .

RUN useradd --uid 10001 --create-home --shell /sbin/nologin app
USER 10001

EXPOSE 5000

HEALTHCHECK --interval=10s --timeout=2s CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://localhost:5000/healthz',timeout=2).status==200 else 1)"

CMD ["python", "app.py"]
