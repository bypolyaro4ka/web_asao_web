import requests
from django.conf import settings


PAYMENT_LABEL = 'Оплата'


def ensure_issue_link(issue_key, related_key, headers):
    if not issue_key or not related_key:
        return

    issue_url = f"{settings.JIRA_URL}/rest/api/2/issue/{issue_key}"
    try:
        resp = requests.get(issue_url, headers=headers, params={'fields': 'issuelinks'}, timeout=10)
        resp.raise_for_status()
        links = resp.json().get('fields', {}).get('issuelinks') or []
    except Exception:
        return

    for link in links:
        for direction in ('outwardIssue', 'inwardIssue'):
            linked_issue = link.get(direction)
            if linked_issue and linked_issue.get('key') == related_key:
                return

    payload = {
        'type': {'name': 'Relates'},
        'outwardIssue': {'key': issue_key},
        'inwardIssue': {'key': related_key},
    }
    try:
        resp = requests.post(
            f"{settings.JIRA_URL}/rest/api/2/issueLink",
            headers=headers,
            json=payload,
            timeout=10,
        )
        resp.raise_for_status()
    except Exception:
        pass


def _find_existing_issue(project_key, summary, headers):
    search_url = f'{settings.JIRA_URL}/rest/api/2/search'
    escaped_summary = summary.replace('"', '\\"')
    jql = f'project = "{project_key}" AND summary ~ "{escaped_summary}"'
    params = {'jql': jql, 'maxResults': 1, 'fields': 'summary'}
    try:
        resp = requests.get(search_url, headers=headers, params=params, timeout=10)
        resp.raise_for_status()
        issues = resp.json().get('issues') or []
        if issues:
            return issues[0].get('key')
    except Exception:
        pass
    return None


def ensure_payment_label(issue_key, headers):
    if not issue_key:
        return

    url = f"{settings.JIRA_URL}/rest/api/2/issue/{issue_key}"
    try:
        resp = requests.get(url, headers=headers, params={'fields': 'labels'}, timeout=10)
        resp.raise_for_status()
        labels = resp.json().get('fields', {}).get('labels') or []
    except Exception:
        return

    if PAYMENT_LABEL in labels:
        return

    payload = {'fields': {'labels': labels + [PAYMENT_LABEL]}}
    try:
        resp = requests.put(url, headers=headers, json=payload, timeout=10)
        resp.raise_for_status()
    except Exception:
        pass


def create_payment_issue(task):
    issue_key = getattr(task.issue, 'key', '')
    project_key = (issue_key or '').split('-')[0]
    summary = task.summary()
    action = 'Сумма к выплате' if task.task_type == 'payout' else 'Сумма к возврату'
    description = f'{action}: {task.amount} ₽'
    if task.task_type != 'payout':
        description += (
            '\nИнструкция для возврата: '
            'https://confluence.infodev.ru/pages/viewpage.action?pageId=300385982'
        )
    url = f"{settings.JIRA_URL}/rest/api/2/issue"
    headers = {
        'Authorization': f'Bearer {settings.JIRA_API_TOKEN}',
        'Content-Type': 'application/json',
    }

    existing_key = _find_existing_issue(project_key, summary, headers)
    if existing_key:
        ensure_payment_label(existing_key, headers)
        ensure_issue_link(existing_key, issue_key, headers)
        return existing_key

    payload = {
        'fields': {
            'project': {'key': project_key},
            'summary': summary,
            'description': description,
            'issuetype': {'name': 'Task'},
            'reporter': {'name': settings.JIRA_EMAIL},
            'labels': [PAYMENT_LABEL],
        }
    }
    if task.assignee and getattr(task.assignee, 'email', None):
        payload['fields']['assignee'] = {'name': task.assignee.email}
    try:
        resp = requests.post(url, headers=headers, json=payload, timeout=10)
        resp.raise_for_status()
        key = resp.json().get('key')
        ensure_payment_label(key, headers)
        ensure_issue_link(key, issue_key, headers)
        return key
    except Exception:
        return None
