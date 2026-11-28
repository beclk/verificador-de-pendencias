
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


@home_bp.route("/tasks", methods=["GET"])
def get_tasks():
    tz_name = request.args.get("tz") or get_settings(current_app)["timezone"]

    agenda = build_agenda(
        list_sources(current_app),
        lambda source_id: get_source_credentials(current_app, source_id),
        tz_name,
        logger=current_app.logger,
    )
    return jsonify(agenda)

