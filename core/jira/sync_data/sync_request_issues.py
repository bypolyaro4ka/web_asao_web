import re
from decimal import Decimal, InvalidOperation

import requests
from django.conf import settings

from core.models import JiraIssue
from core.utils import extract_test_tag


def _update_issue_summary(key, summary):
    url = f'{settings.JIRA_URL}/rest/api/2/issue/{key}'
    headers = {
        'Authorization': f'Bearer {settings.JIRA_API_TOKEN}',
        'Content-Type': 'application/json',
    }
    payload = {'fields': {'summary': summary}}
    try:
        resp = requests.put(url, headers=headers, json=payload, timeout=10)
        resp.raise_for_status()
    except Exception:
        pass


def sync_request_issues():
    url = f'{settings.JIRA_URL}/rest/api/2/search'
    jql = 'issuetype in ("Выдать в подотчет аванс","Подготовить Авансовый отчет на")'
    headers = {
        'Authorization': f'Bearer {settings.JIRA_API_TOKEN}',
        'Content-Type': 'application/json',
    }
    params = {
        'jql': jql,
        'fields': 'summary,status,assignee,description,issuelinks,issuetype',
        'maxResults': 100,
    }
    try:
        resp = requests.get(url, headers=headers, params=params, timeout=10)
        resp.raise_for_status()
    except Exception:
        return

    data = resp.json()
    jira_keys = []
    for issue in data.get('issues', []):
        key = issue.get('key')
        fields = issue.get('fields', {})
        issue_type_name = fields.get('issuetype', {}).get('name', '').lower()
        summary = fields.get('summary') or ''
        if issue_type_name == 'выдать в подотчет аванс':
            issue_type = 'request'
            if not summary.lower().startswith('выдать'):
                summary = f'Выдать {summary}'.strip()
                _update_issue_summary(key, summary)
        elif issue_type_name == 'подготовить авансовый отчет на':
            issue_type = 'report'
        else:
            continue
        status = fields.get('status', {}).get('name')
        assignee = fields.get('assignee', {}).get('displayName')
        defaults = {
            'summary': summary,
            'status': status,
            'assignee': assignee,
            'issue_type': issue_type,
        }
        description = fields.get('description') or ''
        text = description or summary
        if issue_type == 'request':
            match = re.search(r'Выдача\s+аванса:\s*([\d\s]+[\.,]?\d*)', text, re.IGNORECASE)
            if match:
                number = match.group(1).replace(" ", "").replace(",", ".")
                try:
                    defaults['request_amount'] = Decimal(number)
                except InvalidOperation:
                    pass
        else:
            match = re.search(r'Сумма\s+чеков:\s*([\d\s]+[\.,]?\d*)', text, re.IGNORECASE)
            if match:
                number = match.group(1).replace(" ", "").replace(",", ".")
                try:
                    defaults['expense'] = Decimal(number)
                except InvalidOperation:
                    pass
        related_key = None
        for link in fields.get('issuelinks', []):
            for direction in ('inwardIssue', 'outwardIssue'):
                linked = link.get(direction)
                if not linked:
                    continue
                linked_type = linked.get('fields', {}).get('issuetype', {}).get('name', '').lower()
                if issue_type == 'request' and linked_type == 'подготовить авансовый отчет на':
                    related_key = linked.get('key')
                    break
                if issue_type == 'report' and linked_type == 'выдать в подотчет аванс':
                    related_key = linked.get('key')
                    break
            if related_key:
                break
        test_tag = extract_test_tag(summary)
        other_issue = None
        if not related_key and test_tag:
            other_issue = (
                JiraIssue.objects.filter(summary__icontains=test_tag)
                .exclude(key=key)
                .first()
            )
            if other_issue:
                related_key = other_issue.key
        if related_key:
            defaults['related_key'] = related_key
        obj, _ = JiraIssue.objects.update_or_create(key=key, defaults=defaults)
        if other_issue and other_issue.related_key != obj.key:
            other_issue.related_key = obj.key
            other_issue.save(update_fields=['related_key'])
        jira_keys.append(key)

    JiraIssue.objects.filter(issue_type__in=['request', 'report']).exclude(key__in=jira_keys).delete()
