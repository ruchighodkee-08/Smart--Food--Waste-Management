import os
# SQLite = single instance. One worker + threads is the safe setup.
bind = f"0.0.0.0:{os.environ.get('PORT', '8000')}"
workers = 1
threads = 4
timeout = 60
accesslog = "-"
