
from urllib.parse import urlparse

from flask import Flask, jsonify, request

from config import Config
from database import init_db
from routes.home import home_bp
from routes.settings import settings_bp
from routes.sources import sources_bp

LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}


def _is_local(host):
    return (host or "").strip("[]").lower() in LOCAL_HOSTS


def create_app(config=Config):
    app = Flask(__name__)
    app.config.from_object(config)

    init_db(app)

    @app.before_request
    def only_local_requests():
        # O app guarda tokens: só responde a quem acessa por localhost
        # (bloqueia DNS rebinding) e, em escrita, só aceita origem local
        # (bloqueia CSRF de sites abertos no mesmo navegador).
        if not _is_local(urlparse("//" + (request.host or "")).hostname):
            return jsonify({"error": "Acesso permitido só via localhost."}), 403

        if request.method not in ("GET", "HEAD", "OPTIONS"):
            origin = request.headers.get("Origin") or request.headers.get("Referer")
            if origin and not _is_local(urlparse(origin).hostname):
                return jsonify({"error": "Origem não permitida."}), 403

    @app.after_request
    def security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        return response

    app.register_blueprint(home_bp)
    app.register_blueprint(sources_bp, url_prefix="/sources")
    app.register_blueprint(settings_bp, url_prefix="/settings")

    return app


app = create_app()


if __name__ == "__main__":
    import os
    from services import notifier

    # Debug desligado por padrão: o debugger do Werkzeug executa código.
    debug = os.environ.get("APP_DEBUG", "0") == "1"
    app.debug = debug
    notifier.start(app)
    app.run(host="127.0.0.1", debug=debug, port=int(os.environ.get("APP_PORT", "5000")))
