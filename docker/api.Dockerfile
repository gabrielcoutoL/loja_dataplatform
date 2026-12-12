# API fake da loja.
FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir "fastapi>=0.115" "uvicorn>=0.30" tzdata
COPY api_loja /app/api_loja
ENV LOJA_API_HOST=0.0.0.0 \
    LOJA_API_PORTA=8000
EXPOSE 8000
CMD ["python", "-m", "api_loja"]
