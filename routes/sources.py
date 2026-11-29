
from urllib.parse import urlparse


from flask import Blueprint, current_app, jsonify, request

from connectors import google_calendar, jira
from database import (
    create_source,
    delete_source,
    get_settings,
    get_source_credentials,
    list_sources,
    set_source_active,
)
from services import cache
from services.agenda import SOURCE_GCAL, SOURCE_JIRA, SOURCE_TYPES, resolve_timezone

sources_bp = Blueprint("sources", __name__)


def normalize_site_url(value):
    if not isinstance(value, str):
        return None

    value = value.strip().rstrip("/")
    parsed = urlparse(value)

    if (
        parsed.scheme not in ("http", "https")
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
    ):
        return None

    return value


def _validate_jira(data):
    site_url = normalize_site_url(data.get("site_url"))
    email = data.get("email")
    token = data.get("token")

    if not site_url:
        return None, "Endereço do Jira inválido."
    if not isinstance(email, str) or not email.strip() or len(email) > 254:
        return None, "E-mail inválido."
    if not isinstance(token, str) or not token.strip() or len(token) > 4096:
        return None, "Token inválido."

    return (site_url, email.strip(), token.strip()), None


def _validate_gcal(data):
    ical_url = google_calendar.normalize_ical_url(data.get("token"))
    label = (data.get("email") or "").strip() or "Minha agenda"

    if not google_calendar.is_valid_ical_url(ical_url) or len(ical_url) > 4096:
        return None, "Endereço iCal inválido (precisa começar com https://)."
    if len(label) > 254:
        return None, "Nome da agenda muito longo."

    # Testa antes de salvar: link errado não vira fonte quebrada.
    check = google_calendar.test_connection(ical_url)
    if not check["success"]:
        return None, check["message"]

    # site_url/email guardam só dados exibíveis; a URL secreta vai no token.
    return ("https://calendar.google.com", label, ical_url), None


VALIDATORS = {SOURCE_JIRA: _validate_jira, SOURCE_GCAL: _validate_gcal}


@sources_bp.route("/", methods=["GET"])
def get_sources():
    return jsonify(list_sources(current_app))


@sources_bp.route("/", methods=["POST"])
def add_source():
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "Envie os dados em formato JSON."}), 400

    source_type = data.get("source_type")
    if source_type not in SOURCE_TYPES:
        return jsonify({"error": "Tipo de fonte não suportado."}), 400

    values, error = VALIDATORS[source_type](data)
    if error:
        return jsonify({"error": error}), 400

    site_url, email, token = values

    try:
        source_id = create_source(current_app, source_type, site_url, email, token)
    except Exception:
        current_app.logger.exception("Falha ao cadastrar fonte.")
        return jsonify({"error": "Não foi possível cadastrar a fonte."}), 500

    return jsonify({
        "message": "Fonte cadastrada.",
        "source": {
            "id": source_id,
            "source_type": source_type,
            "site_url": site_url,
            "email": email,
            "active": True,
        },
    }), 201


@sources_bp.route("/<int:source_id>", methods=["DELETE"])
def remove_source(source_id):
    if not delete_source(current_app, source_id):
        return jsonify({"error": "Fonte não encontrada."}), 404
    cache.invalidate(source_id)
    return jsonify({"message": "Fonte removida."})


@sources_bp.route("/<int:source_id>", methods=["PATCH"])
def update_source(source_id):
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get("active"), bool):
        return jsonify({"error": "Envie {\"active\": true|false}."}), 400
    if not set_source_active(current_app, source_id, data["active"]):
        return jsonify({"error": "Fonte não encontrada."}), 404
    cache.invalidate(source_id)
    return jsonify({"message": "Fonte atualizada.", "active": data["active"]})


@sources_bp.route("/<int:source_id>/test", methods=["POST"])
def test_source(source_id):
    try:
        source = get_source_credentials(current_app, source_id)

        if source is None:
            return jsonify({"success": False, "message": "Fonte não encontrada."}), 404

        if source["source_type"] == SOURCE_JIRA:
            result = jira.test_connection(
                source["site_url"], source["email"], source["token"]
            )
        elif source["source_type"] == SOURCE_GCAL:
            tz = resolve_timezone(get_settings(current_app)["timezone"])
            result = google_calendar.test_connection(source["token"], tz)
        else:
            return jsonify({
                "success": False, "message": "Tipo de fonte não suportado."
            }), 400

        return jsonify(result), 200 if result["success"] else 400

    except Exception:
        current_app.logger.exception("Falha ao testar a fonte %s.", source_id)
        return jsonify({
            "success": False, "message": "Erro interno ao testar a conexão."
        }), 500

