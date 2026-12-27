"""TRACE Lite: след денег и соседи счёта.

Запуск:  python graph.py transactions.csv T000433     след одной операции
         python graph.py transactions.csv ACC0126     самая рискованная операция счёта
         python graph.py transactions.csv 1           дело целиком, номер строки в cases.csv
Создаёт graph.html. В интерфейсе вызывайте draw() с path=None.

Цепочка и соседи это разные вопросы:
  trace()      куда ушли ИМЕННО ЭТИ деньги и откуда пришли (важны время и сумма)
  neighbors()  с кем счёт вообще связан (время не важно)
"""
import re
import sys
from collections import Counter, defaultdict
from html import escape

import pandas as pd

import risk

COLORS = {"высокий": "#c8372d", "средний": "#d98e04", "низкий": "#7d8ea3"}
DARK, GRAY = "#1f3a5f", "#b8c1cc"                                   # выбранное, соседи
LONG = 6                                                            # столбик длиннее рисуем плотнее, иначе всё мелкое

STYLE = """<style>
body {margin: 0; height: 100vh; display: flex; flex-direction: column; background: white}
.card {flex: 1; min-height: 0}
#mynetwork {box-sizing: border-box}
.vis-button {filter: grayscale(1)}
div.vis-tooltip {font: 13px sans-serif !important; white-space: pre-line !important; max-width: 420px}
center, .vis-up, .vis-down, .vis-left, .vis-right {display: none !important}
</style>"""                                                         # граф занимает всё окно под подписью, из кнопок только масштаб
SCRIPT = """<script>
const show = () => network.fit();                                   // с учётом подписей: их размер известен только после первой отрисовки
network.once("afterDrawing", show); [100, 500].forEach(ms => setTimeout(show, ms));
window.addEventListener("resize", () => setTimeout(show, 100));
for (const [name, k] of [["zoomIn", 1.3], ["zoomOut", 1 / 1.3]])    // обычный щелчок тоже меняет масштаб, а не только удержание
  document.querySelector(".vis-" + name).addEventListener("click", () => network.moveTo({scale: k * network.getScale(), animation: {duration: 200}}));
</script>"""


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


def positions(D, ids):
    """Слева источник, справа конец: деньги на картинке идут слева направо, назад возвращается только круг."""
    level = {}
    for i in sorted(ids):
        a, b = D.src[i], D.dst[i]
        if a not in level:
            level[a] = level[b] - 1 if b in level else 0
        level.setdefault(b, level[a] + 1)
    columns = defaultdict(list)
    for a, x in level.items():
        columns[x].append(a)
    wide = 480 if max(map(len, columns.values())) > LONG else 330
    return {a: (x * wide, (k - (len(L) - 1) / 2) * (72 if len(L) > LONG else 150)) for x, L in columns.items() for k, a in enumerate(L)}


def draw(D, tx, accounts, start, path="graph.html", window=48, case=None, account=None, steps=1):
    """След операции назад и вперёд плюс соседи счёта серым пунктиром. Возвращает HTML.

    case: номера операций через пробел из cases.csv. Тогда рисуем всё дело, а не след одной операции.
    account: выбранный счёт, он есть в следе или в деле. Обводим его и показываем его соседей на steps шагов (0, 1 или 2).
    Без account соседей показываем у получателя операции, а в деле не показываем совсем."""
    from pyvis.network import Network
    ahead, rest = trace(D, start, True, window)
    back, _ = trace(D, start, False, window)
    money = {i: m for part in (back, ahead) for i, (_, m) in part.items()}
    if case:
        ids = [D.id.index(x) for x in case.split()]
        money, rest = {i: D.amt[i] for i in ids}, {}
    info = accounts.set_index("account")
    net = Network(height="100%", width="100%", directed=True, cdn_resources="in_line")
    net.set_options('{"physics": {"enabled": false}, "interaction": {"zoomView": false, "navigationButtons": true, "hover": true}}')

    def node(a, x, y, main=True, tight=False):
        r = info.loc[a]
        role = "\n" + r.role if main and r.role != "обычный" else ""
        text = f"{a}, риск {r.risk_score}{role}" if tight else f"{a}\nриск {r.risk_score}" + role.replace(", ", ",\n")
        if main and a in rest:
            text += f"\nосело до {risk.tenge(rest[a])}"
        color = {"background": COLORS[r.level], "border": DARK if a == account else COLORS[r.level]}
        net.add_node(a, label=text, x=x, y=y, shape="dot", size=14 if tight else 24 if main else 10, borderWidth=6 if a == account else 1,
                     color=color | {"hover": color, "highlight": color},     # при наведении и щелчке цвет риска не меняется
                     title=f"{a}: риск {r.risk_score}, {r.level}\n{r.role}\n{r.reasons}", font={"size": 13 if tight else 15 if main else 11, "background": "white"})

    place = positions(D, money)
    column = Counter(x for x, _ in place.values())
    for a, (x, y) in place.items():
        node(a, x, y, tight=column[x] > LONG)
    pairs, used, loop = Counter((D.src[i], D.dst[i]) for i in money), Counter(), False
    for k, i in enumerate(sorted(money), 1):
        a, b = D.src[i], D.dst[i]
        part = f" из {risk.tenge(D.amt[i])}" if money[i] < 0.99 * D.amt[i] else ""
        when, total = f"{k}. {D.df.timestamp[i]:%d.%m %H:%M}", f"{risk.tenge(money[i])}{part}"
        label, align, bend = f"{when}{', ' if column[place[a][0]] > LONG else chr(10)}{total}", "top", 0.12
        if pairs[a, b] > 1:                                         # несколько переводов одному счёту: каждый своей дугой
            label, bend = f"{when}, {total}", 0.2 * used[a, b] - 0.2
            used[a, b] += 1
        elif place[b][0] <= place[a][0]:                            # деньги вернулись: дуга под подписями счетов
            align, bend, loop = "horizontal", 300 / max(330, place[a][0] - place[b][0]), True
        net.add_edge(a, b, label=label, title=f"{D.id[i]}: риск {tx.risk_score[i]}\n{tx.reasons[i]}", width=5 if i == start else 3,
                     color=DARK if i == start else "#5b7ba3", font={"size": 12, "align": align, "vadjust": 0 if align == "horizontal" else -12, "background": "none" if pairs[a, b] > 1 else "white"},
                     smooth={"type": "curvedCW" if bend >= 0 else "curvedCCW", "roundness": abs(bend)})

    who, shown = account or D.dst[start], 0                         # чьих соседей показываем
    near = neighbors(D, who, steps if account or not case else 0)   # в деле без выбранного счёта соседи только мешают
    near = near[~near.account.isin(place)].assign(risk=lambda t: t.account.map(info.risk_score))
    y = max(y for _, y in place.values()) + (250 if loop else 190)
    for step, limit in ((1, 12), (2, 24)):
        rows = near[near.step == step].sort_values(["risk", "amount"], ascending=False)
        rows["via"] = [next((v for v in x.split(", ") if v in place), "") for x in rows.via]     # через кого связан
        rows = rows[rows.via != ""].head(limit)                     # рисуем только соседей тех счетов, что есть на картинке
        rows = rows.iloc[sorted(range(len(rows)), key=lambda k: place[rows.via.iloc[k]][0])]     # поближе к своему счёту
        shown += len(rows)
        middle = sum(place[v][0] for v in rows.via) / max(1, len(rows))
        for k, n in enumerate(rows.itertuples()):
            place[n.account] = (middle + (k - (len(rows) - 1) / 2) * (105 if step == 1 else 75), y + 45 * (k % (2 if step == 1 else 3)))
            node(n.account, *place[n.account], main=False)
            ways = [(a, b, D.pair[a, b]) for a, b in ((n.via, n.account), (n.account, n.via)) if (a, b) in D.pair]     # только эта пара: сосед бывает связан через несколько счетов
            net.add_edge(*ways[0][:2], dashes=True, width=1, color=GRAY, arrows="to, from" if len(ways) > 1 else "to",
                         title="\n".join(f"{a} → {b}: {risk.plural(len(ids), 'перевод', 'перевода', 'переводов')}, всего {risk.tenge(D.amt[ids].sum())}" for a, b, ids in ways))
        y += 190 if len(rows) else 0

    if shown:
        gray = f"Серый пунктир: другие соседи счёта {escape(who)}" + (f", показаны {shown} из {len(near)}, сначала рискованные. " if shown < len(near) else ". ")
    else:
        gray = f"Других соседей у счёта {escape(who)} на таком расстоянии нет. " if account and steps else ""
    head = (f"<div style='font:15px sans-serif;padding:10px 14px'><b>{'Дело с операцией' if case else 'След операции'} {escape(D.id[start])}</b>: {risk.plural(len(money), 'перевод', 'перевода', 'переводов')}. "
            f"Цифра на стрелке это порядок по времени. {gray}<br>"
            f"Риск: <b style='color:{COLORS['высокий']}'>высокий</b>, <b style='color:{COLORS['средний']}'>средний</b>, "
            f"<b style='color:{COLORS['низкий']}'>низкий</b>. {'' if case else 'Суммы следа это оценка сверху. '}Граф показывает, что проверить, и не доказывает вину.</div>")
    html = net.generate_html().replace("<body>", "<body>" + head, 1)
    html = re.sub(r'<link\s[^>]*bootstrap[^>]*>|<script\s[^>]*bootstrap[^>]*></script>', "", html)     # граф работает и без интернета
    html = html.replace("</head>", STYLE + "</head>", 1)
    html = html.replace("</body>", SCRIPT + "</body>", 1)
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
