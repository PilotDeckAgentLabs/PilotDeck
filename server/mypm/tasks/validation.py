"""Validate untrusted task fields and inline evidence without I/O."""

import base64
import binascii
import math
import struct
from .model import Chart, ChartPoint, TaskError


def field(body: dict, name: str, required=False, limit=4000) -> str:
    value = body.get(name, "")
    if not isinstance(value, str) or len(value) > limit or "\x00" in value:
        raise TaskError(f"{name} 格式不正确或超过 {limit} 字")
    if required and not value.strip():
        raise TaskError(f"请填写 {name}")
    return value.strip()


def chart_data(body: dict) -> Chart | None:
    chart = body.get("chart")
    if chart is None:
        return None
    if not isinstance(chart, dict):
        raise TaskError("图表格式无效")
    points = chart.get("points")
    if not isinstance(points, list) or not 1 <= len(points) <= 30:
        raise TaskError("请提供 1 至 30 个数据点")
    validated_points: list[ChartPoint] = []
    for point in points:
        value = point.get("value") if isinstance(point, dict) else None
        if (
            (type(value) is not int and type(value) is not float)
            or not 0 <= value <= 1e15
            or not math.isfinite(value)
        ):
            raise TaskError("柱状图需要非负数值")
        validated_points.append(
            ChartPoint(label=field(point, "label", True, 80), value=value)
        )
    return Chart(
        points=validated_points,
        unit=field(chart, "unit", True),
        period=field(chart, "period", True),
        source=field(chart, "source", True),
    )


def preview_image(body: dict) -> str | None:
    # Previews are supplied by the executor. Never fetch a URL or read a client path.
    value = field(body, "previewPng", limit=1400000)
    if not value:
        return None
    try:
        raw = base64.b64decode(value, validate=True)
    except (ValueError, binascii.Error):
        raise TaskError("截图需要 PNG Base64 编码") from None
    if len(raw) < 33 or not raw.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"):
        raise TaskError("仅支持 PNG 截图")
    width, height = struct.unpack(">II", raw[16:24])
    if not (0 < width <= 4096 and 0 < height <= 4096):
        raise TaskError("截图尺寸超出限制")
    return value
