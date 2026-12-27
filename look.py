"""TRACE Lite: как выглядит страница. Чисел здесь не считаем, только показываем готовые.

Цвета и шрифт виджетов: .streamlit/config.toml. Остальное: assets/style.css, первый экран: assets/city.js, граф: assets/flow.html, лента: assets/timeline.js.
"""
import base64
import inspect
import re
from html import escape

import pandas as pd
import streamlit as st

import risk
from graph import COLORS, FOLDER, page

MONTHS = "января февраля марта апреля мая июня июля августа сентября октября ноября декабря".split()
LINK = "#9cc8ef"                                                     # тот же linkColor, что в config.toml
ALT = "alt" in inspect.signature(st.iframe).parameters               # в старых версиях Streamlit подписи у окна нет


# живая сцена первого экрана: рисует assets/city.js прямо на странице, щелчок по столбику или карточке возвращает номер дела
CITY = st.components.v2.component(
    "trace_city",
    html="""<div class="city"><canvas role="img"></canvas>
<div class="card" aria-hidden="true"><p class="when"></p><p class="sum"></p><p class="risk"></p><p class="scheme"></p><p class="more"></p><p class="hint">Открыть дело в демо-файле</p></div></div>""",
    css=(FOLDER / "assets" / "city.css").read_text(encoding="utf-8"),
    js=(FOLDER / "assets" / "city.js").read_text(encoding="utf-8"),
)


# лента переводов на вкладке «Данные»: assets/timeline.js, щелчок по переводу тоже возвращает номер дела
TIMELINE = st.components.v2.component(
    "trace_timeline",
    html="""<div class="line full">
<header><div><h2>Лента переводов</h2><p><b class="when"></b></p><p class="what"></p></div>
<div class="tools"><div class="spans" role="group" aria-label="Период"><button type="button" data-span="0">Всё</button><button type="button" data-span="604800">Неделя</button><button type="button" data-span="86400">День</button><button type="button" data-span="3600">Час</button></div>
<div class="dates"><input type="date" aria-label="С какого дня"><span aria-hidden="true">–</span><input type="date" aria-label="По какой день"></div>
<div class="zoom" role="group" aria-label="Масштаб"><button type="button" class="less" aria-label="Уменьшить">−</button><button type="button" class="more" aria-label="Приблизить">+</button></div></div></header>
<canvas class="main" tabindex="0" role="application"></canvas>
<div class="map" aria-hidden="true"><canvas class="mini"></canvas><div class="pane"></div></div>
<footer><span class="how"></span><span class="key"><span><i style="background:#ff7d6b"></i>Высокий риск</span><span><i style="background:#f0b850"></i>Средний</span><span><i style="background:#666d78"></i>Низкий</span></span></footer>
<div class="tip" aria-live="polite"><p class="t-when"></p><p class="t-sum"></p><p class="t-risk"></p><p class="t-who" translate="no"></p><p class="t-id"></p><p class="t-open"></p></div></div>""",
    css=(FOLDER / "assets" / "timeline.css").read_text(encoding="utf-8"),
    js=(FOLDER / "assets" / "timeline.js").read_text(encoding="utf-8"),
)


# шапка видна всегда, поэтому вкладку переключают и с середины страницы: новая вкладка всё равно открывается с начала
FROM_TOP = st.components.v2.component(
    "trace_from_top",
    js="""let open, page;
const now = () => document.querySelector('.st-key-tab > div > [role="tablist"] > [aria-selected="true"]')?.textContent;
export default () => {
  open ??= now();
  const main = document.querySelector('[data-testid="stMain"]');
  if (!main || main === page) return;
  page = main;
  new MutationObserver(() => {
    const tab = now();
    if (tab && open && tab !== open) main.scrollTo({top: 0, behavior: "instant"});
    open = tab ?? open;
  }).observe(main, {subtree: true, attributes: true, attributeFilter: ["aria-selected"]});
}""",
)


# выбрали дело: страница сдвигается ровно настолько, чтобы его заголовок и числа под списком стали видны.
# Двойной щелчок по строке открыл бы ещё и окошко таблицы с тем же текстом, а страница из-под него уезжает: для списка дел style.css его прячет
REVEAL = st.components.v2.component(
    "trace_reveal",
    js="""let last = "";
addEventListener("pointerdown", e => document.documentElement.classList.toggle("in-cases", !!e.target.closest?.('[class*="st-key-pick_cases"]')), true);
export default ({data, parentElement}) => {
  if (data === last) return;
  last = data;
  const place = data && (parentElement.host ?? parentElement).closest(".st-key-chosen");
  if (place) setTimeout(() => place.scrollIntoView({block: "nearest", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth"}), 150);
}""",
)


def solid(text):
    """Сумма не рвётся между строчками: «900 000 ₸» с неразрывными пробелами."""
    return re.sub(r"(?<=\d) (?=[\d₸])", "\u00a0", text)


def style(photo):
    """Общее оформление. photo: снимок ноября фоном. Он нужен, где живой сцены нет: на вкладках «Риски» и «Граф», пока файл не загружен, и без демо-файла."""
    css = (FOLDER / "assets" / "style.css").read_text(encoding="utf-8")
    if photo:
        css += ('.stApp {background: #141619 url("app/static/november.webp") 62% 100% / cover no-repeat}'
                "@media (max-height: 760px) {.stApp {background-position: 62% calc(100% + 96px)}}"
                "@media (max-width: 640px) {.stApp {background-size: auto 56dvh; background-position: 62% 100%}}")
    st.html(f"<style>{css}</style>")


def brand():
    """Название слева от вкладок. Невидимая строка загружает шрифт целиком: иначе таблицы успевают нарисовать ₸ и № чужим."""
    with st.container(key="brand"):
        st.html('<p class="brand" translate="no">TRACE Lite</p><span class="glyphs" aria-hidden="true">Ая A0 ₸ № → ә ғ қ ң ө ұ ү һ</span>')
        FROM_TOP(key="from_top")


def frame(html, height, alt):
    st.iframe(html, height=height, **({"alt": alt} if ALT else {}))


def hero():
    st.html('<div class="hero"><h1>Видно, какие переводы проверить первыми</h1>'
            "<p>TRACE Lite оценит каждую операцию от 0 до 100, объяснит причины и покажет, куда ушли деньги</p></div>")


def city(tx, cases):
    """Данные живой сцены: один столбик на час, в нём самый рискованный перевод этого часа."""
    first = tx.timestamp.min().normalize()
    kind = tx.risk_score.map(lambda s: 2 if s >= 70 else 1 if s >= 40 else 0)
    at = tx.assign(day=(tx.timestamp - first).dt.days, hour=tx.timestamp.dt.hour, kind=kind).sort_values(["kind", "amount"], ascending=False, kind="stable")
    at = at[at.day < 30]
    count, case_of = at.groupby(["day", "hour"]).size(), case_numbers(cases)
    cells = []
    for x in at.drop_duplicates(["day", "hour"]).itertuples():
        more = int(count[x.day, x.hour]) - 1
        cells.append([int(x.day), int(x.hour), float(x.amount), int(x.risk_score), x.level, int(x.kind), f"{x.timestamp.day} {MONTHS[x.timestamp.month - 1]}, {x.timestamp:%H:%M}",
                      solid(risk.tenge(x.amount)), case_of.get(x.transaction_id, 0), f"И ещё {risk.plural(more, 'перевод', 'перевода', 'переводов')} в этот час" if more else ""])
    return {"cells": cells, "schemes": list(cases.case), "alt": f"Переводы демо-файла, {period(tx.timestamp)}: столбики по дням и часам, красным высокий риск. Тот же файл открывает кнопка «Посмотреть на примере»."}


def case_numbers(cases):
    """Операция → номер её первого дела."""
    found = {}
    for n, ids in enumerate(cases.transactions if len(cases) else [], 1):
        for x in ids.split():
            found.setdefault(x, n)
    return found


def picture(svg, live=False):
    """Адрес рисунка схемы для таблицы или страницы. live: линии один раз прорисовываются по порядку переводов."""
    if live:
        svg = svg.replace("<g ", "<style>path{stroke-dasharray:1 1;animation:go .45s cubic-bezier(.22,1,.36,1) backwards}@keyframes go{from{stroke-dashoffset:1}}"
                          "@media (prefers-reduced-motion:reduce){path{animation:none}}</style><g ", 1)
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()


def top(title, text, tag="h1", sign=None):
    """Заголовок с пояснением. sign: рисунок схемы, он стоит слева от заголовка дела."""
    image = f'<img src="{picture(sign, live=True)}" alt="" width="120" height="60">' if sign else ""
    st.html(f'<div class="top{" with-sign" if sign else ""}">{image}<div><{tag}>{escape(title)}</{tag}><p>{escape(solid(text))}</p></div></div>')


def reveal(chosen):
    """Показать выбранное дело, если оно ниже края окна. chosen: что выбрано, пустая строка значит ничего."""
    REVEAL(key="reveal", data=chosen)


def empty(title, text):
    """Место под списком, пока ничего не выбрано."""
    st.html(f'<div class="empty"><h2>{escape(title)}</h2><p>{escape(text)}</p></div>')


def number(n):
    return f"{n:,}".replace(",", "\u00a0")


def period(times):
    """1–30 ноября 2026 или 28 октября – 3 ноября 2026."""
    a, b = times.min(), times.max()
    end = f"{b.day} {MONTHS[b.month - 1]} {b.year}"
    if a.date() == b.date():
        return end
    if (a.year, a.month) == (b.year, b.month):
        return f"{a.day}–{end}"
    return f"{a.day} {MONTHS[a.month - 1]}{f' {a.year}' if a.year != b.year else ''} – {end}"


def share(tx):
    """Сколько операций в каждом уровне риска."""
    parts = [(name, bounds, int((tx.level == level).sum()), COLORS[level]) for name, bounds, level in
             (("Высокий", "70–100", "высокий"), ("Средний", "40–69", "средний"), ("Низкий", "0–39", "низкий"))]
    bar = "".join(f'<i style="flex:{n} 1 0;background:{color}"></i>' for _, _, n, color in parts if n)
    rows = "".join(f'<div><dt><i style="background:{color}"></i>{name}, {bounds}</dt><dd>{number(n)}</dd></div>' for name, bounds, n, color in parts)
    st.html(f'<div class="share"><div class="bar" aria-hidden="true">{bar}</div><dl>{rows}</dl></div>')


def person(row, note):
    """Карточка счёта, note: откуда взяты причины. Номер и причины приходят из чужого файла, поэтому всё экранируем."""
    color = COLORS[row.level]
    word = ("операция", "операции", "операций")
    facts = (("Пришло", risk.tenge(row.sum_in), risk.plural(row.n_in, *word)), ("Ушло", risk.tenge(row.sum_out), risk.plural(row.n_out, *word)), ("Дела", row.cases or "нет", ""))
    table = "".join(f'<div><dt>{name}</dt><dd>{escape(solid(value))}</dd><dd class="small">{more}</dd></div>' for name, value, more in facts)
    st.html(f'<div class="person"><section><h2 translate="no">{escape(row.account)}</h2><p>{escape(row.role)}</p>'
            f'<div class="score" style="color:{color}"><b>{row.risk_score}</b> {row.level} риск</div><div class="meter"><i style="width:{row.risk_score}%;background:{color}"></i></div></section>'
            f'<section><dl>{table}</dl></section>'
            f'<section><h3>Причины</h3><ul>{"".join(f"<li>{escape(solid(x))}</li>" for x in row.reasons.split("; "))}</ul><p class="note">{escape(note)}</p></section></div>')


def timeline(tx, cases, key, on_open, limit=20000):
    """Все переводы файла по времени: вверх сумма, вниз риск. Масштаб и сдвиг живут в assets/timeline.js, щелчок по переводу возвращает номер дела.
    limit: сколько переводов рисуем. В большом файле остаются самые рискованные и крупные, и лента об этом пишет."""
    first, last = tx.timestamp.min(), tx.timestamp.max()
    if last - first >= pd.Timedelta(days=2):                        # целые дни: подписи стоят ровно на полуночи
        first, last = first.normalize(), last.normalize() + pd.Timedelta(days=1)
    span = max((last - first).total_seconds(), 60)
    rows = tx.assign(at=(tx.timestamp - first).dt.total_seconds(), kind=tx.risk_score.map(lambda s: 2 if s >= 70 else 1 if s >= 40 else 0))
    if len(rows) > limit:
        rows = rows.sort_values(["kind", "amount"], ascending=False, kind="stable").head(limit)
    rows, case_of = rows.sort_values("at", kind="stable"), case_numbers(cases)
    most = float(rows.amount.max()) or 1.0
    sums, seen = [], 0.0
    for v in (m * 10 ** p for p in range(0, 13) for m in (1, 2, 5)):
        if v <= most and (v / most) ** 0.5 - seen >= 0.2:
            seen = (v / most) ** 0.5
            sums.append([v, f"{v // 10**6} млн ₸" if v >= 10**6 else f"{v // 1000} тыс. ₸" if v >= 1000 else f"{v} ₸"])
    alt = (f"Лента переводов: {risk.plural(len(tx), 'операция', 'операции', 'операций')}, {period(tx.timestamp)}, высокий риск у {int((tx.level == 'высокий').sum())}. "
           "Стрелки влево и вправо ведут по рискованным переводам, Enter открывает дело, плюс и минус меняют масштаб, ноль показывает весь период.")
    data = {"start": (first.tz_localize(None) - pd.Timestamp(0)).total_seconds(), "span": span, "total": len(tx), "most": most, "sums": sums, "alt": alt, "schemes": list(cases.case) if len(cases) else [],
            "rows": [[float(x.at), float(x.amount), int(x.risk_score), int(x.kind), str(x.transaction_id), str(x.sender_account), str(x.receiver_account), case_of.get(x.transaction_id, 0)] for x in rows.itertuples()]}
    TIMELINE(key=key, data=data, on_open_change=on_open)
