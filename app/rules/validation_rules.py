from app.collector.azure_devops import normalize_iteration_path
import re

def violation_response(violation_type):
    return {
        "violation_type": violation_type,
    }

def check_sprint_violation(iteration_path, current_iteration, assigned, sprint_order):
    if not iteration_path:
        return None

    iteration_path = normalize_iteration_path(iteration_path)
    current_iteration = normalize_iteration_path(current_iteration)
    current_pi = extract_pi_number(current_iteration)
    item_pi = extract_pi_number(iteration_path)

    # No PI - ignore
    if item_pi is None:
        return {"message":"backlog"}

    # Future PI - ignore
    if current_pi is not None and item_pi > current_pi:
        return None

    # Old PI - violation
    if current_pi is not None and item_pi < current_pi:
        return {
            "violation_type": "PAST_SPRINT",
            "message": "Assigned to older PI."
        }

    # Same PI logic
    parts = iteration_path.split("\\")

    # Only PI assigned, not sprint
    if len(parts) < len(current_iteration.split("\\")):
        return {
            "violation_type": "UNASSIGNED_TO_SPRINT",
            "message": "Assigned only to PI, not sprint."
        }

    item_index = sprint_order.get(iteration_path)
    current_index = sprint_order.get(current_iteration)

    if item_index is None or current_index is None:
        return None

    # Current/future sprint - OK
    if item_index >= current_index:
        return None

    # Past sprint - violation
    return {
        "violation_type": "PAST_SPRINT",
        "message": "Assigned to old sprint."
    }

def check_assignee_violation(iteration_path,current_sprint,assigned,sprint_order):
    if assigned is not None:
        return None
    return violation_response("UNASSIGNED_TO_PERSON")

def extract_pi_number(iteration_path):
    if not iteration_path:
        return None
    match = re.search(r'PI(\d+)', iteration_path, re.IGNORECASE)
    if not match:
        return None
    return int(match.group(1))