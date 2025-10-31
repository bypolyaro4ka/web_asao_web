import re

import requests
from django.conf import settings


def update_issue_description(issue_key: str, description: str) -> None:
    url = f'{settings.JIRA_URL}/rest/api/2/issue/{issue_key}'
    headers = {
        'Authorization': f'Bearer {settings.JIRA_API_TOKEN}',
        'Content-Type': 'application/json',
    }
    existing = ''
    try:
        resp = requests.get(url, headers=headers, params={'fields': 'description'}, timeout=10)
        resp.raise_for_status()
        existing = resp.json().get('fields', {}).get('description') or ''
    except Exception:
        existing = ''
    if existing:
        existing = re.sub(
            r'(?m)^(Сумма чеков|К выплате сотруднику):.*$',
            "",
            existing,
        ).strip()
    if existing:
        description = f'{existing}\n\n{description}'
    payload = {'fields': {'description': description}}
    try:
        response = requests.put(url, headers=headers, json=payload, timeout=10)
        response.raise_for_status()
    except Exception:
        pass
