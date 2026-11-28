"""Sobe o app sem janela de console (usado pela inicialização do Windows).

Log em instance/app.log. Para parar: Gerenciador de Tarefas > pythonw.exe.
"""

import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
os.chdir(BASE)
sys.path.insert(0, BASE)
os.makedirs(os.path.join(BASE, "instance"), exist_ok=True)

log = open(os.path.join(BASE, "instance", "app.log"), "a", encoding="utf-8", buffering=1)
sys.stdout = sys.stderr = log

from app import app  # noqa: E402
from services import notifier  # noqa: E402

app.debug = False
notifier.start(app)
app.run(host="127.0.0.1", port=int(os.environ.get("APP_PORT", "5000")), debug=False, use_reloader=False)
