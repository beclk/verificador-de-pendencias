
import os

from flask import Blueprint, current_app, jsonify, render_template, request

from database import get_settings, get_source_credentials, list_sources
from services.agenda import build_agenda

home_bp = Blueprint("home", __name__)


@home_bp.route("/")
def index():
    # Versão = data de modificação dos arquivos: força o navegador a
    # baixar CSS/JS novos sempre que eles mudarem (sem cache velho).
    static = os.path.join(current_app.root_path, "static")
    version = int(max(
        os.path.getmtime(os.path.join(static, name))
        for name in ("style.css", "script.js")
    ))
    return render_template("index.html", asset_version=version)


@home_bp.route("/health")
def health():
    return jsonify({"status": "ok"})


@home_bp.route("/tasks", methods=["GET"])
def get_tasks():
    # As fontes são consultadas em threads, onde `current_app` não existe:
    # passa o objeto real do app adiante.
    app = current_app._get_current_object()
    settings = get_settings(app)
    tz_name = request.args.get("tz") or settings["timezone"]

    agenda = build_agenda(
        list_sources(app),
        lambda source_id: get_source_credentials(app, source_id),
        tz_name,
        logger=app.logger,
        lookahead_days=int(settings.get("lookahead_days") or 0),
        use_cache=request.args.get("force") != "1",
    )
    return jsonify(agenda)

