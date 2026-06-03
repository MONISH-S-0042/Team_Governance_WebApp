from fastapi import FastAPI, Request, Form
import requests
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.responses import RedirectResponse
from starlette.middleware.sessions import SessionMiddleware
from app.routes.oauth import router as oauth_router
from app.collector.azure_devops import validate_devops_config
from app.services.governance_service import run_governance

app = FastAPI()

app.add_middleware(SessionMiddleware, secret_key="super_secret_key")
app.include_router(oauth_router)
app.mount("/static", StaticFiles(directory="frontend/static"), name="static")

templates = Jinja2Templates(directory="frontend/templates")

# temporary server-side storage
app.state.violations = []
app.state.current_token = None


@app.get("/")
def home(request: Request):
    config = request.session.get("config")
    if config:
        return RedirectResponse(url="/dashboard", status_code=303)
    return templates.TemplateResponse(request=request, name="home.html")


@app.get("/configure")
def get_configure(request: Request):
    error = request.query_params.get("error")
    return templates.TemplateResponse(request=request, name="configure.html", context={"error": error})


@app.post("/configure")
def configure_team(
    request: Request,
    org: str = Form(...),
    project: str = Form(...),
    team: str = Form(...),
    auth_type: str = Form(...),
    token: str = Form(None)
):
    if auth_type == "PAT":
        if not token:
            return RedirectResponse(url="/configure?error=PAT required", status_code=303)
        success, message = validate_devops_config(org, project, team, token)
        if not success:
            return RedirectResponse(url=f"/configure?error={message}", status_code=303)
        # safe browser session data
        request.session["config"] = {
            "org": org,
            "project": project,
            "team": team,
            "auth_type": auth_type,
        }
        # server-side temporary token
        app.state.current_token = token
        request.session["token"] = token
        return RedirectResponse(url="/dashboard", status_code=303)
    # OAuth flow
    request.session["config"] = {
        "org": org,
        "project": project,
        "team": team,
        "auth_type": auth_type,
    }
    return RedirectResponse(url="/oauth/login", status_code=303)


@app.get("/dashboard")
def dashboard(request: Request):
    config = request.session.get("config")
    if not config:
        return RedirectResponse(url="/configure", status_code=303)
    return templates.TemplateResponse(request=request, name="dashboard.html", context=config)


@app.post("/validate")
def validate_team(request: Request):
    config = request.session.get("config")
    if not config:
        return RedirectResponse(url="/configure", status_code=303)
    config = request.session.get("config")
    auth_type = config.get("auth_type")
    if auth_type == "PAT":
        token = request.session.get("token")
    else:
        token = request.session.get("token")
    if not token:
        return RedirectResponse(
            url="/configure?error=Session expired. Re-enter PAT",
            status_code=303
        )

    try:
        result = run_governance(
            config["org"],
            config["project"],
            config["team"],
            token
        )

    except Exception:
        return RedirectResponse(
            url="/configure?error=Invalid or expired token",
            status_code=303
        )
    violations = result.get("violations", [])
    app.state.violations = violations
    return RedirectResponse(url="/violations", status_code=303)


@app.get("/violations")
def violations_page(request: Request):
    violations = app.state.violations
    return templates.TemplateResponse(request=request, name="violations.html", context={"violations": violations})


@app.post("/reset")
def reset_config(request: Request):
    request.session.clear()
    app.state.violations = []
    app.state.current_token = None
    return RedirectResponse(url="/", status_code=303)

