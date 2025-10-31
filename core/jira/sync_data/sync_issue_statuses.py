import requests
from django.conf import settings

from core.models import JiraIssue


def sync_issue_statuses(keys):
    if not keys:
        return
    url = f'{settings.JIRA_URL}/rest/api/2/search'
    jql = 'key in (' + ','.join(keys) + ')'
    headers = {
        'Authorization': f'Bearer {settings.JIRA_API_TOKEN}',
        'Content-Type': 'application/json',
    }
    params = {'jql': jql, 'fields': 'status', 'maxResults': len(keys)}
    try:
        resp = requests.get(url, headers=headers, params=params, timeout=10)
        resp.raise_for_status()
    except Exception:
        return
    data = resp.json()
    returned_keys = []
    for issue in data.get('issues', []):
        key = issue.get('key')
        status = issue.get('fields', {}).get('status', {}).get('name')
        if key and status:
            JiraIssue.objects.filter(key=key).update(status=status)
            returned_keys.append(key)

    missing_keys = set(keys) - set(returned_keys)
    if missing_keys:
        JiraIssue.objects.filter(key__in=missing_keys).delete()
