
from flask import Flask

from config import Config
from database import init_db
from routes.home import home_bp
from routes.settings import settings_bp
from routes.sources import sources_bp


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    init_db(app)

    app.register_blueprint(home_bp)
    app.register_blueprint(sources_bp, url_prefix="/sources")
    app.register_blueprint(settings_bp, url_prefix="/settings")

    return app


app = create_app()


if __name__ == "__main__":
    import os
    from services import notifier

    debug = os.environ.get("APP_DEBUG", "1") == "1"
    app.debug = debug
    notifier.start(app)
    app.run(debug=debug, port=int(os.environ.get("APP_PORT", "5000")))
