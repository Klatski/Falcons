"""Lucide SVG иконки для Streamlit.

Файлы лежат в assets/lucide (из пакета lucide-static, лицензия ISC — см. assets/lucide/LICENSE).

Пример:
    import streamlit as st
    from lucide_icons import lucide_svg

    st.html(f"{lucide_svg('triangle-alert', size=20, color='#b45309')} Риск выше порога")
"""

import re
from pathlib import Path

ICON_DIR = Path(__file__).resolve().parent / "assets" / "lucide"
_NAME = re.compile(r"^[a-z0-9-]+$")
_COMMENT = re.compile(r"<!--.*?-->\s*", re.S)


def lucide_svg(name: str, size: int = 18, color: str = "currentColor") -> str:
    """Вернуть SVG-разметку иконки Lucide по имени, например 'check' или 'triangle-alert'."""
    if not _NAME.match(name):
        raise ValueError(f"Некорректное имя иконки: {name!r}")
    path = ICON_DIR / f"{name}.svg"
    if not path.is_file():
        raise FileNotFoundError(f"Иконка {name!r} не найдена в {ICON_DIR}. Скопируй её из lucide-static.")
    svg = _COMMENT.sub("", path.read_text(encoding="utf-8"))
    svg = svg.replace('width="24"', f'width="{size}"', 1)
    svg = svg.replace('height="24"', f'height="{size}"', 1)
    svg = svg.replace('stroke="currentColor"', f'stroke="{color}"', 1)
    return svg.strip()
