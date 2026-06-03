from datetime import datetime, timedelta

from msal import ConfidentialClientApplication

from app.config.settings import BOT_APP_ID, BOT_APP_PASSWORD, AUTHORITY, LOGIN_URL, SCOPES
from app.db.database import SessionLocal
from app.db.models import TeamConfig
from app.utils.encryption import decrypt_secret, encrypt_secret


msal_app = ConfidentialClientApplication(
    client_id=BOT_APP_ID,
    client_credential=BOT_APP_PASSWORD,
    authority=AUTHORITY
)


def get_valid_access_token(team):
    # token still valid
    if team.access_token and team.expires_at and datetime.utcnow() < team.expires_at:
        return decrypt_secret(team.access_token)

    # refresh token
    refresh_token = decrypt_secret(team.refresh_token)
    result = msal_app.acquire_token_by_refresh_token(
        refresh_token=refresh_token,
        scopes=SCOPES
    )

    if "access_token" not in result:
        raise Exception(f"OAuth refresh failed: {result}")

    db = SessionLocal()
    try:
        db_team = db.query(TeamConfig).filter(TeamConfig.id == team.id).first()

        new_access_token = result["access_token"]
        new_refresh_token = result.get("refresh_token", refresh_token)

        # SAVE ENCRYPTED
        db_team.access_token = encrypt_secret(new_access_token)
        db_team.refresh_token = encrypt_secret(new_refresh_token)
        db_team.expires_at = datetime.utcnow() + timedelta(seconds=result["expires_in"])

        db.commit()

        # RETURN PLAINTEXT
        return new_access_token

    finally:
        db.close()
        
