# RetroBridge v0.9.0 — Python 3.12 + Official rclone binary
# Author / Credits : Tokumeino (vibe-coded with Gemini)
# Date             : 12/2026

FROM rclone/rclone:1.68 AS rclone-bin

FROM python:3.12-slim
COPY --from=rclone-bin /usr/local/bin/rclone /usr/local/bin/rclone

WORKDIR /app
COPY src/ /app/

# Ensure all bundled code and default templates are readable by any non-root PUID:PGID
# and expose /scripts/project.py for convenient docker exec CLI invocations.
RUN chmod -R a+rX /app && ln -s /app/scripts /scripts

EXPOSE 7677
CMD ["python3", "-u", "/app/server.py"]
