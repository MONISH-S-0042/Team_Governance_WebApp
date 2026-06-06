from app.collector.azure_devops import get_sprint_order, get_work_items
from app.db.database import SessionLocal
from app.db.helpers import get_current_team_sprint
from app.rules.validator import validate_work_items
from app.utils.encryption import decrypt_secret


def run_governance(user):
    db = SessionLocal()
    try:
        org = user.team.org
        project = user.team.project
        token = decrypt_secret(user.token)
        query_id = user.team.query_id

        # CURRENT SPRINT
        try:
            current_sprint = get_current_team_sprint(db, user.team_id)
        except Exception:
            return {
                "violation_count": 0,
                "violations": [],
                "message": "No active sprint configured. Please configure sprint."
            }

        # WORK ITEMS
        work_items = get_work_items(query_id, org, project, token)
        # VALIDATE
        sprint_order = get_sprint_order(db,user.team_id)
        violations = validate_work_items(work_items, current_sprint.sprint_path,sprint_order, org, project)
        db.close()
        return {
            "violation_count": len(violations),
            "violations": violations,
            "message": "Governance check completed"
        }
    finally:
        db.close()