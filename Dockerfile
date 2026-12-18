FROM python:3.14-slim

WORKDIR /app
ENV PYTHONUNBUFFERED=1

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY database.py download_data.py import_beijing.py import_porto.py .

CMD ["python", "import_beijing.py"]
