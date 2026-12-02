# Works on Fly.io, Koyeb, Railway, Google Cloud Run, or any Docker host.
FROM python:3.12-slim
WORKDIR /app
COPY felt ./felt
COPY games ./games
COPY public ./public
COPY server.py ./
ENV PORT=8000 DATA_DIR=/data PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["python", "server.py"]
