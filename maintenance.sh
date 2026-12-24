#!/bin/bash

# Define Paths (Use absolute paths for Cron safety)
BASE_DIR="/root/bolpatra-automation"
DATA_DIR="$BASE_DIR/data"
LOGS_DIR="$BASE_DIR/data/logs"


# 1. Clean up data older than 7 days
# Logic: Look in DATA_DIR. If path is LOGS_DIR, prune (skip it). 
# OR (-o), if it is a file (-type f) and older than 7 days (-mtime +7), delete it.
find "$DATA_DIR" -path "$LOGS_DIR" -prune -o -type f -mtime +7 -exec rm -f {} +

# Optional: Remove empty directories left behind (excluding logs)
find "$DATA_DIR" -path "$LOGS_DIR" -prune -o -type d -empty -delete

cd "$BASE_DIR" || exit

# 2. Save Docker worker and app logs to a dated file
TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
/usr/bin/docker compose logs worker --timestamps > "$LOGS_DIR/worker_logs_$TIMESTAMP.log"
/usr/bin/docker compose logs app --timestamps > "$LOGS_DIR/app_logs_$TIMESTAMP.log"

# 3. Restart Docker Compose
/usr/bin/docker compose down
/usr/bin/docker compose up -d