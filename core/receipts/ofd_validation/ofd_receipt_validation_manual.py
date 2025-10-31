import re
import time
from datetime import datetime
from typing import Tuple, Dict, Any

import requests
from django.conf import settings


def _post_with_retry(
        data: dict,
        files: Dict | None = None,
        timeout: int = 30,
        retries: int = 4,
        base_delay: float = 1.5,
) -> Tuple[bool, Dict[str, Any]]:
    attempt = 0
    while True:
        try:
            resp = requests.post(
                settings.OFD_API_URL, data=data, files=files, timeout=timeout
            )
            resp.raise_for_status()
            result = resp.json()
        except (requests.RequestException, ValueError) as e:
            if attempt < retries:
                attempt += 1
                time.sleep(base_delay * attempt)
                continue
            return False, {'text': f'Ошибка запроса ОФД: {e}'}

        code = str(result.get('code'))
        if code == '1':
            return True, result
        if code in {'2', '4'} and attempt < retries:
            attempt += 1
            time.sleep(base_delay * attempt)
            continue
        return False, result


def _normalize_datetime(dt_str: str) -> str:
    if not dt_str:
        return dt_str
    dt_str = dt_str.strip().replace('T', ' ')

    patterns = [
        '%Y%m%d %H%M',
        '%Y%m%d %H:%M',
        '%Y-%m-%d %H:%M',
        '%Y/%m/%d %H:%M',
        '%Y.%m.%d %H:%M',
        '%d.%m.%Y %H:%M',
        '%d-%m-%Y %H:%M',
        '%d/%m/%Y %H:%M',
        '%Y-%m-%d %H:%M:%S',
        '%d.%m.%Y %H:%M:%S',
        '%Y%m%d%H%M',
    ]

    for fmt in patterns:
        try:
            dt = datetime.strptime(dt_str, fmt)
            return dt.strftime('%Y%m%dT%H%M')
        except ValueError:
            continue

    digits = re.sub(r'\D', '', dt_str)
    if len(digits) >= 12:
        digits = digits[:12]
        for fmt in ('%Y%m%d%H%M', '%d%m%Y%H%M'):
            try:
                dt = datetime.strptime(digits, fmt)
                return dt.strftime('%Y%m%dT%H%M')
            except ValueError:
                continue

    return dt_str


def check_ofd_manual(
        manual: dict,
        token: str = settings.OFD_TOKEN,
        timeout: int = 30,
        retries: int = 4,
) -> Tuple[bool, str, Dict[str, Any] | None]:
    payload = {
        'token': manual.get('token') or token,
        'fn': manual['fn'],
        'fd': manual['fd'],
        'fp': manual['fp'],
        't': _normalize_datetime(manual.get('t', '')),
        'n': str(manual['n']),
        's': str(manual['s']),
        'qr': str(manual.get('qr', '0')),
    }
    ok, res = _post_with_retry(data=payload, timeout=timeout, retries=retries)
    if ok:
        return True, '', res
    return False, res.get('text', 'Чек не найден в ОФД'), res
