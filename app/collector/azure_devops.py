import re
import requests
from app.config.settings import API_VERSION, get_auth_headers
from urllib.parse import quote
from datetime import datetime, timezone

from app.db.models import Sprint
from app.utils.text_cleaner import clean_comment_text

BASE_URL = f"https://dev.azure.com"

def test_connection(org, token):
    url = f"{BASE_URL}/{org}/_apis/projects?api-version={API_VERSION}"
    response = requests.get(url, headers=get_auth_headers(token))
    return {
        "status": response.status_code,
        "data": response.json()
    }
def is_token_valid(org, token):
    try:
        result = test_connection(org, token)
        status = result.get("status")
        return status == 200
    except Exception:
        return False
    
def validate_devops_config(org, project, team, token):
    try:
        # TOKEN + ORG CHECK
        test = test_connection(org, token)
        status = test.get("status")

        # token invalid / expired
        if status in [401, 203]:
            return (False, "INVALID_TOKEN")

        # org invalid
        if status == 404:
            return (False, "INVALID_ORG")

        if not is_token_valid(org, token):
            return (False, "INVALID_TOKEN")

        team = get_team_details(org, project, team, token)
        if team is None or "value" not in team:
            return (False, "INVALID_TEAM")

        return (True, "VALID")
    except Exception as e:
        print("VALIDATION ERROR:", str(e))
        return (False, "VALIDATION_ERROR")

def get_team_details(org,project,team,token):
    url=f"https://dev.azure.com/{org}/_apis/projects/{project}/teams/{team}/members?api-version=7.1"
    response = requests.get(url, headers=get_auth_headers(token))
    return response.json()

def normalize_query_url(query_url):
    query_url=query_url.rstrip("/")
    if '/' in query_url:
        id =query_url.split("/")[-1]
        return id
    return query_url

def get_work_items(query_url, org, project, token):
    query_id = normalize_query_url(query_url)
    url = f"{BASE_URL}/{org}/{project}/_apis/wit/wiql/{query_id}?api-version={API_VERSION}"
    response = requests.get(url, headers=get_auth_headers(token))

    if not response.ok:
        raise Exception(f"Query failed [{response.status_code}]: {response.text}")

    data = response.json()

    if data is None or "workItems" not in data or len(data["workItems"]) == 0:
        return []

    ids = []
    for item in data["workItems"]:
        ids.append(str(item["id"]))

    print(f"Total Work Items: {len(ids)}")

    BATCH_SIZE = 200
    merged_response = {"count": 0, "value": []}

    for i in range(0, len(ids), BATCH_SIZE):
        batch_ids = ",".join(ids[i:i + BATCH_SIZE])
        print(f"Fetching batch {(i // BATCH_SIZE) + 1}")
        batch_result = get_work_item_details(batch_ids, org, token)
        if batch_result and "value" in batch_result:
            merged_response["value"].extend(batch_result["value"])

    merged_response["count"] = len(merged_response["value"])
    return merged_response

def get_work_item_details(ids, org, token):
    url = (
        f"{BASE_URL}/{org}/_apis/wit/workitems"
        f"?ids={ids}"
        f"&api-version={API_VERSION}"
    )
    response = requests.get(
        url,
        headers=get_auth_headers(token)
    )
    return response.json()


def normalize_iteration_path(path):
    if not path:
        return None
    path = path.strip()
    # remove leading slash
    path = path.lstrip("\\")
    parts = path.split("\\")
    # remove "Iteration"
    parts = [part for part in parts if part.lower() != "iteration"]
    return "\\".join(parts)


def get_all_iterations(org, project, token):
    url = (
        f"{BASE_URL}/{org}/{project}"
        "/_apis/wit/classificationnodes/iterations"
        f"?$depth=10"
        f"&api-version={API_VERSION}"
    )
    response = requests.get(
        url,
        headers=get_auth_headers(token)
    )
    response.raise_for_status()
    return response.json()


def find_sprint_parent(iterations, sprint_parent):
    sprint_parent = sprint_parent.strip().lower()
    def recurse(node):
        name = node.get("name", "").strip().lower()
        if name == sprint_parent:
            return node
        for child in node.get("children", []):
            result = recurse(child)
            if result:
                return result
        return None
    return recurse(iterations)

def extract_sprint_children(sprint_parent_node, parent_name=None):
    sprints = []
    current_parent = parent_name or sprint_parent_node["name"]
    children = sprint_parent_node.get("children", [])

    # LEAF NODE
    if not children:
        attributes = sprint_parent_node.get("attributes", {})
        start_date = attributes.get("startDate")
        finish_date = attributes.get("finishDate")

        if not start_date or not finish_date:
            return []

        return [{
            "parent": current_parent,
            "name": sprint_parent_node["name"],
            "path": sprint_parent_node["path"],
            "start_date": datetime.fromisoformat(start_date.replace("Z", "+00:00")),
            "end_date": datetime.fromisoformat(finish_date.replace("Z", "+00:00"))
        }]

    # RECURSE
    for child in children:
        sprints.extend(extract_sprint_children(child, current_parent))

    return sprints

def get_sprint_data(org, project, sprint_parent, token):
    iterations = get_all_iterations(org, project, token)
    parent_node = find_sprint_parent(iterations, sprint_parent)

    if not parent_node:
        raise Exception(f"Sprint parent '{sprint_parent}' not found")
    return extract_sprint_children(parent_node)


def get_auto_sprint_data(org, project, token):
    iterations = get_all_iterations(org, project, token)
    return extract_all_pi_sprints(iterations)

def extract_all_pi_sprints(node):
    sprints = []
    children = node.get("children", [])

    # only leaf nodes
    if not children:
        name = node.get("name", "")
        is_pi_sprint = re.match(r"\d{4}\.PI\d+\.\d+$", name, re.IGNORECASE)

        if is_pi_sprint:
            attributes = node.get("attributes", {})
            start_date = attributes.get("startDate")
            finish_date = attributes.get("finishDate")

            if start_date and finish_date:
                parent = name.rsplit(".", 1)[0]
                sprints.append({
                    "parent": parent,
                    "name": name,
                    "path": node.get("path"),
                    "start_date": datetime.fromisoformat(start_date.replace("Z", "+00:00")),
                    "end_date": datetime.fromisoformat(finish_date.replace("Z", "+00:00"))
                })

    for child in children:
        sprints.extend(extract_all_pi_sprints(child))

    return sprints

def get_sprint_order(db, team_id):
    sprints = db.query(Sprint).filter(Sprint.team_id == team_id).order_by(Sprint.start_date.asc()).all()
    order = {}
    for index, sprint in enumerate(sprints):
        order[normalize_iteration_path(sprint.sprint_path)] = index
    return order

def get_work_item_comments(work_item_id, org, project, token):
    url = f"{BASE_URL}/{org}/{project}/_apis/wit/workItems/{work_item_id}/comments?api-version=7.1-preview.4"
    response = requests.get(url, headers=get_auth_headers(token))
    response.raise_for_status()
    return response.json()

def extract_comments(comments_response):
    comments = []
    for c in comments_response.get("comments",[]):
        comments.append({
            "id":c.get("id"),
            "author":c.get("createdBy",{}).get("displayName"),
            "text":clean_comment_text(c.get("text")),
            "date": datetime.fromisoformat(c.get("createdDate").replace("Z", "+00:00")) if c.get("createdDate") else None
        })
    return comments