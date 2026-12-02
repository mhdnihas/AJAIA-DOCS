# Vercel serverless entrypoint. All /api/* requests are rewritten here (see vercel.json).
from app.main import app  # noqa: F401
