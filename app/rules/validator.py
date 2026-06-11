BASE_URL = f"https://dev.azure.com/"
from app.collector.azure_devops import normalize_iteration_path
from app.db.database import SessionLocal
from app.rules.validation_rules import (
    check_sprint_violation,
    check_assignee_violation
    )
RULES=[
    check_sprint_violation,
    check_assignee_violation
]
def validate_work_items(work_items,current_iteration,sprint_order,org, project):
    violations=[]
    valid_items=[]
    if (work_items is None or "value" not in work_items or len(work_items["value"]) == 0):
        return []
    current_iteration = normalize_iteration_path(current_iteration)
    for item in work_items["value"]:
        fields=item["fields"]
        iteration_path=normalize_iteration_path(fields.get("System.IterationPath"))
        assigned=fields.get("System.AssignedTo")
        item_violations=[]
        assigned_to = {
                "person":None,
                "email":None
        }
        if assigned is not None:
            assigned_to["person"]=assigned.get("displayName")
            assigned_to["email"]=assigned.get("uniqueName")
        isBacklog = False
        for rule in RULES:
            rule_result = rule(iteration_path,current_iteration,assigned, sprint_order)
            if rule_result is None:
                continue
            if rule_result.get("message","") == "backlog":
                isBacklog =True
                continue
            item_violations.append(rule_result)
        if len(item_violations)==0 and not isBacklog and iteration_path == current_iteration:
            valid_items.append(item)
            continue
        violations.append(
                {
                    "id":item["id"],
                    "title":fields.get("System.Title"),
                    "state":fields.get("System.State"),
                    "iteration_path":iteration_path,
                    "current_iteration":current_iteration,
                    "assigned_to":assigned_to,
                    "created_date":fields.get("System.CreatedDate"),
                    "tags":fields.get("System.Tags"),
                    "violations":item_violations,
                    "work_item_type":fields.get("System.WorkItemType"),
                    "work_item_url":(
                        f"{BASE_URL}/{org}/{project}"
                        f"/_workitems/edit/{item['id']}"
                    )
                }
            )
    return {"violations":violations, "valid_items" :valid_items}