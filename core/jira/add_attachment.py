import hashlib
import os
from contextlib import closing
from typing import Dict, List, Optional

import requests
from django.conf import settings

CHUNK_SIZE = 8192


def _auth_headers(extra: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    headers = {'Authorization': f'Bearer {settings.JIRA_API_TOKEN}'}
    if extra:
        headers.update(extra)
    return headers


def _get_issue_attachments(issue_key: str) -> List[Dict[str, object]]:
    url = f'{settings.JIRA_URL}/rest/api/2/issue/{issue_key}'
    try:
        response = requests.get(
            url,
            headers=_auth_headers(),
            params={'fields': 'attachment'},
            timeout=30,
        )
        response.raise_for_status()
        data = response.json()
        return data.get('fields', {}).get('attachment', []) or []
    except Exception:
        return []


def _delete_attachment(attachment_id: str) -> None:
    url = f'{settings.JIRA_URL}/rest/api/2/attachment/{attachment_id}'
    try:
        response = requests.delete(
            url,
            headers=_auth_headers({'X-Atlassian-Token': 'no-check'}),
            timeout=30,
        )
        response.raise_for_status()
    except Exception:
        pass


def _calculate_local_hash(file_path: str) -> str:
    hasher = hashlib.md5()
    with open(file_path, 'rb') as src:
        for chunk in iter(lambda: src.read(CHUNK_SIZE), b''):
            hasher.update(chunk)
    return hasher.hexdigest()


def _get_remote_hash(content_url: str) -> Optional[str]:
    if not content_url:
        return None
    with closing(
            requests.get(
                content_url,
                headers=_auth_headers(),
                stream=True,
                timeout=30,
            )
    ) as response:
        response.raise_for_status()
        hasher = hashlib.md5()
        for chunk in response.iter_content(CHUNK_SIZE):
            if chunk:
                hasher.update(chunk)
        return hasher.hexdigest()


def add_attachment(issue_key: str, file_path: str) -> None:
    filename = os.path.basename(file_path)
    try:
        local_size = os.path.getsize(file_path)
        local_hash = _calculate_local_hash(file_path)
    except OSError:
        return

    attachments = _get_issue_attachments(issue_key)

    attachments_to_delete = []

    for attachment in attachments:
        attachment_id = attachment.get('id')
        if not attachment_id:
            continue

        filename_match = attachment.get('filename') == filename
        remote_hash: Optional[str] = None

        if filename_match or attachment.get('size') == local_size:
            try:
                remote_hash = _get_remote_hash(str(attachment.get('content')))
            except Exception:
                remote_hash = None

        if filename_match or (remote_hash and remote_hash == local_hash):
            attachments_to_delete.append(str(attachment_id))

    for attachment_id in attachments_to_delete:
        _delete_attachment(attachment_id)

    url = f'{settings.JIRA_URL}/rest/api/2/issue/{issue_key}/attachments'
    try:
        with open(file_path, 'rb') as src:
            files = {'file': (filename, src)}
            response = requests.post(
                url,
                headers=_auth_headers({'X-Atlassian-Token': 'no-check'}),
                files=files,
                timeout=30,
            )
            response.raise_for_status()
    except Exception:
        pass
