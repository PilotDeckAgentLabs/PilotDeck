# -*- coding: utf-8 -*-
"""Atomic file write utilities."""

import os
import json
from typing import Dict, Any


def write_json_atomic(file_path: str, data: Dict[str, Any], **json_kwargs):
    """Write JSON data to file atomically using tmp+replace pattern.
    
    Args:
        file_path: Target file path
        data: Dict to serialize as JSON
        **json_kwargs: Additional arguments for json.dump (e.g., indent=2)
    """
    os.makedirs(os.path.dirname(file_path), exist_ok=True)
    temporary_path = f"{file_path}.tmp"
    with open(temporary_path, "w", encoding="utf-8") as output:
        options: dict[str, Any] = {"ensure_ascii": False, "indent": 2}
        options.update(json_kwargs)
        json.dump(data, output, **options)
    os.replace(temporary_path, file_path)
