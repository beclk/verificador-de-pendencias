
import os

from cryptography.fernet import Fernet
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
    return get_cipher().decrypt(encrypted_token.encode()).decode()
