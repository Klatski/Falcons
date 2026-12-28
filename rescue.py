"""TRACE Lite: «Окно спасения». Что система знала в каждую минуту и сколько денег ещё не дошло до последнего счёта.

Запуск:  python rescue.py transactions.csv
Риск здесь не считаем. Для каждого перевода дела заново вызываем risk.analyze(), но даём ему только те переводы,
которые к этой минуте уже прошли. Поэтому на шкале времени нет подсказок из будущего.

Остатков на счетах в файле нет, поэтому все суммы здесь это оценка сверху: сколько пришло по переводам дела и ещё не ушло дальше.
"""
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import partial

import risk

HIGH = 70                                                       # граница высокого риска, та же, что в risk.level()
MOVING = ("Цепочка посредников", "Веер и сбор")                 # деньги идут через посредников к последнему счёту: для них считаем цену минуты
WINDOW = {*MOVING, "Сбор и вывод", "Круг"}                      # схемы, где видно, куда деньги пришли в конце
LIVE_BUDGET = 700_000                                           # для проверки «каждый перевод сразу»: демо-файл это 500 тысяч строк, меньше минуты
SIGNS = ("цепочка: ", "круг: ", "веер и сбор: ", "транзит через ")  # так risk.py начинает причину, когда видит движение денег
CROWD = ("перевели на", "за короткое время на")                 # и когда видит сбор на один счёт
BUDGET = 60_000                                                 # сколько строк успеваем пересчитать примерно за 4 секунды
MARKS = (5, 10, 15, 30, 45, 60, 90, 120, 180, 240, 360, 720, 1440, 2880)


def affordable(ids):
    """Хватит ли времени на пересчёт: на большом файле перемотку не показываем, чтобы страница не зависла."""
    return sum(i + 1 for i in ids) <= BUDGET


def past(D, i, ids):
    """Что система знала сразу после перевода i: оценки переводов дела, которые уже прошли, и счетов дела."""
    tx, accounts, _ = risk.analyze(D.df.iloc[:i + 1])
    info, own = accounts.set_index("account"), {a for k in ids for a in (D.src[k], D.dst[k])}
    return {"ops": {k: (int(tx.risk_score[k]), tx.reasons[k]) for k in ids if k <= i},
            "accounts": {a: (int(info.risk_score[a]), info.level[a], info.role[a], info.reasons[a]) for a in sorted(own) if a in info.index}}


def replay(D, ids):
    """Перемотка дела: то, что система знала после каждого его перевода. None, если файл для этого слишком большой."""
    ids = sorted(ids)
    return [past(D, i, ids) for i in ids] if affordable(ids) else None


def route(D, ids):
    """Где лежали деньги дела после каждого перевода. Возвращает (последние счета, номер шага, на котором окно закрылось, шаги).
    Шаг: ([(счёт, сумма), …] по убыванию, сколько денег ещё не дошло до последнего счёта)."""
    ids = sorted(ids)
    ends = {D.dst[i] for i in ids} - {D.src[i] for i in ids} or {D.dst[ids[-1]]}       # в круге деньги возвращаются на первый счёт
    closed = max(k for k, i in enumerate(ids) if D.dst[i] in ends)
    held, steps = defaultdict(float), []
    for i in ids:
        if D.src[i] in held:
            held[D.src[i]] = max(0.0, held[D.src[i]] - D.amt[i])
        held[D.dst[i]] += D.amt[i]
        way = sorted(((a, m) for a, m in held.items() if a not in ends and m > 0), key=lambda x: -x[1])
        steps.append((way, sum(m for _, m in way)))
    return ends, closed, steps


def alarm(steps):
    """Номер шага, на котором хотя бы один перевод дела впервые получил высокий риск. None, если это видно только по всему файлу."""
    return next((k for k, x in enumerate(steps) if max(s for s, _ in x["ops"].values()) >= HIGH), None)


def scheme(steps):
    """Номер шага, на котором система впервые увидела схему, а не просто крупную сумму. None, если это видно только по всему файлу."""
    sign = lambda why: any(x.startswith(SIGNS) or any(w in x for w in CROWD) for x in why.split("; "))
    return next((k for k, x in enumerate(steps) if any(s >= HIGH and sign(why) for s, why in x["ops"].values())), None)


def atm(D, i):
    """Перевод i через банкомат: деньги, возможно, уже сняли."""
    return str(D.df.channel[i]).lower() == "atm"


def first(D, cases):
    """Дела для блока «Проверить первыми»: деньги, возможно, ещё на последнем счёте.
    Для этого с него после прихода ничего не ушло, а последний перевод на него был не через банкомат. Смотрим только схемы из WINDOW.
    Возвращает [{"number", "amount", "accounts", "last", "ago"}, …]. number: место в списке дел, last: номер последнего перевода,
    ago: сколько часов прошло от него до конца файла. Сверху свежие: посредники держат деньги недолго. В пределах одних суток сверху большие суммы."""
    row, found = {x: i for i, x in enumerate(D.id)}, []
    for number, (kind, transactions) in enumerate(zip(cases.case, cases.transactions), 1):
        if kind not in WINDOW:
            continue
        ids = sorted(row[x] for x in transactions.split())
        came = {a: [i for i in ids if D.dst[i] == a] for a in route(D, ids)[0]}
        stay = {a: way for a, way in came.items() if max(D.out.get(a, [-1])) < way[0] and not atm(D, way[-1])}
        if stay:
            last = max(way[-1] for way in stay.values())
            found.append({"number": number, "amount": float(sum(D.amt[i] for way in stay.values() for i in way)),
                          "accounts": sorted(stay), "last": last, "ago": float(D.t[-1] - D.t[last])})
    return sorted(found, key=lambda x: (x["ago"] // 24, -x["amount"]))


def window(D, kind, ids, steps):
    """Окно спасения одного дела: от первой тревоги до перевода на последний счёт. None, если у схемы нет такого пути."""
    if kind not in WINDOW or not steps:
        return None
    ids = sorted(ids)
    ends, closed, places = route(D, ids)
    start, sure, last = alarm(steps), scheme(steps), ids[closed]
    left = lambda k: None if k is None else max(0.0, (D.t[last] - D.t[ids[k]]) * 60)     # минут до перевода на последний счёт
    known = []
    for x in steps:                                             # самый рискованный перевод к этой минуте, при равенстве последний
        k = max(x["ops"], key=lambda k: (x["ops"][k][0], k))
        known.append((x["ops"][k][0], x["ops"][k][1].split("; ")[0]))
    return {"start": start, "closed": closed, "end": D.dst[last], "arrived": sum(D.amt[i] for i in ids if D.dst[i] in ends),
            "minutes": left(start), "sure": sure, "sure_minutes": left(sure),
            "atm": atm(D, last), "back": kind == "Круг",
            "places": [([(a, m) for a, m in way if m >= 0.1 * total], total) for way, total in places], "known": known}


def price(D, cases):
    """Цена минуты: какая доля денег ещё не дошла до последнего счёта через столько минут после первой тревоги.
    Берём цепочки и веера. Возвращает {"total", "cases", "all", "marks": [(минуты, доля), …]} или None, если таких дел нет."""
    row = {x: i for i, x in enumerate(D.id)}
    found = [sorted(row[x] for x in c.transactions.split()) for c in cases.itertuples() if c.case in MOVING]
    done, left = [], BUDGET
    for ids in found:
        _, closed, places = route(D, ids)
        begin = None
        for i in ids:                                           # обычно хватает первого же перевода
            left -= i + 1
            if left < 0:
                break
            if max(s for s, _ in past(D, i, ids)["ops"].values()) >= HIGH:
                begin = D.t[i]
                break
        if left < 0:
            break
        done.append((begin, [D.t[i] for i in ids], closed, [m for _, m in places]))
    if not done:
        return None
    total = sum(max(way) for *_, way in done)

    def share(minutes):
        rest = 0.0
        for begin, times, closed, way in done:
            if begin is not None:                               # тревоги вовремя не было: спасать нечего
                k = max(k for k, t in enumerate(times) if t <= begin + minutes / 60 + 1e-9)
                rest += way[k] if k < closed else 0.0
        return rest / total

    marks = []
    for m in MARKS:
        s = share(m)
        if marks and abs(marks[-1][1] - s) < 0.005:             # одинаковые подряд: оставляем самую позднюю минуту
            marks.pop()
        marks.append((m, s))
        if s < 0.005:
            break
    return {"total": total, "cases": len(done), "all": len(found), "marks": marks[-6:]}


def at_once(D, i):
    """Есть ли тревога на переводе i, если следующих переводов ещё не было."""
    return int(risk.analyze(D.df.iloc[:i + 1])[0].risk_score[i]) >= HIGH


def live(D, tx, progress=None, run=map):
    """Цена быстрой тревоги: проверяем каждый перевод сразу, как в настоящем банке, и смотрим, какие тревоги потом сняты.
    tx: оценки по всему файлу. Разметки в файле нет, поэтому «лишняя» значит, что её сняла сама система, когда увидела остальные переводы.
    run: чем обходить переводы, обычный map или map из нескольких процессов. Возвращает {"alarms", "extra", "payout", "late"} или None, если файл слишком большой."""
    if D.n * (D.n + 1) / 2 > LIVE_BUDGET:
        return None
    now = []
    for i, high in enumerate(run(partial(at_once, D), range(D.n))):
        now.append(high)
        if progress and i % 20 == 0:
            progress((i + 1) / D.n)
    whole = (tx.risk_score >= HIGH).tolist()
    extra = [i for i in range(D.n) if now[i] and not whole[i]]
    return {"alarms": sum(now), "extra": len(extra), "payout": sum(i in D.payout for i in extra), "late": sum(b and not a for a, b in zip(now, whole))}


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")                        # в Windows-1251 нет знака ₸: вывод в файл иначе падает
    try:
        df = risk.load(sys.argv[1] if len(sys.argv) > 1 else "transactions.csv")
    except ValueError as e:
        sys.exit(f"Ошибка: {e}")
    D, (tx, _, cases) = risk.Data(df), risk.analyze(df)
    row = {x: i for i, x in enumerate(D.id)}
    for n, c in enumerate(cases.itertuples(), 1):
        ids = [row[x] for x in c.transactions.split()]
        w = window(D, c.case, ids, replay(D, ids)) if c.case in WINDOW else None
        if w:
            when = "тревоги вовремя не было" if w["start"] is None else f"тревога на переводе {w['start'] + 1} из {len(ids)}, окно {risk.duration(w['minutes'] / 60)}"
            when += ", схему видно только по всему файлу" if w["sure"] is None else f", схему видно с перевода {w['sure'] + 1}, до конца {risk.duration(w['sure_minutes'] / 60)}"
            print(f"Дело {n}. {c.case}: {when}, последний счёт {w['end']}{', банкомат' if w['atm'] else ''}")
    p = price(D, cases)
    if p:
        print(f"Цена минуты: {p['cases']} дел из {p['all']}, всего {risk.tenge(p['total'])}")
        for m, s in p["marks"]:
            print(f"  через {risk.duration(m / 60)} ещё не дошло до последнего счёта {s:.0%}")
    with ProcessPoolExecutor(4) as pool:                        # переводы проверяются независимо, четыре процесса быстрее одного
        x = live(D, tx, run=partial(pool.map, chunksize=25))
    print("Каждый перевод сразу: файл слишком большой для этой проверки" if x is None else
          f"Каждый перевод сразу: тревог {x['alarms']}, потом система сняла {x['extra']} (зарплата {x['payout']}), поздно заметила {x['late']}")
