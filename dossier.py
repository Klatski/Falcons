"""TRACE Lite: досье по делу, страница для печати на A4.

Собирает одну HTML-страницу: ход денег, окно спасения, причины, решение аналитика, операции и счета. Риск здесь не считаем.
Кнопка в app.py открывает окно печати браузера, там можно выбрать «Сохранить как PDF». Новые библиотеки для этого не нужны.
Номера счетов и имя файла приходят из чужого файла, поэтому весь текст экранируем.
"""
from collections import Counter, defaultdict
from datetime import datetime
from html import escape

import report
import risk
from graph import FOLDER, SHIELD, VICTIM, columns, wrap

INK = {"высокий": "#b3261e", "средний": "#8a5a00", "низкий": "#4b5563"}      # те же уровни, но темнее: читаются на белой бумаге
DECISIONS = ["Пока не решено", "Нужна проверка", "Спросить клиента", "Похоже на честную операцию"]
MAX_PICTURE = 40                                                # больше счетов на листе не прочитать


def text(x):
    """Текст для страницы: экранирован, сумма не рвётся между строчками."""
    return escape(str(x).replace(" ₸", "\u00a0₸"))


def short(x, room):
    """Длинный номер счёта сокращаем в середине, целиком он есть в таблице."""
    room = max(6, int(room))
    return x if len(x) <= room else x[:(room + 1) // 2 - 1] + "…" + x[-(room // 2):]


def picture(D, ids, info):
    """Ход денег: слева направо, круг возвращается снизу. Возвращает SVG шириной в лист."""
    ids, cols = sorted(ids), columns(D, ids)
    level = {a: x for x, L in enumerate(cols) for a in L}
    pairs, done = Counter((D.src[i], D.dst[i]) for i in ids), Counter()
    out, inn = Counter(D.src[i] for i in ids), Counter(D.dst[i] for i in ids)
    n, crowd = len(cols), max(map(len, cols)) > 6               # в длинном столбике пишем только номера, роли есть в таблице
    gap = {2: 240, 3: 150, 4: 120, 5: 72}.get(n, 64)            # между карточками должна поместиться сумма
    card = max(64, min(136, (704 - gap * (n - 1)) / n))
    narrow = card < 96                                          # номер и оценка в одну строку не помещаются
    width, spot = n * card + gap * (n - 1), {}
    heights = {}
    for a in level:
        role = [f"риск {info.risk_score[a]}"] if narrow else []
        role += [] if crowd or info.role[a] == "обычный" else wrap(info.role[a], max(10, int(card / 6)))
        heights[a] = (max(24 + 11 * len(role), 26 * max((m for p, m in pairs.items() if a in p), default=1) + 4), role)
    tall = max(sum(heights[a][0] + 12 for a in L) - 12 for L in cols)
    for x, L in enumerate(cols):
        y = (tall - sum(heights[a][0] + 12 for a in L) + 12) / 2 + 14
        for a in L:
            spot[a] = (x * (card + gap), y, heights[a][0])
            y += heights[a][0] + 12
    scale, lines, labels, lane = 7 / max(D.amt[i] for i in ids), "", "", tall + 34
    for k, i in enumerate(ids, 1):
        a, b, w = D.src[i], D.dst[i], max(1.4, D.amt[i] * scale)
        (x1, y1, h1), (x2, y2, h2) = spot[a], spot[b]
        if level[b] <= level[a]:                                # деньги вернулись
            p, q = (x1 + card / 2, y1 + h1), (x2 + card / 2, y2 + h2)
            lines += f'<path d="M{p[0]:.1f} {p[1]:.1f}V{lane:.1f}H{q[0]:.1f}V{q[1] + 9:.1f}" stroke-width="{w:.1f}"/><path class="tip" d="M{q[0] - 5:.1f} {q[1] + 10:.1f}h10L{q[0]:.1f} {q[1] + 1:.1f}z"/>'
            at, side = ((p[0] + q[0]) / 2, lane), "middle"
            lane += 34
        else:
            bend = (done[a, b] - (pairs[a, b] - 1) / 2) * 26 + (h1 + 26 if level[b] - level[a] > 1 else 0)
            done[a, b] += 1
            p, q, m = (x1 + card, y1 + h1 / 2 + bend * .6), (x2 - 9, y2 + h2 / 2 + bend * .6), (x1 + card + x2 - 9) / 2
            lines += f'<path d="M{p[0]:.1f} {p[1]:.1f}C{m:.1f} {p[1] + bend * .4:.1f} {m:.1f} {q[1] + bend * .4:.1f} {q[0]:.1f} {q[1]:.1f}" stroke-width="{w:.1f}"/><path class="tip" d="M{q[0] - 1:.1f} {q[1] - 5:.1f}v10l9 -5z"/>'
            near = 1 - 38 / (q[0] - p[0])
            t = .5 if pairs[a, b] > 1 or out[a] == inn[b] else near if out[a] > inn[b] else 1 - near      # у веера подписи ближе к тому концу, где просторно
            s = 3 * t * t - 2 * t * t * t                       # высота кривой в этой точке
            at, side = (p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * s + bend * .4 * 3 * t * (1 - t)), "middle"
            if crowd and t != .5:                               # в длинном столбике сумма стоит вплотную к своей карточке, с той стороны, куда линия не идёт
                at, side = ((q[0] - 4, q[1]), "end") if t > .5 else ((p[0] + 5, p[1]), "start")
        above = not crowd or side == "middle" or (p[1] <= q[1] if side == "start" else q[1] <= p[1])
        up, down = at[1] - w / 2 - 3, at[1] + w / 2 + 10
        several, when = pairs[a, b] > 1, f"{D.df.timestamp[i]:%d.%m %H:%M}"      # несколько переводов одной пары: сумма и время в одну строку
        late = f'<tspan class="no2" dx="5">{when}</tspan>' if several and gap >= 150 else ""
        labels += f'<text class="sum" text-anchor="{side}" x="{at[0]:.1f}" y="{up if above else down:.1f}"><tspan class="no">{k}</tspan><tspan dx="{2 if card < 72 else 4}">{text(risk.tenge(D.amt[i]))}</tspan>{late}</text>'
        labels += "" if crowd or several else f'<text class="when" x="{at[0]:.1f}" y="{down:.1f}">{when}</text>'
    cards = ""
    for a, (x, y, h) in spot.items():
        role, top, pad = heights[a][1], y + (h - 11 * len(heights[a][1])) / 2 + 4, 5 if card < 72 else 7
        shield = f'<path class="shield" d="{SHIELD}" transform="translate({x + (card - pad - 8 if narrow else pad):.1f} {top + (3 if narrow else -8):.1f}) scale(.64)"/>' if info.role[a] == VICTIM else ""
        mark = 10 if shield and not narrow else 0                # в узкой карточке щит стоит во второй строке, рядом с оценкой
        cards += f'<rect x="{x:.1f}" y="{y:.1f}" width="{card:.1f}" height="{h:.1f}" rx="6"/>{shield}<text class="who" x="{x + pad + mark:.1f}" y="{top:.1f}">{text(short(a, (card - mark - (12 if narrow else 34)) / 6.4))}</text>'
        ink = f'style="fill:{INK[info.level[a]]}"'
        cards += "" if narrow else f'<text class="risk" x="{x + card - 7:.1f}" y="{top:.1f}" {ink}>{info.risk_score[a]}</text>'
        cards += "".join(f'<text class="{"level" if narrow and k == 1 else "role"}" x="{x + pad:.1f}" y="{top + 11 * k:.1f}" {ink if narrow and k == 1 else ""}>{text(s)}</text>' for k, s in enumerate(role, 1))
    page = max(708, width + 4)                                  # узкий рисунок не растягиваем, а ставим посередине
    return (f'<svg class="{"tight" if card < 72 else ""}" viewBox="{(width - page) / 2:.0f} 0 {page:.0f} {max(tall + 28, lane - 14):.0f}" role="img" aria-label="Ход денег: счета и переводы слева направо">'
            f'<g class="ways">{lines}</g><g class="cards">{cards}</g><g>{labels}</g></svg>')


def fonts():
    """Шрифт приложения. Страница печати открывается внутри приложения, поэтому берём файлы по тем же адресам."""
    found = ""
    for part in (FOLDER / ".streamlit" / "config.toml").read_text(encoding="utf-8").split("[[theme.fontFaces]]")[1:]:
        face = {k: v.strip('"') for k, v in (line.split(" = ", 1) for line in part.strip().splitlines() if " = " in line)}
        found += f"@font-face {{font-family: '{face['family']}'; font-weight: {face['weight']}; unicode-range: {face['unicodeRange']}; src: url('{face['url']}') format('woff2')}}\n"
    return found


def table(head, rows, numbers=(), whole=None):
    """Таблица. numbers: номера столбцов с числами, они прижаты вправо. whole: столбец, который нельзя переносить на две строки."""
    side = lambda k: ' class="n"' if k in numbers else ' class="w"' if k == whole else ""
    return (f'<table><thead><tr>{"".join(f"<th{side(k)}>{text(x)}</th>" for k, x in enumerate(head))}</tr></thead><tbody>'
            + "".join(f'<tr>{"".join(f"<td{side(k)}>{text(x)}</td>" for k, x in enumerate(row))}</tr>' for row in rows) + "</tbody></table>")


def page(number, D, cases, operations, members, links, bonds, rescue, decision, comment, source):
    """Страница досье. operations и members: операции и счета дела, rescue: три или четыре надписи окна спасения из graph.rescue_words() или None."""
    case, info = cases.iloc[number - 1], members.set_index("account")
    ids = sorted(D.id.index(x) for x in operations.transaction_id)
    best = operations.iloc[int(operations.risk_score.to_numpy().argmax())]
    first, last = operations.timestamp.min(), operations.timestamp.max()
    facts = (("Риск дела", f"{case.risk_score} из 100"), ("Сумма", risk.tenge(case.amount)), ("Операций", len(operations)), ("Счетов", len(members)),
             ("Начало", f"{first:%d.%m.%Y %H:%M}"), ("Длилось", case.duration if last > first else "одна операция"))
    near, trail = report.related_cases(number, members.account, links), [why for one, two, _, why in bonds if number in (one, two)]
    rows = [(k, x.transaction_id, f"{x.timestamp:%d.%m %H:%M}", x.sender_account, x.receiver_account, risk.tenge(x.amount), x.risk_score, x.reasons.split("; ")[0])
            for k, x in enumerate(operations.sort_values("timestamp", kind="stable").itertuples(), 1)]
    people = [(x.account, x.risk_score, x.role, risk.tenge(x.sum_in), risk.tenge(x.sum_out), ", ".join(f"№{n}" for n in links.get(x.account, []) if n != number) or "нет") for x in members.itertuples()]
    cells = lambda items: "".join(f"<div><dt>{text(a)}</dt><dd>{text(b)}</dd>{f'<dd class=more>{text(c)}</dd>' if c else ''}</div>" for a, b, c in items)
    parts = {
        "NUMBER": str(number), "SCHEME": text(case.case), "ABOUT": text(report.SCHEMES.get(case.case, "")),
        "FACTS": cells((a, b, "") for a, b in facts),
        "RESCUE": f'<section><h2>Окно спасения</h2><dl class="{"four" if len(rescue) > 3 else "three"}">{cells((a if a != "Окно спасения" else "Сколько длилось", b, c) for a, b, c in rescue)}</dl>'
                  "<p class=small>Оценка по переводам из файла. Остаток на счёте и снятие наличных в файле не видны.</p></section>" if rescue else "",
        "SHIELD": " Щит: возможно пострадавший." if len(members) <= MAX_PICTURE and any(members.role == VICTIM) else "",
        "PICTURE": picture(D, ids, info) if len(members) <= MAX_PICTURE else "<p>Счетов слишком много для рисунка, все переводы есть в таблице ниже.</p>",
        "BEST": text(best.transaction_id), "WHY": "".join(f"<li>{text(x)}</li>" for x in best.reasons.split("; ")),
        "HONEST": " ".join(f"<b>{title}:</b> {text(x)}." for title, x in report.honest(case.case)),
        "DECISION": text(decision), "COMMENT": f"<p>{text(comment)}</p>" if comment.strip() else '<p class="blank"></p><p class="blank"></p>',
        "OPERATIONS": table(("№", "Операция", "Время", "Отправитель", "Получатель", "Сумма", "Риск", "Главная причина"), rows, (0, 5, 6), 2),
        "SPLIT": "long" if len(members) > 25 else "", "ACCOUNTS": table(("Счёт", "Риск", "Роль", "Пришло", "Ушло", "Другие дела"), people, (1, 3, 4)),
        "NEAR": (f"След денег в другие дела: {text('; '.join(trail))}. " if trail else "") + "Общие счета с другими делами: "
                + ("; ".join(f"№{n} ({text(cases.case[n - 1])}): {text(', '.join(a))}" for n, a in near.items()) or "нет, магазины не считаем"),
        "NOTE": " ".join(report.NOTE), "SOURCE": text(source), "TODAY": f"{datetime.now():%d.%m.%Y}", "FONTS": fonts(),
    }
    html = (FOLDER / "assets" / "dossier.html").read_text(encoding="utf-8")
    pieces = html.split("%%")                                   # чётные куски: шаблон, нечётные: имена. Текст из файла второй раз не разбираем
    return "".join(parts[x] if k % 2 else x for k, x in enumerate(pieces))
