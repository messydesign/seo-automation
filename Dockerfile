FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY config.yaml pull_moz.py pull_ga4.py write_sheet.py main.py ./
CMD ["python", "main.py"]
