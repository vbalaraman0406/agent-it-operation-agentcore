FROM python:3.13-slim

WORKDIR /app

# Install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy agent code
COPY . .

# AgentCore Runtime expects the handler function
ENV PYTHONUNBUFFERED=1
ENV AGENT_TYPE=supervisor

# Entry point for AgentCore Runtime
CMD ["python", "-m", "agent"]
