import re
from decimal import Decimal, InvalidOperation

import requests
from django.conf import settings
from django.utils.dateparse import parse_date, parse_datetime
from core.models import JiraIssue
from core.utils import extract_test_tag

HIDDEN_STATUSES = {'Отменено'}


def get_user_issues(user):
    email = user.email
    url = f'{settings.JIRA_URL}/rest/api/2/search'
    jql = f'assignee = "{email}" order by updated DESC'
    headers = {
        'Authorization': f'Bearer {settings.JIRA_API_TOKEN}',
        'Content-Type': 'application/json',
    }
    fields = [
        'summary',
        'description',
        'status',
        'assignee',
        'issuetype',
        'issuelinks',
    ]
    end_date_field = getattr(settings, 'JIRA_END_DATE_FIELD', 'duedate')
    if end_date_field and end_date_field not in fields:
        fields.append(end_date_field)
    params = {
        'jql': jql,
        'fields': ','.join(fields),
    }
    try:
        response = requests.get(url, headers=headers, params=params, timeout=10)
        response.raise_for_status()
    except Exception:
        return []
    data = response.json()
    issues = []
    assignee_name = user.get_full_name()
    jira_keys = []

    for issue in data.get('issues', []):
        fields = issue.get('fields', {})
        assignee_name = fields.get('assignee', {}).get('displayName') or assignee_name
        summary = fields.get('summary')
        description = fields.get('description')
        issue_type_name = fields.get('issuetype', {}).get('name', '').lower()
        summary_lower = (summary or '').lower()
        if 'подготовить авансовый отчет на' in issue_type_name or 'подготовить авансовый отчет на' in summary_lower:
            issue_type = 'report'
        elif (
                'выдать в подотчет аванс' in issue_type_name
                or 'выдать в подотчет аванс' in summary_lower
        ):
            issue_type = 'request'
        else:
            issue_type = None

        status_name = fields.get('status', {}).get('name')
        issue_key = issue.get('key')
        end_date_raw = fields.get(end_date_field) if end_date_field else None
        end_date_value = None
        if isinstance(end_date_raw, str):
            parsed = parse_date(end_date_raw)
            if parsed:
                end_date_value = parsed
            else:
                parsed_dt = parse_datetime(end_date_raw)
                if parsed_dt:
                    end_date_value = parsed_dt.date()
        defaults = {
            'summary': summary,
            'status': status_name,
            'assignee': assignee_name,
            'issue_type': issue_type,
            'end_date': end_date_value,
        }

        if issue_type == 'request':
            text = description or summary or ''
            match = re.search(r'Выдача\s+аванса:\s*([\d\s]+[\.,]?\d*)', text, re.IGNORECASE)
            if match:
                number = match.group(1).replace(" ", "").replace(",", ".")
                try:
                    defaults['request_amount'] = Decimal(number)
                except InvalidOperation:
                    pass

        else:
            text = description or summary or ""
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
                .exclude(key=issue_key)
                .first()
            )
            if other_issue:
                related_key = other_issue.key
        if related_key:
            defaults['related_key'] = related_key

        obj, _ = JiraIssue.objects.update_or_create(
            key=issue_key,
            defaults=defaults,
        )
        if other_issue and other_issue.related_key != obj.key:
            other_issue.related_key = obj.key
            other_issue.save(update_fields=['related_key'])
        jira_keys.append(obj.key)

        if status_name not in HIDDEN_STATUSES:
            issues.append(obj)

    JiraIssue.objects.filter(assignee=assignee_name).exclude(key__in=jira_keys).delete()
    return issues
