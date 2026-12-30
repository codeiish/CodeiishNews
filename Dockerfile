FROM python:3.12-slim
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
RUN useradd --system --uid 10001 bot && mkdir data && chown bot data
USER bot
ENV PYTHONUNBUFFERED=1
CMD ["python", "-m", "app.main"]
