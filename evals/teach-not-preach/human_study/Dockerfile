FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN mkdir -p data && chmod 777 data
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "7860"]
