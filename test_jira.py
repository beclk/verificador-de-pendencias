
from flask import current_app

from app import app
from database import get_source_credentials
from connectors.jira import get_open_tasks_due_until_today


SOURCE_ID = 4


with app.app_context():
    source = get_source_credentials(app, SOURCE_ID)

    if source is None:
        print(f"Fonte {SOURCE_ID} não encontrada.")
    else:
        try:
            tasks = get_open_tasks_due_until_today(
                source["site_url"],
                source["email"],
                source["token"]
            )

            print(f"\nTarefas encontradas: {len(tasks)}\n")

            for task in tasks:
                print(f"Chave: {task['key']}")
                print(f"Título: {task['title']}")
                print(f"Vencimento: {task['due_date']}")
                print(f"Status: {task['status']}")
                print(f"Projeto: {task['project']}")
                print(f"Link: {task['url']}")
                print("-" * 50)

        except RuntimeError as error:
            print(f"Erro na busca: {error}")
