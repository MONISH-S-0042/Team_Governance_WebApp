from datetime import datetime
import secrets
import string

from sqlalchemy import func
from app.db.database import SessionLocal
from app.db.models import Sprint, Team

def generate_team_code():
    chars = (
        string.ascii_uppercase
        + string.digits
    )
    return (
        "TEAM-"
        + "".join(
            secrets.choice(chars)
            for _ in range(6)
        )
    )


def get_unique_team_code():
    db = SessionLocal()
    try:
        while True:
            code = generate_team_code()
            exists = (
                db.query(Team)
                .filter(
                    Team.team_code == code
                )
                .first()
            )
            if not exists:
                return code
    finally:
        db.close()
        
def get_current_team_sprint(db, team_id):
    today = datetime.utcnow().date()
    sprint = db.query(Sprint).filter(
        Sprint.team_id == team_id,
        func.date(Sprint.start_date) <= today,
        func.date(Sprint.end_date) >= today
    ).first()

    if not sprint:
        raise Exception("No active sprint configured. Please update sprint.")

    return sprint