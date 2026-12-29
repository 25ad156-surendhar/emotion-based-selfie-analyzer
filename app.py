"""
Root entrypoint for the Emotion-Based Selfie Analyzer Flask server.

Run locally with:
    python app.py
"""

from backend import create_app
from config import get_config

app = create_app()

if __name__ == "__main__":
    cfg = get_config()
    app.run(host=cfg.HOST, port=cfg.PORT, debug=cfg.DEBUG, load_dotenv=False)
