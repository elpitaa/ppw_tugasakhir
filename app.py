import os

from flask import Flask, render_template

from modules.kositasi import kositasi_bp
from modules.pagerank import pagerank_bp


def create_app():
    app = Flask(__name__, template_folder="templates")
    app.secret_key = os.environ.get("FLASK_SECRET_KEY") or os.urandom(32)

    app.register_blueprint(pagerank_bp)
    app.register_blueprint(kositasi_bp)

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/healthz")
    def healthcheck():
        return {"status": "ok"}

    return app


app = create_app()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
