FROM python:3.11-slim

# Install system dependencies
RUN apt-get update && \
    apt-get install -y iputils-ping supervisor nano && \
    apt-get clean && rm -rf /var/lib/apt/lists/*

# Set working directory
WORKDIR /app

# Copy app files
COPY app.py .
COPY nmea_logger.py .
COPY requirements.txt .
COPY supervisord.conf /etc/supervisord.conf
COPY amw.png .
COPY ibm.png .
# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Expose Streamlit port
EXPOSE 8501

# Start both services
CMD ["/usr/bin/supervisord", "-c", "/etc/supervisord.conf"]
