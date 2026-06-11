from datetime import datetime, timedelta
import os
import sys
from zoneinfo import ZoneInfo

from fastapi import FastAPI, Query, Request, Form
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.responses import RedirectResponse
from sqlalchemy import distinct, or_
from starlette.middleware.sessions import SessionMiddleware
from app.db.helpers import get_current_team_sprint, get_unique_team_code
from app.routes.oauth import router as oauth_router
from app.routes.auth import router as auth_router
from app.collector.azure_devops import get_all_iterations, get_auto_sprint_data, get_sprint_data, get_team_details, get_work_item_comments, get_work_item_details, get_work_items, is_token_valid, normalize_iteration_path, normalize_query_url, validate_devops_config
from app.services.governance_service import run_governance
from app.db.database import Base, engine, SessionLocal
from app.db.models import Sprint, Team, User, Violation, WorkItem
from app.services.violation_service import save_user_violations
from app.utils.encryption import encrypt_secret, decrypt_secret
from app.utils.resource import resource_path

app = FastAPI()

Base.metadata.create_all(bind=engine)


app.add_middleware(SessionMiddleware, secret_key="super_secret_key")
app.include_router(auth_router)
app.include_router(oauth_router)
app.mount("/static", StaticFiles(directory=resource_path("frontend/static")), name="static")

templates = Jinja2Templates(directory=resource_path("frontend/templates"))


@app.get("/")
def home(request: Request):
    user_id = request.session.get("user_id")
    if not user_id:
        return RedirectResponse(url="/login", status_code=303)

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            request.session.clear()
            return RedirectResponse(url="/login", status_code=303)

        # No OAuth token
        if not user.token:
            return RedirectResponse(url="/login", status_code=303)

        try:
            token = decrypt_secret(user.token)
        except Exception:
            request.session.clear()
            return RedirectResponse(url="/login", status_code=303)

        # Team/org missing
        if not user.team or not user.team.org:
            return RedirectResponse(url="/configure", status_code=303)

        # Token invalid
        if not is_token_valid(user.team.org, token):
            request.session.clear()
            return RedirectResponse(url="/login", status_code=303)

        return RedirectResponse(url="/dashboard", status_code=303)

    finally:
        db.close()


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
            ).first()

            # Reuse existing team
            if existing_team:
                if user.team_id == existing_team.id:
                    existing_team.query_id = normalized_query_id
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
                # Keep existing token
                if not token and user.token:
                    try:
                        token = decrypt_secret(user.token)
                    except Exception:
                        token = None

                # No PAT at all
                if not token:
                    return RedirectResponse(url="/configure?error=PAT token required", status_code=303)

                success, message = validate_devops_config(org, project, team_name, token)
                if not success:
                    return RedirectResponse(url=f"/configure?error={message}", status_code=303)

                # Save only if new PAT entered
                if success:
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
        current_sprint = None
        sprint_parent = None
        sprint_error = None
        if user.team_id:
            try:
                sprint = get_current_team_sprint(
                    db,
                    user.team_id
                )

                if sprint:
                    current_sprint = sprint.sprint_name
                    sprint_parent = sprint.sprint_parent

            except Exception as e:
                sprint_error = str(e)
        past_work_items = db.query(Violation).filter(
            Violation.user_id == user.id,
            Violation.violation_text == "PAST_SPRINT"
        ).count()

        unassigned_sprint = db.query(Violation).filter(
            Violation.user_id == user.id,
            Violation.violation_text == "UNASSIGNED_TO_SPRINT"
        ).count()

        unassigned_person = db.query(Violation).filter(
            Violation.user_id == user.id,
            Violation.violation_text == "UNASSIGNED_TO_PERSON"
        ).count()

        violations_count = db.query(distinct(Violation.work_item_id)).filter(
            Violation.user_id == user.id
        ).count()
        return templates.TemplateResponse(
            request=request,
            name="dashboard.html",
            context={
                "org": user.team.org,
                "project": user.team.project,
                "team": user.team.team_name,
                "auth_type": user.devops_auth_type,
                "team_code":user.team.team_code,
                "current_sprint":current_sprint,
                "sprint_parent":sprint_parent,
                "sprint_error":sprint_error,
                "past_work_items": past_work_items,
                "unassigned_sprint": unassigned_sprint,
                "unassigned_person": unassigned_person,
                "violations_count":violations_count
                
            }
        )
    finally:
        db.close()
        
@app.get("/configure-sprint")
def configure_sprint_page(request: Request):
    user_id = request.session.get("user_id")
    if not user_id:
        return RedirectResponse("/login", status_code=303)

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            return RedirectResponse("/login", status_code=303)
        error = request.query_params.get("error")
        existing_parent = ""
        sprint = db.query(Sprint).filter(Sprint.team_id == user.team_id).first()
        if sprint:
            try:
                sprint = get_current_team_sprint(
                    db,
                    user.team_id
                )
                if sprint:
                    existing_parent = sprint.sprint_parent

            except Exception as e:
                error = str(e)

        return templates.TemplateResponse(
            request=request,
            name="configure_sprint.html",
            context={"current_parent": existing_parent,"error":error}
        )
    finally:
        db.close()     
        
@app.post("/configure-sprint")
def configure_sprint(request: Request, fetch_type: str = Form(...), sprint_parent: str = Form(None)):
    user_id = request.session.get("user_id")
    if not user_id:
        return RedirectResponse("/login", status_code=303)

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            return RedirectResponse("/login", status_code=303)

        team = user.team
        if not team:
            return RedirectResponse("/configure?error=Configure team first", status_code=303)

        token = None
        try:
            if user.token:
                token = decrypt_secret(user.token)
        except Exception:
            token = None

        if not token:
            return RedirectResponse("/configure-sprint?error=Authentication required", status_code=303)

        # MANUAL FETCH
        if fetch_type == "manual":
            sprint_data = get_sprint_data(
                org=team.org,
                project=team.project,
                sprint_parent=sprint_parent,
                token=token
            )
        # AUTO FETCH
        else:
            sprint_data = get_auto_sprint_data(
                org=team.org,
                project=team.project,
                token=token
            )

        if not sprint_data:
            return RedirectResponse("/configure-sprint?error=No sprints found", status_code=303)

        # DELETE OLD
        db.query(Sprint).filter(Sprint.team_id == team.id).delete()

        today = datetime.utcnow()
        has_current = False

        for sprint in sprint_data:
            is_active = sprint["start_date"].date() <= today.date() <= sprint["end_date"].date()
            if is_active:
                has_current = True
            db.add(
                Sprint(
                    team_id=team.id,
                    sprint_parent=sprint["parent"],
                    sprint_name=sprint["name"],
                    sprint_path=sprint["path"],
                    start_date=sprint["start_date"],
                    end_date=sprint["end_date"],
                    is_active=is_active
                )
            )

        db.commit()

        if not has_current:
            return RedirectResponse("/configure-sprint?error=No current sprint found", status_code=303)

        return RedirectResponse("/dashboard", status_code=303)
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
            return RedirectResponse(url="/configure?error=Configure team/query id first", status_code=303)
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
        
        try:
            get_current_team_sprint(db, user.team_id)
        except Exception as e:
            return RedirectResponse(url=f"/configure-sprint?error={str(e)}", status_code=303)
        # RUN GOVERNANCE
        result = run_governance(user, db)
        violations = result.get("violations", [])
        save_user_violations(user, violations, db)
        return RedirectResponse(url="/violations", status_code=303)
    finally:
        db.close()
        
@app.get("/violations")
def governance(
    request: Request,
    type: str = "all",
    person: str = None,
    work_item_type: str = None,
    state: str = None,
    past_iterations: list[str] = Query(default=[])
):
    user_id = request.session.get("user_id")

    if not user_id:
        return RedirectResponse("/login", status_code=303)

    db = SessionLocal()

    try:
        user = db.query(User).filter(User.id == user_id).first()

        if not user:
            return RedirectResponse("/login", status_code=303)

        query = db.query(Violation).filter(Violation.user_id == user.id)

        # TYPE FILTER
        mapping = {
            "past_sprint": "PAST_SPRINT",
            "unassigned_sprint": "UNASSIGNED_TO_SPRINT",
            "unassigned_person": "UNASSIGNED_TO_PERSON"
        }

        if type != "all":
            violation_type = mapping.get(type)
            if violation_type:
                query = query.filter(Violation.violation_text == violation_type)

        # PERSON FILTER
        if person and type != "unassigned_person":
            query = query.filter(Violation.assigned_to == person)

        # WORK ITEM TYPE
        if work_item_type:
            query = query.filter(Violation.work_item_type == work_item_type)

        # STATE FILTER
        if state:
            query = query.filter(Violation.state == state)

        # PAST ITERATION FILTER
        if type == "past_sprint" and past_iterations:
            query = query.filter(Violation.current_sprint.in_(past_iterations))

        db_rows = query.order_by(Violation.id.desc()).all()

        # GROUP
        grouped = {}

        for row in db_rows:
            if row.work_item_id not in grouped:
                grouped[row.work_item_id] = {
                    "id": row.work_item_id,
                    "title": row.title,
                    "work_item_type": row.work_item_type,
                    "assigned_to": row.assigned_to,
                    "state": row.state,
                    "work_item_url": row.work_item_url,
                    "current_sprint": row.current_sprint,
                    "expected_sprint": row.expected_sprint,
                    "violations": []
                }

            grouped[row.work_item_id]["violations"].append(row.violation_text)

        violations = list(grouped.values())

        # FILTER DROPDOWNS
        persons = [
            p[0] for p in db.query(Violation.assigned_to)
            .filter(Violation.user_id == user.id, Violation.assigned_to != None)
            .distinct().all()
        ]

        work_item_types = [
            w[0] for w in db.query(Violation.work_item_type)
            .filter(Violation.user_id == user.id, Violation.work_item_type != None)
            .distinct().all()
        ]

        states = [
            s[0] for s in db.query(Violation.state)
            .filter(Violation.user_id == user.id, Violation.state != None)
            .distinct().all()
        ]

        # AVAILABLE PAST SPRINTS
        past_sprints = []

        if type == "past_sprint":
            past_sprints = sorted([
                s[0] for s in db.query(Violation.current_sprint)
                .filter(
                    Violation.user_id == user.id,
                    Violation.violation_text == "PAST_SPRINT",
                    Violation.current_sprint != None
                )
                .distinct().all()
            ], reverse=True)

        return templates.TemplateResponse(
            request=request,
            name="violations.html",
            context={
                "violations": violations,
                "persons": persons,
                "work_item_types": work_item_types,
                "states": states,
                "past_sprints": past_sprints,
                "selected_past": past_iterations,
                "selected_type": type,
                "selected_person": person,
                "selected_work_item_type": work_item_type,
                "selected_state": state
            }
        )

    finally:
        db.close()

@app.get("/track-work-item")
def track_work_item(
    request: Request,
    assigned_to: str = "all",
    work_item_type: str = "all",
    state: str = "all",
    comment_status: str = "all",
    days: int = 3
):
    user_id = request.session.get("user_id")
    if not user_id:
        return RedirectResponse(url="/login", status_code=303)
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            return RedirectResponse(url="/login", status_code=303)
        # timezone setup
        UTC = ZoneInfo("UTC")
        IST = ZoneInfo("Asia/Kolkata")
        now = datetime.now(UTC)
        threshold = now - timedelta(days=days)
        # BASE QUERY
        query = db.query(WorkItem).filter(WorkItem.user_id == user.id)
        # PERSON FILTER
        if assigned_to and assigned_to != "all":
            if assigned_to == "unassigned":
                query = query.filter(WorkItem.assigned_to.is_(None))
            else:
                query = query.filter(WorkItem.assigned_to == assigned_to)

        # TYPE FILTER
        if work_item_type and work_item_type != "all":
            query = query.filter(WorkItem.work_item_type == work_item_type)

        # STATE FILTER
        if state and state != "all":
            query = query.filter(WorkItem.state == state)

        # COMMENT FILTER
        if comment_status == "recent":
            query = query.filter(WorkItem.last_commented_at >= threshold.replace(tzinfo=None))
        elif comment_status == "stale":
            query = query.filter(
                or_(WorkItem.last_commented_at < threshold.replace(tzinfo=None), WorkItem.last_commented_at.is_(None))
            )
        elif comment_status == "without":
            query = query.filter(WorkItem.comment_count == 0)

        # SORT
        work_items = query.order_by(WorkItem.last_commented_at.desc().nullslast()).all()
        # UI DATA
        for item in work_items:
            item.is_stale = True
            if item.last_commented_at:
                # convert UTC -> IST
                comment_time = item.last_commented_at.replace(tzinfo=UTC)
                ist_time = comment_time.astimezone(IST)
                delta = now - comment_time
                days_diff = delta.days
                hours = delta.seconds // 3600
                mins = delta.seconds // 60
                # Relative time
                if days_diff > 0:
                    item.relative_time = f"{days_diff}d {hours}h ago"
                elif hours > 0:
                    item.relative_time = f"{hours}h ago"
                else:
                    item.relative_time = f"{mins}m ago"
                # IST display time
                item.pretty_date = ist_time.strftime("%d %b %Y, %I:%M %p")
                item.is_stale = delta.days >= days
            else:
                item.pretty_date = "No comments"
                item.relative_time = "-"
                item.is_stale = True

        # DROPDOWNS
        persons = sorted([
            p[0] for p in db.query(WorkItem.assigned_to).filter(WorkItem.user_id == user.id).distinct().all()
            if p[0]
        ])
        types = sorted([
            t[0] for t in db.query(WorkItem.work_item_type).filter(WorkItem.user_id == user.id).distinct().all()
            if t[0]
        ])
        states = sorted([
            s[0] for s in db.query(WorkItem.state).filter(WorkItem.user_id == user.id).distinct().all()
            if s[0]
        ])
        return templates.TemplateResponse(
            request=request,
            name="track_work_item.html",
            context={
                "work_items": work_items,
                "persons": persons,
                "types": types,
                "states": states,
                "selected_person": assigned_to,
                "selected_type": work_item_type,
                "selected_state": state,
                "selected_comment": comment_status,
                "days": days
            }
        )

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
        query_url= user.team.query_id
        token = decrypt_secret(user.token)
        count = 0
        work_items =  get_work_items(query_url,org,project, token)["value"]
        return work_items
        for item in work_items:
            fields = item.get("fields")
            if fields:
                ip = fields.get("System.IterationPath")
                if normalize_iteration_path(ip)==normalize_iteration_path("BPA\\2026.PI2\\2026.PI2.1"):
                    count+=1
        return {"count":count}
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
        return get_all_iterations(org,project,token)\
        # return current_sprint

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

@app.get('/test-comment')
def get_comment(request: Request):
    user_id = request.session.get("user_id")
    db = SessionLocal()
    user = db.query(User).filter(User.id == user_id).first()
    if user and user.team:
        org = user.team.org
        project = user.team.project
        team = user.team.team_name
        token = decrypt_secret(user.token)
        return get_work_item_comments(1900159,org, project,token)
    return {"user":"no"}

@app.get("/get-details")
def get(request:Request):
    user_id = request.session.get("user_id")
    db = SessionLocal()
    user = db.query(User).filter(User.id == user_id).first()
    if user and user.team:
        org = user.team.org
        project = user.team.project
        team = user.team.team_name
        token = decrypt_secret(user.token)
        return get_work_item_details(1465668,org,token)
    return {"user":"no"}
