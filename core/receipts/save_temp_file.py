import hashlib
import os
import uuid

from django.utils.text import get_valid_filename


def _build_stored_name(file_hash, uploaded_file_name):
    original_name = uploaded_file_name or ''
    base_name = os.path.basename(original_name)
    safe_name = get_valid_filename(base_name)
    if not safe_name:
        name_root, name_ext = os.path.splitext(base_name)
        safe_root = get_valid_filename(name_root) or 'receipt'
        safe_name = f'{safe_root}{name_ext}' if name_ext else safe_root
    if len(safe_name) > 128:
        name_root, name_ext = os.path.splitext(safe_name)
        safe_name = f'{name_root[:128]}{name_ext}' if name_ext else name_root[:128]
    unique_prefix = f'{file_hash[:12]}_{uuid.uuid4().hex}'
    return f'{unique_prefix}_{safe_name}' if safe_name else unique_prefix


def save_temp_file(uploaded_file, temp_dir):
    sha256 = hashlib.sha256()
    for chunk in uploaded_file.chunks():
        sha256.update(chunk)
    file_hash = sha256.hexdigest()
    uploaded_file.seek(0)
    stored_name = _build_stored_name(file_hash, uploaded_file.name)
    temp_path = os.path.join(temp_dir, stored_name)
    with open(temp_path, 'wb+') as destination:
        for chunk in uploaded_file.chunks():
            destination.write(chunk)
    return file_hash, temp_path, stored_name
