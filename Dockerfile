FROM python:3.13-slim
WORKDIR /app
COPY app.py ./
COPY fluxora ./fluxora
COPY sql ./sql
COPY web ./web
RUN useradd --system --create-home fluxora && mkdir /data && chown fluxora /data
USER fluxora
ENV FLUXORA_HOST=0.0.0.0 FLUXORA_PORT=8080 FLUXORA_DB_PATH=/data/fluxora.db PYTHONUNBUFFERED=1
VOLUME /data
EXPOSE 8080
HEALTHCHECK CMD python -c "import os,urllib.request as r; r.urlopen('http://127.0.0.1:%s/api/health' % (os.getenv('PORT') or os.getenv('FLUXORA_PORT')))"
CMD ["python", "app.py"]
