FROM python:3.13-slim
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app app
COPY models models
RUN useradd -m wl && mkdir -p /data && chown wl /data
USER wl
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
