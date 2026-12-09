"""One process owns the analysis queue; threads serve short HTTP requests."""

import os

bind = f"0.0.0.0:{os.environ.get('PORT', '8000')}"
workers = 1
worker_class = "gthread"
threads = 4
accesslog = "-"
errorlog = "-"
