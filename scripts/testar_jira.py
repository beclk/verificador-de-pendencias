"""Lista no terminal as tarefas de uma fonte Jira cadastrada.

Uso:  python -m scripts.testar_jira <id_da_fonte>
"""

import sys

from app import app
from connectors.jira import get_open_tasks_due_until
from database import get_source_credentials, list_sources


def main():
    if len(sys.argv) < 2:
        print("Fontes cadastradas:")
        for s in list_sources(app):
            print(f"  #{s['id']}  {s['source_type']:<16} {s['email']}")
        print("\nUso: python -m scripts.testar_jira <id>")
        return

    source = get_source_credentials(app, int(sys.argv[1]))
    if source is None or source["source_type"] != "Jira":
        print("Fonte Jira não encontrada.")
        return

    try:
        tasks = get_open_tasks_due_until(source["site_url"], source["email"], source["token"])
    except RuntimeError as error:
        print(f"Erro na busca: {error}")
        return

    print(f"\nTarefas encontradas: {len(tasks)}\n")
    for task in tasks:
        print(f"{task['key']:<12} {task['due_date'] or '-':<11} {task['status']:<14} {task['title']}")
        print(f"{'':12} {task['url']}")


if __name__ == "__main__":
    main()
