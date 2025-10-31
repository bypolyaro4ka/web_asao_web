from core.views.advance_report import advance_report
from core.views.auth import login_view, logout_view, register
from core.views.pages import index, jira_issue_report, profile

__all__ = [
    'advance_report',
    'index',
    'jira_issue_report',
    'login_view',
    'logout_view',
    'profile',
    'register',
]
