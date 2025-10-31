import requests
from django.conf import settings


def update_issue_status(issue_key: str, status_name: str) -> None:
    url = f'{settings.JIRA_URL}/rest/api/2/issue/{issue_key}/transitions'
    headers = {
        'Authorization': f'Bearer {settings.JIRA_API_TOKEN}',
        'Content-Type': 'application/json',
    }
    try:
        resp = requests.get(url, headers=headers, timeout=10)
        resp.raise_for_status()
        transitions = resp.json().get('transitions', [])
        transition_id = None
        for tr in transitions:
            to_status = tr.get('to', {}).get('name', '')
            name = tr.get('name', '')
            if status_name.lower() in (to_status or '').lower() or status_name.lower() in (name or '').lower():
                transition_id = tr.get('id')
                break
        if transition_id:
            payload = {'transition': {'id': transition_id}}
            requests.post(url, headers=headers, json=payload, timeout=10)
    except Exception:
        pass
