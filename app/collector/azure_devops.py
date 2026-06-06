import re
import requests
from app.config.settings import API_VERSION, get_auth_headers
from urllib.parse import quote
from datetime import datetime, timezone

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

        sprint = get_current_sprint(org, project, team, token)
        if sprint is None:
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
    ids=[]
    if (data is None or "workItems" not in data or len(data["workItems"])==0):
        return []
    for item in data['workItems']:
        ids.append(str(item['id']))
    ids_string=",".join(ids)
    return get_work_item_details(ids_string, org, token)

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

def get_current_sprint(org,project,team, token):
    url = (
        f"{BASE_URL}/{org}/{project}/{team}"
        f"/_apis/work/teamsettings/iterations"
        f"?$timeframe=current"
        f"&api-version={API_VERSION}"
    )
    response =requests.get(
        url,
        headers=get_auth_headers(token)
    )
    data=response.json()
    if(data is None or "value" not in data or len(data["value"])==0):
        return None
    current_parent=data["value"][0]
    return current_parent

def get_iteration_tree(parent, org, project, token):
    parts = parent.split("\\")
    parents = "/".join(
        parts[1:]
    )
    url = (
        f"{BASE_URL}/{org}/{project}"
        "/_apis/wit/classificationnodes/"
        f"iterations/{quote(parents)}"
        f"?api-version={API_VERSION}"
        "&$depth=1"
    )
    response = requests.get(url, headers=get_auth_headers(token))
    return response.json()

def current_sprint_iteration(sprint_tree):
    today = datetime.now(timezone.utc).date()
    if sprint_tree.get("hasChildren"):
        childs = sprint_tree.get("children", [])
        for child in childs:
            attributes = child.get("attributes",{})
            start_date = (attributes.get("startDate"))
            finish_date = (attributes.get("finishDate"))
            if (start_date is None or finish_date is None):
                continue
            start_date = (datetime.fromisoformat(start_date.replace("Z","+00:00"))).date()
            finish_date = (datetime.fromisoformat(finish_date.replace("Z","+00:00"))).date()
            if (start_date <= today <= finish_date):
                return (normalize_iteration_path(child["path"]))
        if len(childs) > 0:
            return (normalize_iteration_path(childs[-1]["path"]))
    return normalize_iteration_path(sprint_tree["path"])

def normalize_iteration_path(path):
    if path is None:
        return None
    path = path.lstrip("\\")
    path = path.replace("\\Iteration","")
    return path

def get_sprint_order(sprint_tree):
    order = {}
    for index,child in enumerate(
        sprint_tree.get("children",[])
    ):
        order[normalize_iteration_path(child["path"])]=index
    return order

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