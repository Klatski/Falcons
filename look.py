"""TRACE Lite: как выглядит страница. Чисел здесь не считаем, только показываем готовые.

Цвета и шрифт виджетов: .streamlit/config.toml. Остальное: assets/style.css, первый экран: assets/city.js, граф: assets/flow.html, лента: assets/timeline.js.
"""
import base64
import inspect
import re
from html import escape

import pandas as pd
import streamlit as st

import honest
import risk
from graph import COLORS, FOLDER, VICTIM, page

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


# досье: страница собирается в невидимом окне, и браузер сразу открывает печать. Там же выбирают «Сохранить как PDF»
PRINT = st.components.v2.component(
    "trace_print",
    html='<button type="button"></button>',
    css="""button {font: 400 .875rem/1.6 var(--st-font); height: 2.5rem; padding: 0 .75rem; color: var(--st-text-color); background: #191b1f; white-space: nowrap;
  border: 1px solid var(--st-border-color); border-radius: var(--st-button-radius); cursor: pointer; touch-action: manipulation; transition: border-color .15s, transform .12s}
button:hover {border-color: var(--st-primary-color); color: var(--st-primary-color)}
button:active {transform: scale(.97)}
button:focus-visible {outline: 2px solid var(--st-primary-color); outline-offset: 2px}""",
    js="""export default ({data, parentElement}) => {
  const button = parentElement.querySelector("button");
  button.textContent = data.label;
  button.onclick = () => {
    document.getElementById("trace-dossier")?.remove();
    const page = document.createElement("iframe");
    page.id = "trace-dossier";
    page.title = data.label;
    page.setAttribute("aria-hidden", "true");
    page.style.cssText = "position:fixed;left:-10000px;top:0;width:210mm;height:297mm;border:0";
    page.onload = async () => {
      await page.contentDocument.fonts.ready;
      page.contentWindow.focus();
      page.contentWindow.print();
    };
    page.srcdoc = data.html;
    document.body.append(page);
  };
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
    """Сумма не рвётся между строчками: «900 000 ₸» с неразрывными пробелами. Звёздочка своего признака тоже не отрывается от слова."""
    return re.sub(r"(?<=\d) (?=[\d₸])| (?=★)", "\u00a0", text)


def plain(text):
    """Текст из файла для st.markdown, подписей и кнопок. Без этого номер счёта 4400****1234 потеряет звёздочки: Markdown примет их за жирный шрифт."""
    return re.sub(r"([!-/:-@\[-`{-~])", r"\\\1", text)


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


def starred(name):
    """Название схемы. У своих признаков команды к нему добавлен знак ★."""
    return f"{name} ★" if name in OWN else name


def print_button(label, html):
    """Кнопка, которая сразу открывает печать готовой страницы."""
    PRINT(key="print", data={"label": label, "html": html}, width="content")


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


def heading(level):
    """Вопрос, на который отвечают причины."""
    return {"высокий": "Почему тревога", "средний": "Почему средний риск"}.get(level, "Почему не тревога")


def version(parts):
    """Честная версия дела или одной тревоги: рассказ, доводы за и против, вопросы. parts: из honest.every() или honest.alone(). Возвращает кусок страницы."""
    return honest.html(parts, lambda x: escape(solid(x))) if parts else ""


def why(row, parts=()):
    """Объяснение одной операции: оценка и причины, у спокойной тоже. parts: честная версия дела, в которое она входит."""
    st.html(f'<div class="empty why"><h2>{heading(row.level)}: <span translate="no">{escape(row.transaction_id)}</span>, <b style="color:{COLORS[row.level]}">риск {row.risk_score}</b></h2>'
            f'<ul>{"".join(f"<li>{escape(solid(x))}</li>" for x in row.reasons.split("; "))}</ul>{version(parts)}</div>')


def section(title, text):
    """Заголовок с пояснением."""
    st.html(f'<div class="section"><h2>{escape(title)}</h2><p>{escape(text)}</p></div>')


def trick(x, move):
    """Ответ системы в игре «Обмани нас»: итог, что она заметила и что помогло её обойти."""
    best = x["mine"].loc[x["mine"].risk_score.idxmax()]
    title, text, color = {
        "схема": ("Поймано", f"Система связала переводы в одну схему: {x['scheme'].lower()}. Самый высокий риск {x['top']}.", COLORS["высокий"]),
        "признак": ("Поймано наполовину", f"Высокий риск есть ({x['top']}), но схемы система не увидела. Аналитик начнёт с отдельных переводов, а связь между ними ему придётся искать самому.", COLORS["средний"]),
        "обошли": ("Вы обманули систему", f"Самый высокий риск {x['top']}, а высоким он считается с 70. Первыми эти переводы аналитик не проверит.", "var(--ink)"),
    }[x["verdict"]]
    items = lambda rows: "<ul>" + "".join(f"<li>{escape(solid(s))}</li>" for s in rows) + "</ul>"
    parts = f"<h3>{heading(best.level)}: самый рискованный перевод</h3>{items(best.reasons.split('; '))}"
    if x["changes"]:
        parts += "<h3>Что вам помогло. Схему было бы видно, если:</h3>" + items(x["changes"]) + "<h3>Почему правила такие</h3>" + items(x["why"])
        parts += '<p class="note">Это слабое место системы. Чтобы его закрыть, нужны данные, которых в файле нет: история клиента, устройство, жалобы.</p>'
    else:
        parts += '<p class="note">Попробуйте сложнее: пауза 30 часов или сумма 8 000 ₸ с паузой 3 часа.</p>'
    if x["night"]:
        parts += '<p class="note">Часть переводов попала на ночь. Это отдельный признак, поэтому с другой паузой риск может быть и ниже, и выше.</p>'
    st.html(f'<div class="trick" role="status" style="--mark:{color}"><h2>{title}</h2><p class="move">{escape(solid(move))}</p><p>{escape(solid(text))}</p>{parts}</div>')


def after(minutes):
    """45 мин, 1 ч, 1 ч 30 мин."""
    return risk.duration(minutes / 60).replace(" 0 мин", "")


def minute_title(price):
    """Строка, которую видно, пока «Цена минуты» свёрнута: самый поздний срок, когда больше половины денег ещё в пути."""
    late = [(m, s) for m, s in price["marks"] if s > 0.5]
    return "**Цена минуты:** " + (f"в этом файле через {after(late[-1][0])} после первой тревоги {late[-1][1]:.0%} денег ещё в пути" if late else "сколько денег ещё в пути после первой тревоги")


def minute(price):
    """Цена минуты: сколько денег ещё не дошло до последнего счёта через N минут после первой тревоги. Считает rescue.price()."""
    rows = "".join(f'<div><dt>{escape(after(m))}</dt><dd><span aria-hidden="true"><i style="width:{s:.1%}"></i></span><b>{s:.0%}</b></dd></div>' for m, s in price["marks"])
    some = f"Посчитано для {price['cases']} дел из {price['all']}, для остальных файл слишком большой. " if price["cases"] < price["all"] else ""
    st.html(f'<div class="minute"><p>В {risk.plural(price["cases"], "деле", "делах", "делах")} через посредников прошло {escape(solid(risk.tenge(price["total"])))}. '
            f'Сколько из них ещё не дошло до последнего счёта через это время после первой тревоги:</p><dl>{rows}</dl><p class="note">{some}Тревогу считаем только по переводам, которые к той минуте уже прошли. Первая тревога бывает только о крупной сумме, схему видно позже. Дела, которые система не нашла, сюда не входят. В другом файле числа будут другими.</p></div>')


OWN = ("Невозможный переезд", "Сбор и вывод", "Круг", "Веер и сбор")   # свои признаки, которые становятся делами. В таблице у своих признаков знак ★
WEIGHTS = (                                                          # баллы из risk.analyze(): изменятся правила там, изменить и здесь
    ("Поток денег", (("Цепочка от 4 переводов, круг ★, веер и сбор ★, сбор и вывод ★", "90"), ("Цепочка из 3 переводов: паузы до 2 часов или дольше", "85 или 72"),
                     ("Деньги пришли и ушли дальше: за час или медленнее, до 12 часов", "70 или 40"))),
    ("Получатель", (("5 и больше людей за сутки платят на один счёт, и деньги остались: обычные, мелкие или одинаковые суммы", "72, 45 или 40"),
                    ("Пробный перевод ★ до 1 000 ₸, потом тому же человеку намного больше", "75 или 45"))),
    ("Ритм", (("4 и больше получателей за 20 минут: ночью или днём", "75, 72 или 55"), ("Одна операция ночью, с 00:00 до 06:00", "до 20"))),
    ("Сумма", (("Выше обычной в 8, 5 или 3 раза", "70, 45 или 25"), ("Чуть ниже круглой суммы: 3 и больше одному человеку за 48 часов или одна", "75 или 25"))),
    ("Место", (("Невозможный переезд ★: быстрее 900 км/ч и дальше 200 км", "50"),)),
    ("Контекст", (("Новый получатель и новый счёт, моложе 30 дней", "5 и 10"),)),
)


def weights(scores, kinds):
    """Как считается риск: группы признаков, баллы и почему граница 70. scores: оценки всех операций файла, kinds: схемы всех его дел."""
    rows = ""
    for group, signs in WEIGHTS:
        name = f'<th scope="rowgroup" rowspan="{len(signs)}">{group}</th>'
        for sign, points in signs:
            rows += f'<tr>{name}<td>{escape(solid(sign))}</td><td class="points">{points}</td></tr>'
            name = ""                                                # название группы стоит один раз, в первой её строке
    sides = [int(x) for x in (scores[scores < 70].max(), scores[scores >= 70].min()) if x == x]      # ближайшие к границе оценки, у пустой стороны NaN
    close = [str(x) for x in sides if abs(x - 70) < 5]
    edge = (f"В этом файле рядом с границей 70 есть {'оценки' if len(close) > 1 else 'оценка'} {' и '.join(close)}: такие операции посмотрите внимательнее." if close else
            f"В этом файле между {sides[0]} и {sides[1]} нет ни одной операции: граница 70 проходит не впритык." if len(sides) > 1 else
            "В этом файле все операции по одну сторону границы 70.")
    found = [f"{name.lower()} ({risk.plural(n, 'дело', 'дела', 'дел')})" for name in OWN if (n := list(kinds).count(name))]
    own = f"В этом файле они нашли: {', '.join(found)}." if found else "Дел по ним в этом файле нет."
    st.html('<div class="weights"><p>Из каждой группы берём только самый сильный признак, поэтому один факт не считается дважды. Группы складываем, максимум 100.</p>'
            f'<table><thead><tr><th>Группа</th><th>Признак</th><th class="points">Баллы</th></tr></thead><tbody>{rows}</tbody></table>'
            f"<p>Знаком ★ отмечены признаки, которых нет в примерах кейса, их добавили мы. {own}</p>"
            "<p>Признак от 70 баллов сам даёт тревогу. Слабые вместе её не дают: ночь, новый получатель, новый счёт и сумма втрое выше обычной это 60. "
            "Город и возраст счёта без другой причины не дают больше 65. Магазин, зарплата, постоянный получатель и складчина оценку снижают. "
            "Цепочку из мелких сумм ловим, только если каждый за 2 часа отдал дальше почти всё и не постоянному получателю.</p>"
            f"<p>{edge}</p></div>")


def first(found, shown):
    """Заголовок блока «Проверить первыми». found: сколько дел подошло, shown: сколько из них показываем."""
    order = "Сначала свежие, считая от конца файла. " if found > 1 else "Время считаем до конца файла. "
    more = f"Показаны {shown} из {found}. " if found > shown else ""
    st.html(f'<div class="minute"><h3>Проверить первыми</h3><p>Деньги дошли до последнего счёта не через банкомат и дальше по файлу не ушли. '
            f"{order}{more}Остатков в файле нет, поэтому «до» и «возможно».</p></div>")


def passed(hours):
    """Сколько времени прошло: «прошло 40 мин», «прошло 7 ч», «прошёл 1 день», «прошло 5 дней». Часы и дни только полные."""
    if hours < 1:
        return f"прошло {int(hours * 60)} мин"
    if hours < 24:
        return f"прошло {int(hours)} ч"
    days = int(hours // 24)
    return f"{'прошёл' if days % 10 == 1 and days % 100 != 11 else 'прошло'} {risk.plural(days, 'день', 'дня', 'дней')}"


def first_case(case, x, time):
    """Почему это дело проверить первым. x: строка из rescue.first(), time: когда пришёл последний перевод."""
    where = f"на счёте {x['accounts'][0]}" if len(x["accounts"]) == 1 else f"на счетах {' и '.join(x['accounts'])}" if len(x["accounts"]) == 2 else f"на {len(x['accounts'])} счетах"
    st.html(f'<div class="first"><h4>Дело {x["number"]}. {escape(case)}</h4><p><b>До {escape(solid(risk.tenge(x["amount"])))}</b>, возможно, ещё {escape(where)}</p>'
            f'<p class="note">Пришли {time:%d.%m, %H:%M}, {passed(x["ago"])}</p></div>')


def live(x):
    """Цена быстрой тревоги: сколько тревог система потом сняла сама. Считает rescue.live()."""
    alarms, extra = risk.plural(x["alarms"], "тревога", "тревоги", "тревог"), x["extra"]
    st.html(f'<div class="minute"><p>Если проверять каждый перевод сразу, будет <b>{alarms}</b>. '
            + (f'Из них <b>{extra}</b> система потом сняла сама' + (f', {x["payout"]} это зарплата: первые выплаты похожи на угон счёта' if x["payout"] else "") + ". " if extra else "Ни одну из них система потом не сняла. ")
            + (f'Ещё {risk.plural(x["late"], "операция получила", "операции получили", "операций получили")} высокий риск только позже.' if x["late"] else "") + "</p></div>")


def person(row, note):
    """Карточка счёта, note: откуда взяты причины. Номер и причины приходят из чужого файла, поэтому всё экранируем."""
    color = COLORS[row.level]
    word = ("операция", "операции", "операций")
    facts = (("Пришло", risk.tenge(row.sum_in), risk.plural(row.n_in, *word)), ("Ушло", risk.tenge(row.sum_out), risk.plural(row.n_out, *word)), ("Дела", row.cases or "нет", ""))
    table = "".join(f'<div><dt>{name}</dt><dd>{escape(solid(value))}</dd><dd class="small">{more}</dd></div>' for name, value, more in facts)
    st.html(f'<div class="person"><section><h2 translate="no">{escape(row.account)}</h2><p class="{"shield" if row.role == VICTIM else ""}">{escape(row.role)}</p>'
            f'<div class="score" style="color:{color}"><b>{row.risk_score}</b> {row.level} риск</div><div class="meter"><i style="width:{row.risk_score}%;background:{color}"></i></div></section>'
            f'<section><dl>{table}</dl></section>'
            f'<section><h3>{"Причины" if row.level != "низкий" else heading(row.level)}</h3><ul>{"".join(f"<li>{escape(solid(x))}</li>" for x in row.reasons.split("; "))}</ul><p class="note">{escape(note)}</p></section></div>')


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
