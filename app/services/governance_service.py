from app.collector.azure_devops import get_current_sprint,get_work_items,get_iteration_tree,get_work_item_details,get_sprint_order, current_sprint_iteration
from app.rules.validator import validate_work_items
def run_governance(org,project,team,token,query_url):
    current_sprint = get_current_sprint(org,project,team,token)["path"]
    work_items = get_work_items(query_url,org,project,token)
    print(work_items)
    iteration_tree = get_iteration_tree(current_sprint, org, project, token)
    current_iteration = current_sprint_iteration(iteration_tree)
    sprint_order = get_sprint_order(iteration_tree)
    violations = validate_work_items(work_items,current_iteration,sprint_order,org, project)
    return {
        "violation count":len(violations),
        "violations":work_items,
        "message": "Goveranace check completed"
    }
