"""TRACE Lite: след денег и соседи счёта.

Запуск:  python graph.py transactions.csv T000433     след одной операции
         python graph.py transactions.csv ACC0126     самая рискованная операция счёта
         python graph.py transactions.csv 1           дело целиком, номер строки в cases.csv
Создаёт graph.html. Интерфейс берёт те же данные из scene() и рисует их через render().

Цепочка и соседи это разные вопросы:
  trace()      куда ушли ИМЕННО ЭТИ деньги и откуда пришли (важны время и сумма)
  neighbors()  с кем счёт вообще связан (время не важно)
"""
import base64
import json
import math
import sys
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

import pandas as pd

import risk

COLORS = {"высокий": "#ff7d6b", "средний": "#f0b850", "низкий": "#a0a5ae"}
FOLDER = Path(__file__).resolve().parent
VICTIM = "источник, возможно пострадавший"                       # роль из risk.py: этих людей надо защищать, а не подозревать, поэтому рядом с номером щит
SHIELD = "M6 0L12 2.2V6.6C12 10.2 9.4 12.9 6 14C2.6 12.9 0 10.2 0 6.6V2.2Z"        # щит 12 на 14, тот же рисунок в style.css
CARD, CHIP = 176, 156                                               # ширина карточки счёта в следе и у соседа
LONG = 6                                                            # столбик длиннее рисуем плотнее, иначе всё мелкое
GAP = 9                                                             # между лентами у края карточки, чтобы стрелки не слипались


def trace(D, start, forward=True, window=48, min_share=0.05, max_steps=6):
    """След денег от операции start (номер строки в D).

    Идём по операциям в порядке времени и помним, сколько отслеживаемых денег лежит на каждом счёте.
    Счёт отправил перевод не позже window часов после прихода: считаем, что ушли эти деньги,
    но не больше, чем их там осталось. Поэтому дробление и слияние получаются сами.
    forward=False: то же самое назад во времени, откуда деньги взялись.
    Возвращает ({операция: (шаг, сумма следа)}, {счёт: сколько на нём осело}).
    """
    a_from, a_to = (D.src, D.dst) if forward else (D.dst, D.src)
    order = range(start + 1, D.n) if forward else range(start - 1, -1, -1)
    total = D.amt[start]
    found, lots = {start: (0, total)}, defaultdict(list)            # lots: счёт -> [сумма, время, шаг]
    lots[a_to[start]].append([total, D.t[start], 0])
    for i in order:
        fresh = [x for x in lots.get(a_from[i], []) if x[0] > 0 and abs(D.t[i] - x[1]) <= window and x[2] < max_steps]
        money = min(D.amt[i], sum(x[0] for x in fresh))
        if not fresh or money < min_share * total:
            continue
        left, step = money, 0
        for x in fresh:                                             # первым пришло, первым ушло
            part = min(left, x[0])
            if part > 0:
                x[0] -= part; left -= part; step = max(step, x[2] + 1)
        found[i] = (step, money)
        lots[a_to[i]].append([money, D.t[i], step])
    rest = {a: sum(x[0] for x in L) for a, L in lots.items()}
    return found, {a: m for a, m in rest.items() if m > 0.5}


def neighbors(D, account, steps=2):
    """Соседи счёта на 1-2 шага. Через магазины и зарплату не идём: через них связан весь город."""
    seen, layer, rows = {account}, [account], []
    for step in range(1, steps + 1):
        new = defaultdict(lambda: {"in": [], "out": [], "via": set()})
        for a in layer:
            if a in D.shops and a != account:
                continue
            for ids, key, side in ((D.out.get(a, []), "out", D.dst), (D.inn.get(a, []), "in", D.src)):
                for i in ids:
                    if side[i] not in seen and (i not in D.payout or a == account):
                        new[side[i]][key].append(i); new[side[i]]["via"].add(a)
        for b, x in new.items():
            ids = x["in"] + x["out"]
            link = "прислал и получил" if x["in"] and x["out"] else "прислал" if x["in"] else "получил"
            rows.append((b, step, link, ", ".join(sorted(x["via"])), len(ids), D.amt[ids].sum(), D.df.timestamp[max(ids)]))
        seen |= set(new); layer = list(new)
    return pd.DataFrame(rows, columns=["account", "step", "link", "via", "transfers", "amount", "last"])


def find(D, tx, target):
    """Номер строки по transaction_id или по счёту (самая рискованная его операция)."""
    if target in D.id:
        return D.id.index(target)
    ids = D.out.get(target, []) + D.inn.get(target, [])
    if not ids:
        raise ValueError(f"Нет такой операции или счёта: {target}")
    return max(ids, key=lambda i: (tx.risk_score[i], D.amt[i]))


def columns(D, ids):
    """Слева источник, справа конец: деньги на картинке идут слева направо, назад возвращается только круг.
    Возвращает столбики счетов. Внутри столбика счёт стоит напротив тех, с кем он связан: так ленты меньше пересекаются."""
    level = {}
    for i in sorted(ids):
        a, b = D.src[i], D.dst[i]
        if a not in level:
            level[a] = level[b] - 1 if b in level else 0
        level.setdefault(b, level[a] + 1)
    found = defaultdict(list)
    for a, x in level.items():
        found[x].append(a)
    cols = [found[x] for x in sorted(found)]
    near = defaultdict(list)
    for i in ids:
        near[D.src[i]].append(D.dst[i]); near[D.dst[i]].append(D.src[i])
    for _ in range(4):
        place = {a: k - (len(L) - 1) / 2 for L in cols for k, a in enumerate(L)}
        for L in cols:
            L.sort(key=lambda a: sum(place[b] for b in near[a]) / len(near[a]))
    return cols


def wrap(text, width=21):
    """Роль счёта в одну-две строки."""
    lines = [""]
    for word in text.split():
        if lines[-1] and len(lines[-1]) + len(word) >= width:
            lines.append("")
        lines[-1] = f"{lines[-1]} {word}".strip()
    return lines


def sign(D, ids, levels, size=(120, 60)):
    """Рисунок схемы для списка дел: маленький граф без подписей. Точка это счёт, цвет точки его риск, линия это перевод, толщина линии сумма.
    levels: счёт -> уровень риска. Круг рисуем кольцом, остальное слева направо, как на большом графе. Возвращает SVG."""
    ids, cols, (w, h) = sorted(ids), columns(D, ids), size
    level = {a: x for x, L in enumerate(cols) for a in L}
    total = Counter()
    for i in ids:
        total[D.src[i], "out"] += D.amt[i]; total[D.dst[i], "in"] += D.amt[i]
    scale, pairs, done = 9 / max(total.values()), Counter((D.src[i], D.dst[i]) for i in ids), Counter()
    ring = all(len(L) == 1 for L in cols) and any(level[D.dst[i]] <= level[D.src[i]] for i in ids)
    spot, dots, lines = {}, "", ""
    for x, L in enumerate(cols):
        step = min(17, (h - 12) / max(1, len(L) - 1))
        for k, a in enumerate(L):
            turn = math.pi * (1 + 2 * x / len(cols))
            spot[a] = ((w / 2 + 38 * math.cos(turn), h / 2 + (h / 2 - 9) * math.sin(turn)) if ring
                       else (8 + (w - 16) * x / max(1, len(cols) - 1), h / 2 + (k - (len(L) - 1) / 2) * step))
            dots += f'<circle cx="{spot[a][0]:.1f}" cy="{spot[a][1]:.1f}" r="{min(5.5, step * 0.42):.1f}" fill="{COLORS[levels[a]]}"/>'
    for n, i in enumerate(ids):
        a, b = D.src[i], D.dst[i]
        (x1, y1), (x2, y2), m = spot[a], spot[b], (spot[a][0] + spot[b][0]) / 2
        if ring:
            path = f"A38 {h / 2 - 9:.1f} 0 0 1 {x2:.1f} {y2:.1f}"
        else:                                                       # несколько переводов одному счёту расходятся веером
            bend = (done[a, b] - (pairs[a, b] - 1) / 2) * min(14, 64 / pairs[a, b]) + (26 if level[b] - level[a] != 1 else 0)
            path = f"C{m:.1f} {y1 + bend:.1f} {m:.1f} {y2 + bend:.1f} {x2:.1f} {y2:.1f}"
        done[a, b] += 1
        lines += f'<path d="M{x1:.1f} {y1:.1f}{path}" stroke-width="{max(1.4, D.amt[i] * scale):.1f}" pathLength="1" style="animation-delay:{0.1 + 0.4 * n / len(ids):.2f}s"/>'
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}"><g fill="none" stroke="#7fb6e6" stroke-opacity=".62">{lines}</g>{dots}</svg>')


def scene(D, tx, accounts, start, window=48, case=None, account=None, steps=1, title=None, story=None):
    """Всё, что нарисовано на графе: карточки счетов, ленты переводов и соседи. Рисует это assets/flow.html.

    case: номера операций через пробел из cases.csv. Тогда показываем всё дело, а не след одной операции.
    account: выбранный счёт, он есть в следе или в деле. Обводим его и показываем его соседей на steps шагов (0, 1 или 2).
    Без account соседей показываем у получателя операции, а в деле не показываем совсем.
    story: функция «операции → (перемотка, окно спасения)» из rescue.py. С ней шкала времени показывает то, что было известно в ту минуту."""
    ahead, rest = trace(D, start, True, window)
    back, _ = trace(D, start, False, window)
    money = {i: float(m) for part in (back, ahead) for i, (_, m) in part.items()}
    if case:
        ids = [D.id.index(x) for x in case.split()]
        money, rest = {i: float(D.amt[i]) for i in ids}, {}
    info = accounts.set_index("account")
    order, cols = sorted(money), columns(D, money)
    level = {a: x for x, L in enumerate(cols) for a in L}
    past, rescue = story(order) if story else (None, None)
    was = {a: [wrap(x["accounts"][a][2]) if a in x["accounts"] and x["accounts"][a][2] != "обычный" else [] for x in past or []] for a in level}

    # ---------- ленты: толщина это сумма ----------
    sides = defaultdict(list)                                       # (счёт, "out" или "in") -> операции
    for i in order:
        sides[D.src[i], "out"].append(i); sides[D.dst[i], "in"].append(i)
    scale = 58 / max(sum(money[i] for i in L) for L in sides.values())
    wide = {i: max(2.5, money[i] * scale) for i in order}
    pairs = Counter((D.src[i], D.dst[i]) for i in order)
    apart = {i: 44 if pairs[D.src[i], D.dst[i]] > 1 else 0 for i in order}      # переводы одному счёту расходятся, чтобы подписи не слиплись

    def span(L):
        return sum(max(wide[i], apart[i]) for i in L) + GAP * (len(L) - 1)

    # ---------- карточки ----------
    nodes, spot = [], {}
    gap = {5: 158, 6: 132}.get(len(cols), 210 if len(cols) < 5 else 118)
    for x, L in enumerate(cols):
        sizes, space = [], 14 if len(L) > LONG else 34
        for a in L:
            role = info.role[a]
            lines = wrap(role) if role != "обычный" else []
            if a in rest:
                lines.append(f"осело до {risk.tenge(rest[a])}")
            text = 16 + 18 * max(map(len, [lines, *was[a]])) + 13      # при перемотке роль может занять больше строк
            sizes.append((a, lines, text, max(text + 26, span(sides[a, "out"]) + 20, span(sides[a, "in"]) + 20)))
        y = -(sum(s[3] for s in sizes) + space * (len(L) - 1)) / 2
        for a, lines, text, h in sizes:
            spot[a] = (x * (CARD + gap), y, h)
            nodes.append({"id": a, "x": x * (CARD + gap), "y": y, "w": CARD, "h": h, "text": text, "lines": lines})
            y += h + space
    low = max(y + h for _, y, h in spot.values())

    # ---------- откуда и куда идёт каждая лента ----------
    port = {}
    for (a, side), L in sides.items():
        other = D.dst if side == "out" else D.src
        x, y, h = spot[a]
        at = y + h / 2 - span(L) / 2
        # снизу выходят ленты, которые пойдут в обход: через столбик или назад
        for i in sorted(L, key=lambda i: (level[D.dst[i]] - level[D.src[i]] != 1, spot[other[i]][1], i)):
            room = max(wide[i], apart[i])
            port[i, side] = (x + (CARD if side == "out" else 0), at + room / 2)
            at += room + GAP
    flows, lane = [], low + 46
    zero = pd.Timestamp(0)
    for k, i in enumerate(order, 1):
        a, b, p, q = D.src[i], D.dst[i], port[i, "out"], port[i, "in"]
        out, inn = len(sides[a, "out"]), len(sides[b, "in"])
        flow = {"k": k, "id": D.id[i], "a": a, "b": b, "w": wide[i], "start": i == start, "time": f"{D.df.timestamp[i]:%d.%m %H:%M}",
                "t": (D.df.timestamp[i].tz_localize(None) - zero).total_seconds(), "gap": risk.duration(D.t[i] - D.t[order[k - 2]]) if k > 1 else "",
                "sum": risk.tenge(money[i]), "of": f"из {risk.tenge(D.amt[i])}" if money[i] < 0.99 * D.amt[i] else "",
                "risk": int(tx.risk_score[i]), "reasons": tx.reasons[i].split("; "),
                "at": 0.5 if pairs[a, b] > 1 or out == inn else 0.5 + (0.24 if max(out, inn) > 4 else 0.12) * (1 if out > inn else -1)}
        if level[b] <= level[a]:                                    # деньги вернулись: лента идёт назад под всеми карточками
            flow |= {"back": True, "path": [p, (p[0] + 44, p[1]), (p[0] + 44, lane), (q[0] - 44, lane), (q[0] - 44, q[1]), q], "mid": (p[0] + q[0]) / 2}
            lane += wide[i] + 46
        else:
            path = [p]
            for x in range(level[a] + 1, level[b]):                 # счета между ними обходим снизу, чтобы лента не пряталась за чужой карточкой
                left = x * (CARD + gap)
                y = p[1] + (q[1] - p[1]) * (x - level[a]) / (level[b] - level[a])
                near_card = [spot[c] for c in cols[x] if spot[c][1] - 30 < y < spot[c][1] + spot[c][2] + 30]
                if near_card:
                    y = max(s[1] + s[2] for s in (spot[c] for c in cols[x])) + 34 + wide[i] / 2
                    low, lane = max(low, y + wide[i] / 2), max(lane, y + wide[i] / 2 + 46)
                    path += [(left - 10, y), (left + CARD + 10, y)]
            flow |= {"path": [*path, q]}
        flows.append(flow)
    if lane > low + 46:
        low = max(low, lane - 20)

    # ---------- соседи ----------
    who = account or D.dst[start]                                   # чьих соседей показываем
    near = neighbors(D, who, steps if account or not case else 0)   # в деле без выбранного счёта соседи только мешают
    near = near[~near.account.isin(spot)].assign(risk=lambda t: t.account.map(info.risk_score))
    width = len(cols) * (CARD + gap) - gap
    row = max(5, min(8, int((width + 14) // (CHIP + 14))))
    chips, titles, known, y = [], [], set(spot), low + 96
    for step, limit in ((1, 12), (2, 24)):
        rows = near[near.step == step].sort_values(["risk", "amount"], ascending=False)
        rows = rows.assign(via=[next((v for v in x.split(", ") if v in known), "") for x in rows.via])    # через кого связан
        rows = rows[rows.via != ""].head(limit)                     # рисуем только соседей тех счетов, что есть на картинке
        found = list(rows.itertuples())
        if not found:
            break
        middle = {c["id"]: c["x"] for c in chips} | {a: s[0] for a, s in spot.items()}
        found.sort(key=lambda n: middle[n.via])                     # поближе к своему счёту
        left = width / 2 - (min(row, len(found)) * (CHIP + 14) - 14) / 2
        titles.append({"x": left, "y": y - 14, "text": f"Другие соседи счёта {who}" if step == 1 else "Их соседи, ещё на шаг дальше"})
        for k, n in enumerate(found):
            sent, got = D.pair.get((n.account, n.via), []), D.pair.get((n.via, n.account), [])            # только эта пара: сосед бывает связан через несколько счетов
            ways = [f"{a} → {b}: {risk.plural(len(L), 'перевод', 'перевода', 'переводов')}, всего {risk.tenge(D.amt[L].sum())}"
                    for a, b, L in ((n.account, n.via, sent), (n.via, n.account, got)) if L]
            text = "в обе стороны" if sent and got else f"прислал {risk.tenge(D.amt[sent].sum())}" if sent else f"получил {risk.tenge(D.amt[got].sum())}"
            chips.append({"id": n.account, "via": n.via, "x": left + k % row * (CHIP + 14), "y": y + k // row * 66, "w": CHIP, "h": 50, "text": 29,
                          "lines": [text], "sent": bool(sent), "got": bool(got), "ways": ways})
        known |= {n.account for n in found}
        y += ((len(found) - 1) // row + 1) * 66 + 62

    # ---------- подписи ----------
    note = f"{risk.plural(len(money), 'перевод', 'перевода', 'переводов')}, {risk.plural(len(spot), 'счёт', 'счёта', 'счетов')}. Деньги идут слева направо{' и возвращаются' if any('back' in f for f in flows) else ''}."
    if chips:
        note += f" Внизу другие соседи счёта {who}" + (f": показаны {len(chips)} из {len(near)}, сначала рискованные." if len(chips) < len(near) else ".")
    elif account and steps:
        note += f" Других соседей у счёта {who} на таком расстоянии нет."
    legend = [["высокий", "Высокий риск"], ["средний", "Средний"], ["низкий", "Низкий"], ["", "Толщина ленты: сумма. Цифра: порядок по времени"],
              ["", ("" if case else "Суммы следа это оценка сверху. ") + "Граф показывает, что проверить, и не доказывает вину"]]
    if any(info.role[c["id"]] == VICTIM for c in nodes + chips):
        legend.insert(3, ["щит", "Возможно пострадавший"])
    boxes = [(c["x"], c["y"], c["x"] + c["w"], c["y"] + c["h"]) for c in nodes + chips]
    boxes += [(x - 24, y - 24, x + 24, y + 24) for f in flows for x, y in f["path"][1:-1]]
    x0, y0, x1, y1 = min(b[0] for b in boxes) - 28, min(b[1] for b in boxes) - 28, max(b[2] for b in boxes) + 28, max(b[3] for b in boxes) + 28
    used = [*spot, *(c["id"] for c in chips)]
    if past:
        past = [{"accounts": {a: {"risk": s, "level": l, "role": r, "reasons": w.split("; "), "lines": was[a][k]} for a, (s, l, r, w) in x["accounts"].items()},
                 "ops": {D.id[i]: [s, w.split("; ")] for i, (s, w) in x["ops"].items()}} for k, x in enumerate(past)]
    return {"past": past, "rescue": rescue and rescue_words(D, order, rescue), "title": title or f"{'Дело с операцией' if case else 'След денег операции'} {D.id[start]}", "note": note, "legend": legend, "shield": [VICTIM, SHIELD],
            "accounts": {a: {"risk": int(info.risk_score[a]), "level": info.level[a], "role": info.role[a], "reasons": info.reasons[a].split("; ")} for a in used},
            "nodes": nodes, "flows": flows, "near": chips, "titles": titles, "chosen": account, "center": D.src[start], "box": [x0, y0, x1 - x0, y1 - y0]}


def rescue_words(D, ids, w):
    """Окно спасения словами: три или четыре надписи над графом для всего дела и три для каждого шага. Считает его rescue.window()."""
    n = len(ids)
    time = lambda i: f"{D.df.timestamp[i]:%d.%m %H:%M}"
    if w["start"] is None:
        whole = [["Окно спасения", "Его не было", "Высокий риск виден только по всему файлу, пока деньги шли, тревоги не было"]]
    else:
        first = w["start"]
        whole = [["Окно спасения", risk.duration(w["minutes"] / 60), f"От первой тревоги {time(ids[first])} до последнего счёта {time(ids[w['closed']])}"],
                 ["Первая тревога", f"На переводе {first + 1} из {n}", f"Риск {w['known'][first][0]}: {w['known'][first][1]}"]]
        if w["sure"] != first:                                  # первая тревога бывает только о крупной сумме, схему видно позже
            whole.append(["Схему видно", "Только по всему файлу", "Пока деньги шли, система видела крупную сумму, но не схему"] if w["sure"] is None else
                         ["Схему видно", f"За {risk.duration(w['sure_minutes'] / 60)} до конца", f"С перевода {w['sure'] + 1} из {n}. До него тревога только о необычном переводе"])
    end = "Деньги вернулись на первый счёт" if w["back"] else "Последний перевод через банкомат: возможно, деньги уже сняли" if w["atm"] else "Дальше по файлу этих денег не видно"
    whole.append(["Чем кончилось", f"{risk.tenge(w['arrived'])} на {w['end']}", end])
    steps = []
    for k, (places, total) in enumerate(w["places"]):
        score, why = w["known"][k]
        if k >= w["closed"]:
            place = ["Где деньги", f"{risk.tenge(w['arrived'])} на {w['end']}", end]
        elif not places:                                        # первая часть денег уже дошла, а переводы ещё идут
            place = ["Где деньги", f"Уже на {w['end']}", "Всё, что прошло к этой минуте, дошло до последнего счёта"]
        else:
            rest = ", ".join(f"{risk.tenge(m)} на {a}" for a, m in places[1:4]) + (" и другие" if len(places) > 4 else "")
            place = ["Где деньги", f"До {risk.tenge(places[0][1])} на {places[0][0]}", f"Ещё {rest}" if rest else "Сумма по переводам, остаток на счёте в файле не указан"]
        known = ["Что знала система", f"Риск {score}" if score >= 70 else f"Тревоги нет, риск {score}", why[:1].upper() + why[1:]]
        steps.append([place, known])
    return {"start": w["start"], "closed": w["closed"], "whole": whole, "steps": steps}


@lru_cache
def template(name):
    """Страница из assets вместе со шрифтом: работает без интернета и открывается отдельным файлом."""
    config = (FOLDER / ".streamlit" / "config.toml").read_text(encoding="utf-8")
    fonts = ""
    for part in config.split("[[theme.fontFaces]]")[1:]:            # список файлов шрифта один на всё приложение
        face = {k: v.strip('"') for k, v in (line.split(" = ", 1) for line in part.strip().splitlines() if " = " in line)}
        data = base64.b64encode((FOLDER / "static" / "fonts" / face["url"].rsplit("/", 1)[1]).read_bytes()).decode()
        fonts += (f"@font-face {{font-family: '{face['family']}'; font-weight: {face['weight']}; unicode-range: {face['unicodeRange']}; "
                  f"src: url(data:font/woff2;base64,{data}) format('woff2')}}\n")
    return (FOLDER / "assets" / name).read_text(encoding="utf-8").replace("/*FONTS*/", fonts)


def page(name, picture):
    """HTML страницы с данными. Номера счетов приходят из чужого файла, поэтому знак < внутри данных экранируем."""
    return template(name).replace("/*SCENE*/null", json.dumps(picture, ensure_ascii=False).replace("<", "\\u003c"))


def render(picture):
    return page("flow.html", picture)


def height(picture, width=1240):
    """Высота окна, в которой надписи графа остаются читаемыми."""
    _, _, w, h = picture["box"]
    clock = 82 if len(picture["flows"]) > 1 else 0                  # шкала времени под графом
    clock += 104 if picture["rescue"] else 0                        # окно спасения над графом
    return round(clock + max(300, min(1100, 150 + h * max(0.66, min(1.12, width / w)))))


def draw(D, tx, accounts, start, path="graph.html", **options):
    """Рисует граф и возвращает HTML. Параметры те же, что у scene()."""
    html = render(scene(D, tx, accounts, start, **options))
    if path:
        with open(path, "w", encoding="utf-8") as f:
            f.write(html)
    return html


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit("Пример: python graph.py transactions.csv T000433")
    sys.stdout.reconfigure(errors="replace")                        # в Windows-1251 нет знака ₸: вывод в файл иначе падает
    try:
        df = risk.load(sys.argv[1])
        tx, accounts, cases = risk.analyze(df)
        D = risk.Data(df)                                           # порядок строк тот же, что в tx
        case = None
        if sys.argv[2].isdigit():
            if not 1 <= int(sys.argv[2]) <= len(cases):
                raise ValueError(f"Дел всего {len(cases)}")
            case = cases.transactions[int(sys.argv[2]) - 1]
        start = find(D, tx, case.split()[0] if case else sys.argv[2])
    except ValueError as e:
        sys.exit(f"Ошибка: {e}")
    account = sys.argv[2] if not case and sys.argv[2] in D.out.keys() | D.inn.keys() else None
    draw(D, tx, accounts, start, case=case, account=account)
    print("Граф: graph.html")
    if case:
        sys.exit()
    ahead, rest = trace(D, start)
    for i, (step, m) in ahead.items():
        print(f"шаг {step}  {D.df.timestamp[i]:%d.%m %H:%M}  {D.id[i]}  {D.src[i]} -> {D.dst[i]}  {risk.tenge(m)}")
    print("Осело:", ", ".join(f"{a} {risk.tenge(m)}" for a, m in sorted(rest.items(), key=lambda x: -x[1])))
    print(f"\nСоседи счёта {account or D.dst[start]}:")
    print(neighbors(D, account or D.dst[start], 1).to_string(index=False))
