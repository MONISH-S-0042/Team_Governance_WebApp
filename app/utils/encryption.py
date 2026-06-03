from cryptography.fernet import Fernet, InvalidToken

from app.config.settings import ENC_SECRET


cipher = Fernet(ENC_SECRET.encode())


def encrypt_secret(token):
    if token is None:
        return None
    return cipher.encrypt(token.encode()).decode()


def decrypt_secret(secret):
    if secret is None:
        return None
    try:
        return cipher.decrypt(secret.encode()).decode()
    except InvalidToken:
        raise Exception("Encrypted token corrupted or invalid")
    except Exception as e:
        raise Exception(f"Token decrypt failed: {str(e)}")