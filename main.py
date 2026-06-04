from fastapi import FastAPI, Request, Form
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.responses import RedirectResponse
from starlette.middleware.sessions import SessionMiddleware
from app.routes.oauth import router as oauth_router
from app.routes.auth import router as auth_router
from app.collector.azure_devops import validate_devops_config
from app.services.governance_service import run_governance
from app.db.database import Base, engine, SessionLocal
from app.db.models import User, Violation
from app.services.violation_service import save_user_violations
from app.utils.encryption import encrypt_secret, decrypt_secret

app = FastAPI()

Base.metadata.create_all(bind=engine)

app.add_middleware(SessionMiddleware, secret_key="super_secret_key")
app.include_router(auth_router)
app.include_router(oauth_router)
app.mount("/static", StaticFiles(directory="frontend/static"), name="static")

templates = Jinja2Templates(directory="frontend/templates")


@app.get("/")
def home(request: Request):
    user_id = request.session.get("user_id")
    if user_id:
        return RedirectResponse(url="/dashboard", status_code=303)
    return RedirectResponse(url="/login", status_code=303)


@app.get("/configure")
def configure_page(request: Request):
    error = request.query_params.get("error")
    return templates.TemplateResponse(request=request, name="configure.html", context={"error": error})


@app.post("/configure")
def configure_team(
    request: Request,
    org: str = Form(...),
    project: str = Form(...),
    team_name: str = Form(...),
    auth_type: str = Form(...),
    token: str = Form(None)
):
    user_id = request.session.get("user_id")
    if not user_id:
        return RedirectResponse(url="/login", status_code=303)

    db = SessionLocal()
    team = team_name
    try:
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            return RedirectResponse(url="/login?error=login first", status_code=303)
        user.org = org
        user.project = project
        user.team = team
        
        if auth_type == "PAT":
            success, message = validate_devops_config(org, project, team, token)
            if not success:
                return RedirectResponse(url=f"/configure?error={message}", status_code=303)
            user.token = encrypt_secret(token)
            user.devops_auth_type = "PAT"
            db.commit()
            return RedirectResponse(url="/dashboard", status_code=303)

        db.commit()
        # Microsoft users already have OAuth token
        if user.auth_provider == "MICROSOFT":
            token = None
            try:
                if user.token:
                    token = decrypt_secret(user.token)
            except Exception:
                token = None
            # no token / broken token
            if not token:
                return RedirectResponse(url="/oauth/login?mode=login", status_code=303)
            success, message = validate_devops_config(org, project, team, token)
            # token expired or invalid
            if not success:
                return RedirectResponse(url="/oauth/login?mode=login", status_code=303)
            user.org = org
            user.project = project
            user.team = team
            user.devops_auth_type = "OAUTH"
            db.commit()
            return RedirectResponse(url="/dashboard", status_code=303)

        # Email/password users
        db.commit()
        return RedirectResponse(url="/oauth/login?mode=devops", status_code=303)
    finally:
        db.close()


@app.get("/dashboard")
def dashboard(request: Request):
    user_id = request.session.get("user_id")
    if not user_id:
        return RedirectResponse(url="/login", status_code=303)

    db = SessionLocal()

    try:
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            return RedirectResponse(url="/login", status_code=303)   
        if not user.org:
            return RedirectResponse(url="/configure", status_code=303)

        return templates.TemplateResponse(
            request=request,
            name="dashboard.html",
            context={
                "org": user.org,
                "project": user.project,
                "team": user.team,
                "auth_type": user.devops_auth_type
            }
        )
    finally:
        db.close()
        
@app.post("/validate")
def validate_team(request: Request):
    user_id = request.session.get("user_id")
    if not user_id:
        return RedirectResponse(url="/login", status_code=303)

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            return RedirectResponse(url="/login?error=Login first", status_code=303)
             
        if not user.token:
            return RedirectResponse(url="/configure?error=Connect DevOps first", status_code=303)

        token = decrypt_secret(user.token)
        try:
            result = run_governance(user.org, user.project, user.team, token)
        except Exception:
            return RedirectResponse(url="/configure?error=Invalid or expired token", status_code=303)

        violations = result.get("violations", [])
        save_user_violations(user, violations)
        return RedirectResponse(url="/violations/", status_code=303)
    finally:
        db.close()
        
@app.get("/violations")
def violations_page(request: Request):
    user_id = request.session.get("user_id")
    if not user_id:
        return RedirectResponse(url="/login", status_code=303)

    db = SessionLocal()
    try:
        rows = db.query(Violation).filter(Violation.user_id == user_id).all()

        grouped = {}
        for row in rows:
            if row.work_item_id not in grouped:
                grouped[row.work_item_id] = {
                    "id": row.work_item_id,
                    "title": row.title,
                    "assigned_to": {"person": row.assigned_to},
                    "state": row.state,
                    "current_sprint":row.current_sprint,
                    "expected_sprint":row.expected_sprint,
                    "work_item_url": row.work_item_url,
                    "violations": []
                }
            grouped[row.work_item_id]["violations"].append(row.violation_text)

        violations = list(grouped.values())

        return templates.TemplateResponse(
            request=request,
            name="violations.html",
            context={"violations": violations}
        )
    finally:
        db.close()
        
@app.post("/reset")
def reset_config(request: Request):
    user_id = request.session.get("user_id")
    if not user_id:
        return RedirectResponse(url="/login", status_code=303)

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.id == user_id).first()
        user.org = None
        user.project = None
        user.team = None
        user.token = None
        user.devops_auth_type = None
        db.query(Violation).filter(Violation.user_id == user.id).delete()
        db.commit()
        return RedirectResponse(url="/configure", status_code=303)
    finally:
        db.close()