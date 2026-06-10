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

    # BACKLOG / NO PI
    item_meta = extract_pi_metadata(iteration_path)
    if item_meta is None:
        return {"message": "backlog"}

    # 1. SPRINT ORDER CHECK
    item_index = sprint_order.get(iteration_path)
    current_index = sprint_order.get(current_iteration)

    # sprint exists in DB
    if item_index is not None and current_index is not None:
        # past sprint
        if item_index < current_index:
            return {
                "violation_type": "PAST_SPRINT",
                "message": "Assigned to old sprint."
            }
        # current/future sprint
        return None

    # 2. PI FALLBACK
    current_meta = extract_pi_metadata(current_iteration)

    # old year
    if item_meta["year"] < current_meta["year"]:
        return {
            "violation_type": "PAST_SPRINT",
            "message": "Assigned to older PI."
        }

    # same year older PI
    if item_meta["year"] == current_meta["year"] and item_meta["pi"] < current_meta["pi"]:
        return {
            "violation_type": "PAST_SPRINT",
            "message": "Assigned to older PI."
        }

    # future year / PI
    if (
        item_meta["year"] > current_meta["year"]
        or (item_meta["year"] == current_meta["year"] and item_meta["pi"] > current_meta["pi"])
    ):
        return None

    # 3. SAME PI BUT NOT IN DB → PI ONLY
    return {
        "violation_type": "UNASSIGNED_TO_SPRINT",
        "message": "Assigned only to PI."
    }

def check_assignee_violation(iteration_path,current_sprint,assigned,sprint_order):
    if assigned is not None:
        return None
    return violation_response("UNASSIGNED_TO_PERSON")

#Replaced with extract_pi_metadata
def extract_pi_number(iteration_path):
    if not iteration_path:
        return None
    match = re.search(r'PI(\d+)', iteration_path, re.IGNORECASE)
    if not match:
        return None
    return int(match.group(1))

def extract_pi_metadata(iteration_path):
    if not iteration_path:
        return None
    match = re.search(r'(\d{4})\.PI(\d+)', iteration_path, re.IGNORECASE)
    if not match:
        return None
    return {
        "year": int(match.group(1)),
        "pi": int(match.group(2))
    }