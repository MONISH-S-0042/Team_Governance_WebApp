from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse
from msal import ConfidentialClientApplication
from app.config.settings import BOT_APP_ID, BOT_APP_PASSWORD, AUTHORITY, REDIRECT_URI, SCOPES

router = APIRouter()
msal_app = ConfidentialClientApplication(
    client_id=BOT_APP_ID,
    client_credential=BOT_APP_PASSWORD,
    authority=AUTHORITY
)


@router.get("/oauth/login")
def login():
    auth_url = msal_app.get_authorization_request_url(scopes=SCOPES, redirect_uri=REDIRECT_URI,prompt="select_account")
    return RedirectResponse(auth_url)


@router.get("/oauth/callback")
def callback(request: Request, code: str = None, error: str = None, error_description: str = None):
    # Azure error handling
    if error:
        print("OAuth Error:", error)
        print(error_description)
        return RedirectResponse(url="/configure?error=OAuth login failed", status_code=303)
    token_response = msal_app.acquire_token_by_authorization_code(
        code=code,
        scopes=SCOPES,
        redirect_uri=REDIRECT_URI
    )
    print(token_response)
    if "access_token" not in token_response:
        return RedirectResponse(url="/configure?error=OAuth token failed", status_code=303)
    request.session["token"] = token_response["access_token"]
    return RedirectResponse(url="/dashboard", status_code=303)