import re
from decimal import Decimal, InvalidOperation

import requests
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import IntegrityError

from core.models import JiraIssue, PaymentTask
from core.utils import extract_test_tag


def _parse_summary(summary):
    test_tag = extract_test_tag(summary)
    if test_tag:
        return None, None, test_tag
    pattern = r'(?:Выплата|Возврат)\s+([\d\s]+[\.,]?\d*)\s+по\s+задаче\s+([A-Z]+-\d+)'
    match = re.search(pattern, summary, re.IGNORECASE)
    if not match:
        return None, None, None
    amount_str, issue_key = match.groups()
    amount_str = amount_str.replace(' ', '').replace(',', '.')
    try:
        amount = Decimal(amount_str)
    except InvalidOperation:
        amount = Decimal('0')
    return amount, issue_key, None


def _parse_amount(description):
    pattern = r'(?:Сумма к выплате|Сумма к возврату):\s*([\d\s]+[\.,]?\d*)'
    match = re.search(pattern, description, re.IGNORECASE)
    if not match:
        return None
    amount_str = match.group(1).replace(' ', '').replace(',', '.')
    try:
        return Decimal(amount_str)
    except InvalidOperation:
        return None


def sync_payment_tasks():
    url = f'{settings.JIRA_URL}/rest/api/2/search'
    jql = 'summary ~ "Возврат" OR summary ~ "Выплата"'
    headers = {
        'Authorization': f'Bearer {settings.JIRA_API_TOKEN}',
        'Content-Type': 'application/json',
    }
    params = {
        'jql': jql,
        'fields': 'summary,status,assignee,description',
        'maxResults': 1000,
    }
    try:
        resp = requests.get(url, headers=headers, params=params, timeout=10)
        resp.raise_for_status()
    except Exception:
        return

    data = resp.json()
    User = get_user_model()
    jira_keys = []
    for issue in data.get('issues', []):
        key = issue.get('key')
        fields = issue.get('fields', {})
        summary = fields.get('summary') or ''
        description = fields.get('description') or ''
        lower = summary.lower()
        if not (lower.startswith('возврат') or lower.startswith('выплата')):
            continue
        task_type = 'refund' if lower.startswith('возврат') else 'payout'
        amount_from_summary, base_key, test_tag = _parse_summary(summary)
        amount = _parse_amount(description)
        if amount is None:
            amount = amount_from_summary
        base_issue = None
        if base_key:
            base_issue, _ = JiraIssue.objects.get_or_create(
                key=base_key, defaults={'summary': base_key}
            )
        elif test_tag:
            base_issue = JiraIssue.objects.filter(summary__icontains=test_tag).first()
        if not base_issue:
            continue
        if amount is None:
            amount = Decimal('0')
        assignee = None
        assignee_email = fields.get('assignee', {}).get('emailAddress')
        if assignee_email:
            try:
                assignee = User.objects.get(email=assignee_email)
            except User.DoesNotExist:
                pass
        status = fields.get('status', {}).get('name') or 'К исполнению'
        task = PaymentTask.objects.filter(jira_key=key).first()

        if not task and base_issue:
            task = PaymentTask.objects.filter(issue=base_issue).first()

        if task:
            updates = {
                'issue': base_issue,
                'amount': amount,
                'task_type': task_type,
                'assignee': assignee,
                'status': status,
            }
            for field, value in updates.items():
                setattr(task, field, value)
            if not task.jira_key:
                task.jira_key = key
            task.save()
        else:
            try:
                PaymentTask.objects.create(
                    jira_key=key,
                    issue=base_issue,
                    amount=amount,
                    task_type=task_type,
                    assignee=assignee,
                    status=status,
                )
            except IntegrityError:
                task = PaymentTask.objects.filter(issue=base_issue).first()
                if task:
                    task.jira_key = key
                    task.amount = amount
                    task.task_type = task_type
                    task.assignee = assignee
                    task.status = status
                    task.save()
        jira_keys.append(key)

    PaymentTask.objects.filter(jira_key__isnull=False).exclude(jira_key__in=jira_keys).delete()
