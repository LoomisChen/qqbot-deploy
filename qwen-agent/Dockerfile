FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_INDEX_URL=https://mirrors.aliyun.com/pypi/simple/ \
    PIP_TRUSTED_HOST=mirrors.aliyun.com \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    GRADIO_ANALYTICS_ENABLED=False

WORKDIR /app

# [gui] pulls gradio 5.23.1 + modelscope_studio pinned by qwen-agent itself.
# soundfile is imported unconditionally by qwen_agent.utils.utils but missing
# from install_requires in 0.0.34, so install it explicitly.
RUN pip install --no-cache-dir "qwen-agent[gui]==0.0.34" \
 && pip install --no-cache-dir soundfile

COPY app.py /app/app.py

EXPOSE 8080
CMD ["python", "/app/app.py"]
