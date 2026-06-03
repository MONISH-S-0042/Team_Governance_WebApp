def violation_response(violation_type):
    return {
        "violation_type": violation_type,
    }

def check_sprint_violation(iteration_path, current_sprint, assigned, sprint_order):
    current_index=sprint_order.get(current_sprint)
    item_index=sprint_order.get(iteration_path)
    if item_index is None:
        return None
    if item_index>=current_index:
        return None
    if iteration_path is None or "\\" not in iteration_path:
        violation_type = "UNASSIGNED_TO_SPRINT"
    else:
        violation_type = "SPRINT_MISMATCH"
    return violation_response(violation_type)

def check_assignee_violation(iteration_path,current_sprint,assigned,sprint_order):
    if assigned is not None:
        return None
    return violation_response("UNASSIGNED_TO_PERSON")
