from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse
from msal import ConfidentialClientApplication
from app.collector.azure_devops import validate_devops_config
from app.config.settings import CLIENT_APP_ID, CLIENT_APP_PASSWORD, AUTHORITY, REDIRECT_URI
from app.db.database import SessionLocal
from app.db.models import User
from app.utils.encryption import encrypt_secret

router = APIRouter()

msal_app = ConfidentialClientApplication(
    client_id=CLIENT_APP_ID,
    client_credential=CLIENT_APP_PASSWORD,
    authority=AUTHORITY
)

LOGIN_SCOPES = [
    "email",
    "499b84ac-1321-427f-aa17-267ca6975798/vso.project",
    "499b84ac-1321-427f-aa17-267ca6975798/vso.work"
]

DEVOPS_SCOPES = [
    "499b84ac-1321-427f-aa17-267ca6975798/vso.project",
    "499b84ac-1321-427f-aa17-267ca6975798/vso.work"
]


@router.get("/oauth/login")
def oauth_login(mode: str = "login"):
    scopes = LOGIN_SCOPES if mode == "login" else DEVOPS_SCOPES
    auth_url = msal_app.get_authorization_request_url(
        scopes=scopes,
        redirect_uri=REDIRECT_URI,
        prompt="select_account",
        state=mode
    )
    return RedirectResponse(auth_url)


@router.get("/oauth/callback")
def callback(request: Request, code: str, state: str):
    scopes = LOGIN_SCOPES if state == "login" else DEVOPS_SCOPES
    token_response = msal_app.acquire_token_by_authorization_code(
        code=code,
        scopes=scopes,
        redirect_uri=REDIRECT_URI
    )

    if "access_token" not in token_response:
        return RedirectResponse(url="/login?error=OAuth failed", status_code=303)

    access_token = token_response["access_token"]
    db = SessionLocal()

    try:
        # WEBSITE LOGIN
        if state == "login":
            claims = token_response.get("id_token_claims", {})
            email = claims.get("preferred_username") or claims.get("email")
            microsoft_id = claims.get("oid")

            if not email:
                return RedirectResponse(url="/login?error=Unable to fetch email", status_code=303)

            user = db.query(User).filter(User.email == email).first()

            if not user:
                user = User(
                    email=email,
                    microsoft_id=microsoft_id,
                    auth_provider="MICROSOFT",
                    token=encrypt_secret(access_token),
                    devops_auth_type="OAUTH"
                )
                db.add(user)
                db.commit()
                db.refresh(user)
            else:
                # validate only if team already configured
                if user.team and user.team.org and user.team.project and user.team.team_name:
                    success, message = validate_devops_config(user.team.org, user.team.project, user.team.team_name, access_token)
                    if not success:
                        return RedirectResponse(url=f"/configure?error={message}", status_code=303)
                user.token = encrypt_secret(access_token)
                user.devops_auth_type = "OAUTH"
                db.commit()

            request.session["user_id"] = user.id
            return RedirectResponse(url="/dashboard", status_code=303)

        # DEVOPS CONNECT
        user_id = request.session.get("user_id")

        if not user_id:
            return RedirectResponse(url="/login", status_code=303)
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            return RedirectResponse(url="/login", status_code=303)
        
        if user.team and user.team.org and user.team.project and user.team.team_name:
            success, message = validate_devops_config(user.team.org, user.team.project, user.team.team_name, access_token)
            if not success:
                return RedirectResponse(url=f"/configure?error={message}", status_code=303)
        user.token = encrypt_secret(access_token)
        user.devops_auth_type = "OAUTH"
        db.commit()

        return RedirectResponse(url="/dashboard", status_code=303)
    finally:
        db.close()