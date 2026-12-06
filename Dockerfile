FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY monitor.py openminion_agent.py ./
COPY fixtures ./fixtures
ENTRYPOINT ["python3", "monitor.py"]
CMD ["--input", "fixtures/scenario.json"]
