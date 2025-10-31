from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Dict


def build_ofd_signature(fn: Any, fd: Any, fp: Any) -> str:
    parts = []
    for value in (fn, fd, fp):
        if value is None:
            return ''
        text = str(value).strip()
        if not text:
            return ''
        parts.append(text)
    if len(parts) != 3:
        return ''
    return '|'.join(parts)


def _iter_nested_dicts(value: Any):
    if isinstance(value, Mapping):
        yield value
        for nested in value.values():
            yield from _iter_nested_dicts(nested)
    elif isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        for item in value:
            yield from _iter_nested_dicts(item)


_KEY_MAPPING: Dict[str, tuple[str, ...]] = {
    'fiscal_drive_number': ('fn', 'fiscalDriveNumber', 'fiscal_drive_number', 'ofd_fn'),
    'fiscal_document_number': ('fd', 'fiscalDocumentNumber', 'fiscal_document_number', 'ofd_fd'),
    'fiscal_sign': ('fp', 'fiscalSign', 'fiscal_sign', 'ofd_fp'),
    'ofd_datetime': (
        't',
        'date',
        'datetime',
        'dateTime',
        'operationDateTime',
        'operationDate',
        'ticketDate',
        'ticketDateTime',
        'receiptDateTime',
        'receiptDatetime',
        'fiscalDocumentDateTime',
    ),
}


def extract_ofd_metadata(ofd_payload: Any) -> Dict[str, str]:
    metadata = {
        'fiscal_drive_number': '',
        'fiscal_document_number': '',
        'fiscal_sign': '',
        'ofd_datetime': '',
    }
    if not isinstance(ofd_payload, Mapping):
        metadata['signature'] = ''
        return metadata

    for candidate in _iter_nested_dicts(ofd_payload):
        for field, keys in _KEY_MAPPING.items():
            if metadata[field]:
                continue
            for key in keys:
                if key in candidate:
                    value = candidate.get(key)
                    if value in (None, ''):
                        continue
                    metadata[field] = str(value).strip()
                    break

    metadata['signature'] = build_ofd_signature(
        metadata['fiscal_drive_number'],
        metadata['fiscal_document_number'],
        metadata['fiscal_sign'],
    )
    return metadata