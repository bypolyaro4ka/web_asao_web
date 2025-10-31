import time
from typing import Tuple, Dict, Any

import requests
from PIL import Image
from django.conf import settings

try:
    from pyzbar.pyzbar import decode as qr_decode
except Exception:
    qr_decode = None


def _post_with_retry(
        data: dict | None = None,
        files: dict | None = None,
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


def check_ofd_qr(
        file_path: str,
        token: str = settings.OFD_TOKEN,
        timeout: int = 30,
        retries: int = 4,
) -> Tuple[bool, str, Dict[str, Any] | None]:
    if not file_path:
        return False, 'Укажите file_path (QR).', None

    unreadable = False
    qr_data = None
    try:
        with Image.open(file_path) as image:
            decoded = qr_decode(image) if qr_decode else []
            if decoded:
                qr_data = decoded[0].data.decode('utf-8')
            else:
                unreadable = True
    except Exception:
        unreadable = True

    if qr_data:
        payload = {'token': token, 'qrraw': qr_data}
        ok, res = _post_with_retry(data=payload, timeout=timeout, retries=retries)
        if ok:
            return True, '', res
        return False, res.get('text', 'Чек не найден в ОФД'), res

    try:
        with open(file_path, 'rb') as f:
            data = {'token': token}
            files = {'qrfile': ('qr.jpg', f, 'image/jpeg')}
            ok, res = _post_with_retry(data=data, files=files, timeout=timeout, retries=retries)
            if ok:
                return True, '', res
            if unreadable:
                return False, 'Не удалось распознать QR-код', res
            return False, res.get('text', 'Чек не найден в ОФД'), res
    except Exception:
        return False, 'Не удалось распознать QR-код', None
