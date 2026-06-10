from fastapi import APIRouter, Request, Form
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from app.db.database import SessionLocal
from app.db.models import User
from app.utils.password import hash_password, verify_password
from app.utils.resource import resource_path

router = APIRouter()
templates = Jinja2Templates(directory=resource_path("frontend/templates"))


@router.get("/login")
def login_page(request: Request):
    error = request.query_params.get("error")
    return templates.TemplateResponse(request=request, name="login.html", context={"error": error})


@router.post("/login")
def login_user(request: Request, email: str = Form(...), password: str = Form(...)):
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == email).first()
        if not user or not user.password_hash:
            return RedirectResponse(url="/login?error=Invalid credentials", status_code=303)
        valid = verify_password(password, user.password_hash)
        if not valid:
            return RedirectResponse(url="/login?error=Invalid credentials", status_code=303)
        request.session["user_id"] = user.id
        return RedirectResponse(url="/dashboard", status_code=303)
    finally:
        db.close()


@router.get("/register")
def register_page(request: Request):
    error = request.query_params.get("error")
    return templates.TemplateResponse(request=request, name="register.html", context={"error": error})


@router.post("/register")
def register_user(request: Request, email: str = Form(...), password: str = Form(...)):
    db = SessionLocal()
    try:
        existing_user = db.query(User).filter(User.email == email).first()
        if existing_user:
            return RedirectResponse(url="/register?error=Email already exists", status_code=303)
        user = User(
            email=email,
            password_hash=hash_password(password),
            auth_provider="EMAIL"
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        request.session["user_id"] = user.id
        return RedirectResponse(url="/dashboard", status_code=303)
    finally:
        db.close()


@router.post("/logout")
def logout(request: Request):
    request.session.clear()
    return RedirectResponse(url="/login", status_code=303)