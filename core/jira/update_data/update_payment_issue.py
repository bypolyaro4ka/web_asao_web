import requests
from django.conf import settings
from core.jira.create_data.create_payment_issue import ensure_payment_label, ensure_issue_link


def update_payment_issue(task):
    summary = task.summary()
    action = 'Сумма к выплате' if task.task_type == 'payout' else 'Сумма к возврату'
    description = f"{action}: {task.amount} ₽"
    if task.task_type != 'payout':
        description += (
            '\nИнструкция для возврата: '
            'https://confluence.infodev.ru/pages/viewpage.action?pageId=300385982'
        )
    url = f'{settings.JIRA_URL}/rest/api/2/issue/{task.jira_key}'
    headers = {
        'Authorization': f'Bearer {settings.JIRA_API_TOKEN}',
        'Content-Type': 'application/json',
    }
    payload = {
        'fields': {
            'summary': summary,
            'description': description,
        }
    }
    if task.assignee and getattr(task.assignee, 'email', None):
        payload['fields']['assignee'] = {'name': task.assignee.email}
    try:
        resp = requests.put(url, headers=headers, json=payload, timeout=10)
        resp.raise_for_status()
    except Exception:
        pass
    else:
        ensure_payment_label(task.jira_key, headers)
        ensure_payment_label(task.jira_key, headers)
        ensure_issue_link(task.jira_key, getattr(task.issue, 'key', ''), headers)
