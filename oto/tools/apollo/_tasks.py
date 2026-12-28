"""Apollo tasks: creating one or many for contacts of the team, and listing them.

A task is a to-do assigned to a user of the team on one contact: a call to make, a manual
email, a LinkedIn step, an action item. A `call` task is what Apollo's dialer works through,
and its `note` is shown on the task while the call is placed, which makes it the place for a
call brief written per contact.

All three endpoints cost no credit and need a master API key (or the task scopes).
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

#: Task types, as Apollo documents them for creation.
TASK_TYPES = (
    "call", "outreach_manual_email", "linkedin_step_connect", "linkedin_step_message",
    "linkedin_step_view_profile", "linkedin_step_interact_post", "action_item",
)
TASK_PRIORITIES = ("high", "medium", "low")
#: `scheduled` for a task to do; `completed` or `skipped` to record one already done.
TASK_STATUSES = ("scheduled", "completed", "skipped")
TASK_SORT_FIELDS = ("task_due_at", "task_priority")
#: Contacts in one `bulk_create_tasks`: a bound of ours, not Apollo's. Apollo does not deduplicate tasks and nothing
#: here deletes one, so a wrong batch is cleaned by hand.
BULK_TASKS_MAX = 100


def _one_of(value: Any, name: str, allowed: tuple) -> Any:
    if value is not None and value not in allowed:
        raise ValueError(f"invalid {name}: {value!r} — expected one of {list(allowed)}")
    return value


def _required(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} required")
    return value


class _TasksMixin:
    def create_task(
        self,
        user_id: str,
        contact_id: str,
        task_type: str,
        due_at: str,
        status: str = "scheduled",
        priority: Optional[str] = None,
        title: Optional[str] = None,
        note: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Create one task on one contact of this team (0 credit).

        ⚠️ **Apollo does not deduplicate tasks**: the same call twice makes two
        tasks. Read the open tasks first (`search_tasks`) when a run may replay.

        Args:
            user_id: the Apollo user the task is assigned to (the owner, who sees it
                in their task list and dialer)
            contact_id: a CONTACT id of this team, never a person id from the shared
                database
            task_type: see TASK_TYPES — `call` for a call to place
            due_at: ISO 8601 date-time with its offset (`2026-12-08T09:00:00-06:00`);
                without an offset Apollo reads GMT
            status: `scheduled` (default) for a task to do
            priority: `high`, `medium` or `low` (Apollo's default: medium)
            title: the task's title
            note: free text shown on the task — the brief for a call

        Returns:
            Dict with `task`
        """
        data: Dict[str, Any] = {
            "user_id": _required(user_id, "user_id"),
            "contact_id": _required(contact_id, "contact_id"),
            "type": _required(_one_of(task_type, "task_type", TASK_TYPES), "task_type"),
            "due_at": _required(due_at, "due_at"),
            "status": _one_of(status, "status", TASK_STATUSES),
        }
        if priority is not None:
            data["priority"] = _one_of(priority, "priority", TASK_PRIORITIES)
        if title is not None:
            data["title"] = title
        if note is not None:
            data["note"] = note
        return self._request("POST", "tasks", json=data)

    def bulk_create_tasks(
        self,
        user_id: str,
        contact_ids: List[str],
        task_type: str,
        due_at: str,
        status: str = "scheduled",
        priority: Optional[str] = None,
        note: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Create the same task on several contacts of this team, one task per contact
        (0 credit). The note is the same for every contact: a brief written per
        contact goes through `create_task`, one call each.

        ⚠️ Apollo does not deduplicate tasks (see `create_task`).

        Args:
            user_id: the Apollo user the tasks are assigned to
            contact_ids: CONTACT ids of this team, at most `BULK_TASKS_MAX` (100)
            task_type, due_at, status, priority, note: as `create_task` (no title here)

        Returns:
            Dict with `success` and `tasks`
        """
        if not isinstance(contact_ids, list) or not contact_ids or not all(
                isinstance(c, str) and c.strip() for c in contact_ids):
            raise ValueError("contact_ids must be a non-empty list of contact ids")
        if len(contact_ids) > BULK_TASKS_MAX:
            raise ValueError(f"contact_ids: {len(contact_ids)} contacts, at most {BULK_TASKS_MAX} per call")
        data: Dict[str, Any] = {
            "user_id": _required(user_id, "user_id"),
            "contact_ids": contact_ids,
            "type": _required(_one_of(task_type, "task_type", TASK_TYPES), "task_type"),
            "due_at": _required(due_at, "due_at"),
            "status": _one_of(status, "status", TASK_STATUSES),
        }
        if priority is not None:
            data["priority"] = _one_of(priority, "priority", TASK_PRIORITIES)
        if note is not None:
            data["note"] = note
        return self._request("POST", "tasks/bulk_create", json=data)

    def search_tasks(
        self,
        sort_by_field: Optional[str] = None,
        open_factor_names: Optional[List[str]] = None,
        per_page: int = 25,
        page: int = 1,
    ) -> Dict[str, Any]:
        """
        List the tasks of this team, one page (0 credit). Apollo documents no filter
        by contact, type or status here: read the pages and filter on each task's
        `contact_id`, `type` and `status`.

        Args:
            sort_by_field: `task_due_at` (latest due first) or `task_priority`
            open_factor_names: `["task_types"]` adds a count of tasks by type
                (`faceting.task_types`)
            per_page: tasks per page (Apollo caps at 100)
            page: page number (Apollo shows at most 500 pages)

        Returns:
            Dict with `tasks`, `pagination` and, when asked, `faceting`
        """
        params: Dict[str, Any] = {"per_page": per_page, "page": page}
        if sort_by_field is not None:
            params["sort_by_field"] = _one_of(sort_by_field, "sort_by_field", TASK_SORT_FIELDS)
        if open_factor_names:
            params["open_factor_names[]"] = list(open_factor_names)
        return self._request("POST", "tasks/search", params=params)
