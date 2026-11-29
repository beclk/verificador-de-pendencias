
import os

from cryptography.fernet import Fernet, InvalidToken
from dotenv import load_dotenv

ENV_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")

load_dotenv(ENV_PATH)


def ensure_key(env_path=ENV_PATH):
    """Primeira execução sem chave: gera uma e grava no .env.

    O .env não vai para o GitHub, então quem clona o projeto começa sem
    chave. Gerar aqui evita o erro ao cadastrar a primeira fonte.
    """
    if os.environ.get("TOKEN_ENCRYPTION_KEY"):
        return os.environ["TOKEN_ENCRYPTION_KEY"]

    key = Fernet.generate_key().decode()
    lines = [f"TOKEN_ENCRYPTION_KEY={key}"]
    if not os.environ.get("SECRET_KEY"):
        secret = Fernet.generate_key().decode()
        lines.append(f"SECRET_KEY={secret}")
        os.environ["SECRET_KEY"] = secret

    prefix = ""
    if os.path.exists(env_path):
        with open(env_path, encoding="utf-8") as f:
            if not f.read().endswith("\n"):
                prefix = "\n"
    with open(env_path, "a", encoding="utf-8") as f:
        f.write(prefix + "\n".join(lines) + "\n")

    os.environ["TOKEN_ENCRYPTION_KEY"] = key
    return key


def get_cipher():
    return Fernet(ensure_key().encode())


def encrypt_token(token):
    return get_cipher().encrypt(token.encode()).decode()


def decrypt_token(encrypted_token):
    try:
        return get_cipher().decrypt(encrypted_token.encode()).decode()
    except InvalidToken:
        # RuntimeError: a agenda mostra o erro só nesta fonte, sem derrubar a tela.
        raise RuntimeError(
            "Não foi possível ler o token salvo: a TOKEN_ENCRYPTION_KEY atual "
            "não é a mesma usada no cadastro. Confira o .env ou cadastre a fonte de novo."
        )
