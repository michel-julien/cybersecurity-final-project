FROM python:3.12-slim

WORKDIR /app

COPY vulnerable/ ./vulnerable/

COPY sample-data/ ./sample-data/

COPY db/ ./db/

ENV SAMPLE_DATA_DIR=/app/sample-data DB_DIR=/app/db HOST=0.0.0.0 PORT=5001

EXPOSE 5001

CMD ["python3", "vulnerable/app.py"]
