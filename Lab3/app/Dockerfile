FROM python:3.12-slim

WORKDIR /app

# Tạo user non-root để chạy ứng dụng an toàn
RUN useradd --create-home --uid 10001 appuser

COPY src/main.py ./main.py

USER 10001

EXPOSE 8080

CMD ["python", "main.py"]
