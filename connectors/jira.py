
import requests
from requests.auth import HTTPBasicAuth


def test_connection(site_url, email, token):
    url = f"{site_url.rstrip('/')}/rest/api/3/myself"

    try:
        response = requests.get(
            url,
            auth=HTTPBasicAuth(email, token),
            headers={"Accept": "application/json"},
            timeout=10
        )
    except requests.Timeout:
        return {
            "success": False,
            "message": "O Jira demorou demais para responder."
        }
    except requests.RequestException:
        return {
            "success": False,
            "message": "Não foi possível comunicar com o Jira."
        }

    if response.status_code == 401:
        return {
            "success": False,
            "message": "Credenciais rejeitadas. Confira o e-mail e o API token."
        }

    if response.status_code == 403:
        return {
            "success": False,
            "message": "Acesso negado pelo servidor. Confira as permissões da conta."
        }

    if response.status_code == 404:
        return {
            "success": False,
            "message": (
                "A rota do Jira não foi encontrada. "
                "Confira o endereço-base cadastrado."
            )
        }

    if not response.ok:
        return {
            "success": False,
            "message": f"O servidor respondeu com HTTP {response.status_code}."
        }

    try:
        account = response.json()
    except requests.exceptions.JSONDecodeError:
        return {
            "success": False,
            "message": (
                "O servidor respondeu, mas não retornou JSON válido. "
                "Confira se o endereço cadastrado é o endereço-base do Jira."
            )
        }

    if not isinstance(account, dict) or not account.get("accountId"):
        return {
            "success": False,
            "message": (
                "A resposta não parece ser a resposta esperada da API do Jira."
            )
        }

    return {
        "success": True,
        "message": "Conexão com o Jira estabelecida.",
        "display_name": account.get("displayName", "Usuário Jira")
    }


def get_open_tasks_due_until(site_url, email, token, lookahead_days=0):
    """Tarefas abertas com vencimento até hoje + `lookahead_days` (inclui atrasadas).

    Obs.: o campo `duedate` do Jira é só data (sem hora). A classificação
    hoje/atrasada é feita em services/agenda.py com o fuso do usuário.
    """
    url = f"{site_url.rstrip('/')}/rest/api/3/search/jql"

    jql = (
        "assignee = currentUser() "
        f"AND duedate <= endOfDay(\"+{int(lookahead_days)}d\") "
        "AND statusCategory != Done "
        "ORDER BY duedate ASC"
    )

    tasks = []
    next_page_token = None

    while True:
        payload = {
            "jql": jql,
            "maxResults": 100,
            "fields": [
                "summary",
                "duedate",
                "status",
                "issuetype",
                "project",
                "priority"
            ]
        }

        if next_page_token:
            payload["nextPageToken"] = next_page_token

        try:
            response = requests.post(
                url,
                auth=HTTPBasicAuth(email, token),
                headers={
                    "Accept": "application/json",
                    "Content-Type": "application/json"
                },
                json=payload,
                timeout=20
            )
        except requests.Timeout:
            raise RuntimeError("O Jira demorou demais para responder.")
        except requests.RequestException:
            raise RuntimeError("Não foi possível comunicar com o Jira.")

        if not response.ok:
            raise RuntimeError(
                f"Erro na busca de tarefas: HTTP {response.status_code}."
            )

        try:
            data = response.json()
        except requests.exceptions.JSONDecodeError:
            raise RuntimeError("O Jira retornou uma resposta inválida.")

        for issue in data.get("issues", []):
            fields = issue.get("fields", {})

            tasks.append({
                "key": issue.get("key"),
                "title": fields.get("summary", "Sem título"),
                "due_date": fields.get("duedate"),
                "status": (fields.get("status") or {}).get("name"),
                "issue_type": (fields.get("issuetype") or {}).get("name"),
                "project": (fields.get("project") or {}).get("name"),
                "priority": (fields.get("priority") or {}).get("name"),
                "url": (
                    f"{site_url.rstrip('/')}/browse/{issue.get('key')}"
                )
            })

        next_page_token = data.get("nextPageToken")

        if not next_page_token:
            break

    return tasks


# Compatibilidade com o nome antigo.
def get_open_tasks_due_until_today(site_url, email, token):
    return get_open_tasks_due_until(site_url, email, token, 0)
