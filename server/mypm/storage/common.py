# -*- coding: utf-8 -*-
from collections import deque
from typing import List


def read_last_lines(file_path: str, max_lines: int = 200) -> List[str]:
    try:
        lines: deque[str] = deque(maxlen=max_lines)
        with open(file_path, 'r', encoding='utf-8', errors='replace') as f:
            for line in f:
                lines.append(line.rstrip('\n'))
        return list(lines)
    except FileNotFoundError:
        return []
