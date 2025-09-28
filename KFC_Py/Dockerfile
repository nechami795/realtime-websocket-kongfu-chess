FROM python:3.10

WORKDIR /app
COPY . .

RUN apt-get update && apt-get install -y ca-certificates

RUN pip install --trusted-host pypi.org --trusted-host files.pythonhosted.org --no-cache-dir -r requirements.txt

CMD ["python", "server.py"]
