FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_INDEX_URL=https://mirrors.aliyun.com/pypi/simple/ \
    PIP_TRUSTED_HOST=mirrors.aliyun.com \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

RUN pip install --no-cache-dir "qq-botpy>=1.2.1" "openai>=1.40.0"

COPY bot.py /app/bot.py
COPY introspect.py /app/introspect.py
COPY onebot_bot.py /app/onebot_bot.py

CMD ["python", "/app/bot.py"]
