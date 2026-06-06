from fastapi import FastAPI, Request, Form
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.responses import RedirectResponse
from starlette.middleware.sessions import SessionMiddleware
from app.db.helpers import get_unique_team_code
from app.routes.oauth import router as oauth_router
from app.routes.auth import router as auth_router
from app.collector.azure_devops import current_sprint_iteration, get_all_iterations, get_current_sprint, get_iteration_tree, get_team_details, get_work_item_details, get_work_items, normalize_query_url, validate_devops_config
from app.services.governance_service import run_governance
from app.db.database import Base, engine, SessionLocal
from app.db.models import Team, User, Violation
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
def get_configure(request: Request):
    error = request.query_params.get("error")
    user_id = request.session.get("user_id")
    org = ""
    project = ""
    team = ""
    query_url=""
    auth_type = "OAUTH"
    if not user_id:
        return RedirectResponse(url="/login", status_code=303)
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            return RedirectResponse(url="/login", status_code=303)
        auth_type = user.devops_auth_type or "OAUTH"
        if user and user.team:
            org = user.team.org or ""
            project = user.team.project or ""
            team = user.team.team_name or ""
            query_url = user.team.query_id or ""
    finally:
        db.close()
    return templates.TemplateResponse(
        request=request,
        name="configure.html",
        context={
            "error": error,
            "org": org,
            "project": project,
            "team": team,
            "auth_type": auth_type,
            "query_url":query_url
        }
    )


@app.post("/configure")
def configure_team(
    request: Request,
    org: str = Form(None),
    project: str = Form(None),
    team_name: str = Form(None),
    auth_type: str = Form(...),
    query_url:str = Form(None),
    token: str = Form(None),
    team_code: str = Form(None)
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
        normalized_query_id = normalize_query_url(query_url) if query_url else None
        # JOIN USING TEAM CODE
        if team_code:
            existing_team = db.query(Team).filter(Team.team_code == team_code).first()
            if not existing_team:
                return RedirectResponse(url="/configure?error=Invalid team code", status_code=303)
            user.team = existing_team
            # use fetched config
            org = existing_team.org
            project = existing_team.project
            team = existing_team.team_name

        # CREATE OR FETCH TEAM
        else:
            existing_team = db.query(Team).filter(
                Team.org == org,
                Team.project == project,
                Team.team_name == team,
                Team.query_id == normalized_query_id
            ).first()

            # Reuse existing team
            if existing_team:
                user.team = existing_team
            # Create new shared team
            else:
                new_team = Team(
                    org=org,
                    project=project,
                    team_name=team,
                    query_id=normalized_query_id,
                    team_code=get_unique_team_code()
                )
                db.add(new_team)
                db.flush()
                user.team = new_team
        if auth_type == "PAT":
            success, message = validate_devops_config(org, project, team, token)
            if not success:
                return RedirectResponse(url=f"/configure?error={message}", status_code=303)
            user.token = encrypt_secret(token)
            user.devops_auth_type = "PAT"
            db.commit()
            return RedirectResponse(url="/dashboard", status_code=303)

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
        if not (user.team and user.team.org):
            return RedirectResponse(url="/configure", status_code=303)

        return templates.TemplateResponse(
            request=request,
            name="dashboard.html",
            context={
                "org": user.team.org,
                "project": user.team.project,
                "team": user.team.team_name,
                "auth_type": user.devops_auth_type,
                "team_code":user.team.team_code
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
        # config missing
        if not (user.team and user.team.org and user.team.project and user.team.team_name and user.team.query_id):
            return RedirectResponse(url="/configure?error=Configure team first", status_code=303)
        # no token
        if not user.token:
            return RedirectResponse(url="/configure?error=Connect DevOps first", status_code=303)
        
        try:
            token = decrypt_secret(user.token)
        except Exception:
            # broken token
            if user.devops_auth_type == "OAUTH":
                return RedirectResponse(url="/oauth/login?mode=devops", status_code=303)
            return RedirectResponse(url="/configure?error=Invalid PAT", status_code=303)
        
        # TOKEN VALIDATION
        success, reason = validate_devops_config(user.team.org, user.team.project, user.team.team_name, token)

        if not success:
            # expired OAuth
            if reason == "INVALID_TOKEN":
                if user.devops_auth_type == "OAUTH":
                    return RedirectResponse(url="/oauth/login?mode=devops", status_code=303)
                return RedirectResponse(url="/configure?error=PAT expired or invalid", status_code=303)
            # wrong org
            if reason == "INVALID_ORG":
                return RedirectResponse(url="/configure?error=Invalid organization", status_code=303)
            # wrong team/project
            if reason == "INVALID_TEAM":
                return RedirectResponse(url="/configure?error=Project or Team not found", status_code=303)
            return RedirectResponse(url="/configure?error=Validation failed", status_code=303)
        # RUN GOVERNANCE
        result = run_governance(user.team.org, user.team.project, user.team.team_name, token, user.team.query_id)
        violations = result.get("violations", [])
        save_user_violations(user, violations)
        return RedirectResponse(url="/violations", status_code=303)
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
        if user and user.team:
            user.team.org = None
            user.team.project = None
            user.team.team_name = None
            user.team.query_id = None
            db.query(Violation).filter(Violation.user_id == user.id).delete()
            db.commit()
        return RedirectResponse(url="/configure", status_code=303)
    finally:
        db.close()
        
@app.post("/logout")
def logout(request: Request):
    request.session.clear()
    return RedirectResponse(
        url="/login",
        status_code=303
    )
    
    
    
#Testing the endpoints
@app.get("/test-token")
def test_token(request: Request):
    user_id = request.session.get("user_id")
    db = SessionLocal()
    user = db.query(User).filter(User.id == user_id).first()
    if user and user.team:
        org = user.team.org
        project = user.team.project
        team = user.team.team_name
        token = decrypt_secret(user.token)
        return validate_devops_config(org, project, team, token)
    return {"user/team":"no"}

@app.get("/test-work-items")
def get_items(request: Request):
    user_id = request.session.get("user_id")
    db = SessionLocal()
    user = db.query(User).filter(User.id == user_id).first()
    if user and user.team:
        org = user.team.org
        project = user.team.project
        team = user.team.team_name
        token = decrypt_secret(user.token)
        return get_work_items("https://dev.azure.com/buhlergroup/BPA/_queries/query/43641d23-51a0-4e2b-bc88-a10b6d48223f/",org,project, token)
        # return get_work_item_details("1736975",org, token)
    return {"user":"no"}

@app.get("/test-sprint")
def sprint(request: Request):
    user_id = request.session.get("user_id")
    db = SessionLocal()
    user = db.query(User).filter(User.id == user_id).first()
    if user and user.team:
        org = user.team.org
        project = user.team.project
        team = user.team.team_name
        token = decrypt_secret(user.token)
        current_sprint = get_current_sprint(org,project,team,token)["path"]
        iteration_tree = get_iteration_tree(current_sprint, org, project, token)
        return get_all_iterations(org, project, token)

    return {"user":"no"}
    
@app.get("/test-teams")
def get_team(request:Request):
    user_id = request.session.get("user_id")
    db = SessionLocal()
    user = db.query(User).filter(User.id == user_id).first()
    if user and user.team:
        org = user.team.org
        project = user.team.project
        team = user.team.team_name
        token = decrypt_secret(user.token)
        return get_team_details(org, project, team,token)
    return {"user":"no"}