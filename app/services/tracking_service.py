from datetime import datetime

from app.collector.azure_devops import BASE_URL, extract_comments, get_work_item_comments
from app.db.models import WorkItem, WorkItemComment

def store_valid_items(db, user, work_items, org, project, token):
    # clear old tracking
    existing_items = db.query(WorkItem.id).filter(WorkItem.user_id == user.id).all()
    work_item_ids = [item[0] for item in existing_items]

    if work_item_ids:
        db.query(WorkItemComment).filter(WorkItemComment.work_item_ref_id.in_(work_item_ids)).delete(synchronize_session=False)

    db.query(WorkItem).filter(WorkItem.user_id == user.id).delete(synchronize_session=False)
    db.commit()

    for item in work_items:
        fields = item.get("fields", {})
        assigned = fields.get("System.AssignedTo")
        assigned_to = None
        if assigned:
            assigned_to = assigned.get("displayName")

        work_item = WorkItem(
            user_id=user.id,
            work_item_id=item["id"],
            work_item_type=fields.get("System.WorkItemType"),
            title=fields.get("System.Title"),
            assigned_to=assigned_to,
            state=fields.get("System.State"),
            work_item_url=f"{BASE_URL}/{org}/{project}/_workitems/edit/{item['id']}",
            iteration_path=fields.get("System.IterationPath")
        )
        db.add(work_item)
        db.flush()

        try:
            comments_response = None
            if(fields.get("System.CommentCount",0)>0):
                comments_response = get_work_item_comments(item["id"], org, project, token)
            comments = extract_comments(comments_response)
        except Exception:
            comments = []

        latest_comment = None
        for comment in comments:
            comment_row = WorkItemComment(
                work_item_ref_id=work_item.id,
                comment_id=comment.get("id"),
                comment_date=comment.get("date"),
                commented_author=comment.get("author"),
                comment_msg=comment.get("text")
            )
            db.add(comment_row)
            if latest_comment is None or comment.get("date") > latest_comment.get("date"):
                latest_comment = comment

        work_item.comment_count = len(comments)
        if latest_comment:
            work_item.last_commented_at = latest_comment.get("date")
            work_item.last_comment_author = latest_comment.get("author")
            work_item.last_comment_msg = latest_comment.get("text")

    db.commit()