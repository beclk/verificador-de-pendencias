
import os

from cryptography.fernet import Fernet, InvalidToken
from dotenv import load_dotenv

load_dotenv()


def get_cipher():
    key = os.environ.get("TOKEN_ENCRYPTION_KEY")

    if not key:
        raise RuntimeError(
            "A variável TOKEN_ENCRYPTION_KEY não foi configurada."
        )

    return Fernet(key.encode())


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
