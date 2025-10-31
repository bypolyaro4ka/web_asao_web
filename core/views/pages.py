from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone

from core.jira.create_data.get_user_avatar import get_user_avatar
from core.jira.create_data.get_user_issues import get_user_issues


def index(request: HttpRequest) -> HttpResponse:
    context = {
        'title': 'АСАО - Главная страница',
    }
    return render(request, 'core/index.html', context)


@login_required
def profile(request: HttpRequest) -> HttpResponse:
    jira_issues = [
        issue
        for issue in get_user_issues(request.user)
        if 'подготовить авансовый отчет на' in (issue.summary or '').lower()
    ]
    today = timezone.localdate()
    for issue in jira_issues:
        issue.is_overdue = bool(issue.end_date and issue.end_date < today)
    context = {
        'title': 'АСАО - Личный кабинет',
        'jira_issues': jira_issues,
        'jira_url': settings.JIRA_URL,
        'jira_avatar': get_user_avatar(request.user.email),
    }
    return render(request, 'core/profile.html', context)


@login_required
def jira_issue_report(request: HttpRequest, issue_key: str) -> HttpResponse:
    return redirect('advance_report', issue_key=issue_key)
