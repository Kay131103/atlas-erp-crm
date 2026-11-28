FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY guardrails.py .
COPY server_http.py .
COPY web_ui.py .
COPY mock_erp/ mock_erp/
COPY mcp_server/ mcp_server/

EXPOSE 7860

CMD ["python", "server_http.py"]
