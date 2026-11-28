
import re
from datetime import datetime

from flask import Blueprint, current_app, jsonify, request

from database import get_settings, save_settings
from services.agenda import resolve_timezone

settings_bp = Blueprint("settings", __name__)

TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


@settings_bp.route("/", methods=["GET"])
def read_settings():
    return jsonify(get_settings(current_app))


@settings_bp.route("/", methods=["PUT"])
def update_settings():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Envie os dados em formato JSON."}), 400

    values = {}

    if "notify_time" in data:
        notify_time = data["notify_time"] or "08:00"
        if not isinstance(notify_time, str) or not TIME_RE.match(notify_time):
            return jsonify({"error": "Horário inválido (use HH:MM)."}), 400
        values["notify_time"] = notify_time

    if "timezone" in data:
        tz_name = data["timezone"] or "UTC"
        if not isinstance(tz_name, str) or str(resolve_timezone(tz_name)) != tz_name:
            return jsonify({"error": "Fuso horário desconhecido."}), 400
        values["timezone"] = tz_name

    if "timezone_mode" in data:
        if data["timezone_mode"] not in ("auto", "manual"):
            return jsonify({"error": "Modo de fuso inválido."}), 400
        values["timezone_mode"] = data["timezone_mode"]

    for key, low, high in (("lookahead_days", 0, 30), ("event_reminder_minutes", 0, 120)):
        if key in data:
            value = data[key]
            if isinstance(value, bool) or not isinstance(value, (int, str))                     or not str(value).isdigit() or not low <= int(value) <= high:
                return jsonify({"error": f"Valor inválido para {key} ({low}–{high})."}), 400
            values[key] = str(int(value))

    if "notify_enabled" in data:
        values["notify_enabled"] = "1" if data["notify_enabled"] else "0"

    if values:
        # Horário novo ainda por vir hoje? Libera um aviso nele.
        if "notify_time" in values:
            merged = {**get_settings(current_app), **values}
            now = datetime.now(resolve_timezone(merged["timezone"]))
            if now.strftime("%H:%M") < merged["notify_time"]:
                values["last_notified"] = ""
        save_settings(current_app, values)

    return jsonify(get_settings(current_app))


@settings_bp.route("/test-notification", methods=["POST"])
def test_notification():
    from services.notifier import notify_now

    if notify_now(current_app):
        return jsonify({"message": "Notificação enviada ao Windows."})
    return jsonify({
        "message": "Não deu para mostrar a notificação do sistema."
    }), 500
