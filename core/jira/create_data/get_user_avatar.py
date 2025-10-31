import requests
from django.conf import settings


def get_user_avatar(email: str):
    url = f'{settings.JIRA_URL}/rest/api/2/user/search'
    headers = {
        'Authorization': f'Bearer {settings.JIRA_API_TOKEN}',
        'Content-Type': 'application/json',
    }
    params = {'username': email, 'query': email}
    try:
        response = requests.get(url, headers=headers, params=params, timeout=10)
        response.raise_for_status()
    except Exception:
        return None
    data = response.json()
    if isinstance(data, list) and data:
        user = data[0]
    elif isinstance(data, dict):
        user = data
    else:
        return None
    avatar_urls = user.get('avatarUrls', {})
    return (
            avatar_urls.get('48x48')
            or avatar_urls.get('24x24')
            or avatar_urls.get('16x16')
    )
