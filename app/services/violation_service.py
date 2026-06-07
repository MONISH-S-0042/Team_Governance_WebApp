from app.db.database import SessionLocal
from app.db.models import Violation


def save_user_violations(user, violations):
    db = SessionLocal()
    try:
        # delete old
        db.query(Violation).filter(Violation.user_id == user.id).delete()
        db.commit()

        for item in violations:
            assigned_person = item.get("assigned_to", {}).get("person", "Unassigned")
            for violation in item.get("violations", []):
                db.add(
                    Violation(
                        user_id=user.id,
                        work_item_id=item["id"],
                        title=item["title"],
                        assigned_to=assigned_person,
                        state=item.get("state", "Unknown"),
                        work_item_url=item["work_item_url"],
                        work_item_type=item["work_item_type"],
                        current_sprint= item["iteration_path"],
                        expected_sprint=item["current_iteration"],
                        violation_text=violation.get("violation_type") if isinstance(violation, dict) else violation
                    )
                )
        db.commit()
    finally:
        db.close()