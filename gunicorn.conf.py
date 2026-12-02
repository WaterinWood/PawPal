# gunicorn settings for PawPal (override with env vars, e.g. PORT, WEB_CONCURRENCY)
import os

bind = f"0.0.0.0:{os.environ.get('PORT', '8000')}"
workers = int(os.environ.get('WEB_CONCURRENCY', '2'))
threads = int(os.environ.get('GUNICORN_THREADS', '4'))
timeout = 150            # photo scans / AI answers can take a while
accesslog = '-'
errorlog = '-'
forwarded_allow_ips = os.environ.get('FORWARDED_ALLOW_IPS', '127.0.0.1')
# Load the app once in the master before forking, so start-up work (database column upgrades,
# token back-fill, secret-key creation) runs exactly once instead of racing in every worker.
preload_app = True
