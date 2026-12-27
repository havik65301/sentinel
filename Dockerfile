FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY . .
ENV PORT=8000
CMD ["sh", "-c", "flask db upgrade && exec gunicorn 'sentinel:create_app()' --bind \"0.0.0.0:${PORT}\""]
