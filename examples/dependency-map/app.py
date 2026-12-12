"""Minimal HTTP entry point for the Compose demo's backend."""

from flask import Flask

app = Flask(__name__)


@app.get("/")
def home() -> dict[str, str]:
    return {"service": "dependency-map-demo"}


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000)
