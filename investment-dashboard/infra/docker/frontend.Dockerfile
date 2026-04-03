FROM python:3.12-slim

WORKDIR /app

RUN pip install --no-cache-dir streamlit==1.39.0 requests

COPY frontend /app

EXPOSE 8501

CMD ["streamlit", "run", "app.py", "--server.address", "0.0.0.0", "--server.port", "8501"]