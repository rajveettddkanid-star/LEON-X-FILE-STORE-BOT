FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /opt/bot
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY bot.py .
RUN useradd --uid 10001 --create-home botuser \
    && mkdir -p /opt/bot/data \
    && chown -R botuser:botuser /opt/bot
USER botuser
CMD ["python", "bot.py"]
