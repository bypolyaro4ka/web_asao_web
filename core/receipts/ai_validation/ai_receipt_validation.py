import json

import requests
from django.apps import apps
from django.conf import settings


from core.receipts.ai_validation.defaults import (
    DEFAULT_GREY_KEYWORDS,
    DEFAULT_RECEIPT_VALIDATION_PROMPT,
)

def _find_items(ofd_payload):
    data = (ofd_payload or {}).get('data')
    if isinstance(data, dict):
        json_data = data.get('json')
        if isinstance(json_data, dict):
            if isinstance(json_data.get('items'), list):
                return json_data['items']
            document = json_data.get('document')
            if isinstance(document, dict):
                receipt = document.get('receipt')
                if isinstance(receipt, dict) and isinstance(receipt.get('items'), list):
                    return receipt['items']
            if isinstance(json_data.get('ticket'), dict):
                ticket = json_data['ticket']
                if isinstance(ticket.get('items'), list):
                    return ticket['items']
        if isinstance(data.get('items'), list):
            return data['items']
    if isinstance(ofd_payload, dict) and isinstance(ofd_payload.get('items'), list):
        return ofd_payload['items']
    return []


def _get_first_nonempty(*values):
    for value in values:
        if isinstance(value, str) and value.strip():
            return value.strip()
    for value in values:
        if value not in (None, '', []):
            return value
    return ''


def _normalize_amount(value):
    if value is None:
        return None
    if isinstance(value, str):
        cleaned = value.replace(',', '.').strip()
        try:
            amount = float(cleaned)
        except ValueError:
            digits = ''.join(ch for ch in cleaned if ch.isdigit())
            if digits:
                return float(digits) / 100
            return None
        if '.' not in cleaned:
            amount = amount / 100
        return amount
    if isinstance(value, (int, float)):
        amount = float(value)
        if isinstance(value, int):
            amount = amount / 100
        return amount
    return None


def _format_items_text(ofd_payload):
    items = _find_items(ofd_payload)
    if not isinstance(items, list):
        items = []
    formatted_lines = []
    for index, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            continue
        name = _get_first_nonempty(
            item.get('name'),
            item.get('itemName'),
            item.get('label'),
            item.get('product'),
        )
        if not name:
            continue
        quantity = item.get('quantity') or item.get('qty') or item.get('count')
        total = _normalize_amount(item.get('sum') or item.get('total'))
        price = _normalize_amount(item.get('price'))
        parts = [f'{index}. {name}']
        if quantity not in (None, ''):
            parts.append(f'количество: {quantity}')
        if price is not None:
            parts.append(f'цена: {price:.2f} руб.')
        if total is not None:
            parts.append(f'сумма: {total:.2f} руб.')
        formatted_lines.append(', '.join(parts))
    return '\n'.join(formatted_lines)


def _normalize_text(value):
    if not isinstance(value, str):
        return ''
    return value.lower().replace('ё', 'е')


def _keyword_in_text(text, keyword):
    if not text or not keyword:
        return False
    if keyword == 'алкоголь' and 'безалкоголь' in text:
        return False
    return keyword in text


def _get_validation_settings():
    prompt = DEFAULT_RECEIPT_VALIDATION_PROMPT
    keywords = list(DEFAULT_GREY_KEYWORDS)
    SettingsModel = apps.get_model('core', 'ReceiptValidationSettings')
    if SettingsModel is not None:
        settings_instance = SettingsModel.objects.first()
        if settings_instance:
            if settings_instance.prompt:
                prompt = settings_instance.prompt
            items = settings_instance.get_prohibited_items()
            if items:
                keywords = list(items)
    unique_keywords = tuple(
        dict.fromkeys(keyword for keyword in keywords if keyword)
    )
    return prompt, unique_keywords


def _check_grey_goods(ofd_payload, keywords):
    items = _find_items(ofd_payload)
    if not isinstance(items, list):
        items = []

    detected = []
    for item in items:
        if not isinstance(item, dict):
            continue
        name = _get_first_nonempty(
            item.get('name'),
            item.get('itemName'),
            item.get('label'),
            item.get('product'),
        )
        normalized_name = _normalize_text(name)
        if not normalized_name:
            continue
        for keyword in keywords:
            if _keyword_in_text(normalized_name, keyword):
                detected.append(name)
                break

    if detected:
        return False, f"Обнаружены запрещенные товары: {', '.join(detected)}"

    raw_text = ''
    try:
        if ofd_payload:
            raw_text = _normalize_text(json.dumps(ofd_payload, ensure_ascii=False))
    except (TypeError, ValueError):
        raw_text = ''

    if raw_text:
        matched_keywords = [
            keyword for keyword in keywords if _keyword_in_text(raw_text, keyword)
        ]
        if matched_keywords:
            unique_keywords = ', '.join(sorted(set(matched_keywords)))
            return False, (
                'Обнаружены запрещенные товары по ключевым словам: '
                f'{unique_keywords}'
            )

    return True, ''

def check_ai(ofd_payload):
    prompt, keywords = _get_validation_settings()
    list_validation_result, list_validation_message = _check_grey_goods(ofd_payload, keywords)
    if not list_validation_result:
        return list_validation_result, list_validation_message

    items_text = _format_items_text(ofd_payload)
    if items_text:
        items_section = f'Позиции чека:\n{items_text}'
    else:
        raw_source = (ofd_payload or {}).get('data') if isinstance(ofd_payload, dict) else ofd_payload
        raw_json = ''
        try:
            if raw_source:
                raw_json = json.dumps(raw_source, ensure_ascii=False)
        except (TypeError, ValueError):
            raw_json = ''
        if raw_json:
            items_section = (
                'Не удалось извлечь позиции из данных чека. '
                f'Сырые данные: {raw_json}'
            )
        else:
            items_section = 'Не удалось извлечь позиции из данных чека.'


    headers = {
        'Authorization': f'Bearer {settings.AI_TOKEN}',
        'Content-Type': 'application/json'
    }

    data = {
        'model': 'vis-mistralai/mistral-small-3.1-24b-instruct',
        'messages': [
            {'role': 'user', 'content': [
                {'type': 'text', 'text': prompt},
                {'type': 'text', 'text': items_section},
            ]}
        ],
        'max_tokens': 50,
    }

    try:
        resp = requests.post(
            settings.AI_API_URL, headers=headers, json=data, timeout=60
        )
        resp.raise_for_status()
        answer = resp.json()['choices'][0]['message']['content'].strip()
        answer_lower = answer.lower()
        if answer_lower.startswith('чек не валиден') or answer.startswith('❌'):
            return False, answer
        if answer_lower.startswith('чек валиден') or answer.startswith('✅'):
            return True, ''
        if 'чек не валиден' in answer_lower:
            return False, answer
        if 'чек валиден' in answer_lower:
            return True, ''
        return False, 'Ошибка анализа ИИ'
    except Exception as e:
        if not list_validation_result:
            return list_validation_result, list_validation_message
        fallback_message = (
            'Проверка ИИ недоступна. Запрещенные товары по списку не обнаружены.'
        )
        if str(e):
            fallback_message = (
                f'Проверка ИИ недоступна ({e}). '
                'Запрещенные товары по списку не обнаружены.'
            )
        return list_validation_result, fallback_message
