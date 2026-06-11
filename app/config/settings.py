from dotenv import load_dotenv
import os
import sys

from app.utils.resource import resource_path


env_path = resource_path(".env")

load_dotenv(env_path)

API_VERSION=os.getenv("API_VERSION")
DATABASE_URL = os.getenv("DATABASE_URL")
TENANT_ID=os.getenv("TENANT_ID")
CLIENT_APP_ID=os.getenv("CLIENT_APP_ID")
CLIENT_APP_PASSWORD=os.getenv("CLIENT_APP_PASSWORD")
REDIRECT_URI = os.getenv("REDIRECT_URI")
ENC_SECRET = os.getenv("ENC_SECRET")
LOGIN_URL = f"{os.getenv('APP_BASE_URL')}/oauth/login"
AUTHORITY = (
    f"https://login.microsoftonline.com/"
    f"{TENANT_ID}"
)

SCOPES = [
    "email",
    "499b84ac-1321-427f-aa17-267ca6975798/vso.work",
    "499b84ac-1321-427f-aa17-267ca6975798/vso.project"
]
def get_auth_headers(token,):
    return {
        "Authorization":
        f"Bearer {token}"
    }