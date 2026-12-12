FROM python:3.12-slim
WORKDIR /demo
COPY app.py .
RUN python -m pip install --no-cache-dir "flask>=3,<4"
CMD ["python", "app.py"]
