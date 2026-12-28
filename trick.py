"""TRACE Lite: «Обмани нас». Человек играет за мошенника, а мы честно показываем, поймала ли его система.

Запуск:  python trick.py transactions.csv    # все положения ползунков: сколько поймано и где систему обошли
Вымышленные переводы добавляются в копию демо-файла, и копия проходит через тот же risk.analyze(). Своих правил здесь нет.
Что помогло обойти систему, узнаём у неё самой: меняем одну настройку и смотрим, появится ли схема.
"""
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from itertools import combinations, product

import numpy as np
import pandas as pd

import risk

CHAIN, PARTS = "По цепочке", "Частями"
WAYS = [CHAIN, PARTS]
AMOUNTS = [5_000, 8_000, 15_000, 30_000, 60_000, 150_000, 500_000]
PAUSES = [0.2, 1, 3, 6, 10, 13, 20, 30]                         # часов
MIDDLES = [1, 2, 3, 4, 5]
EXAMPLES = {"Быстро переслать": (CHAIN, 60_000, 0.2, 3), "Подождать 30 часов": (CHAIN, 30_000, 30, 3), "Мелкие суммы": (CHAIN, 8_000, 3, 3)}
PLAIN = {"amount": 60_000, "pause": 0.2, "middles": 3}          # с чем сравниваем, когда ищем, что помогло обойти систему
CLIENT, OWN = "Клиент", "Ваш счёт"
FEE, AGE = 0.03, 20                                             # посредник оставляет себе 3%, счета посредников новые: 20 дней


def stage(df):
    """Копия файла для игры: спокойный счёт с обычными суммами становится клиентом. Выбор всегда один и тот же.
    Посредники и счёт мошенника новые: чужие переводы файла не создадут схему случайно."""
    D, (_, accounts, _) = risk.Data(df), risk.analyze(df)
    calm = [a for a, l in zip(accounts.account, accounts.level) if l == "низкий" and a not in D.shops and len(D.out.get(a, [])) >= 5]
    calm.sort(key=lambda a: (abs(np.log(np.median(D.amt[D.out[a]]) / D.median)), a))        # чьи суммы ближе всего к обычным по файлу
    if not calm:
        raise ValueError("В файле нет спокойного счёта для игры")
    df = df.copy()
    for c in ("sender_account", "receiver_account"):
        df[c] = df[c].replace({calm[0]: CLIENT})
    return df


def transfers(df, way, amount, pause, middles):
    """Переводы игрока. Первый уходит в середине файла, днём."""
    start = df.timestamp.min().normalize() + (df.timestamp.max() - df.timestamp.min()).floor("D") / 2
    start, mids = start.normalize() + pd.Timedelta(hours=13, minutes=7), [f"Посредник {k + 1}" for k in range(middles)]
    at = lambda hours: start + pd.Timedelta(hours=hours)
    if way == CHAIN:
        path = [CLIENT, *mids, OWN]
        rows = [(at(pause * k), a, b, amount * (1 - FEE) ** k) for k, (a, b) in enumerate(zip(path, path[1:]))]
    else:                                                       # клиент сам шлёт части с шагом 5 минут, каждый посредник ждёт и пересылает
        rows = [(at(k / 12), CLIENT, m, amount / middles) for k, m in enumerate(mids)]
        rows += [(at(k / 12 + pause), m, OWN, amount / middles * (1 - FEE)) for k, m in enumerate(mids)]
    city = df[df.sender_account == CLIENT].city.mode().iloc[0]
    age = int(df[df.sender_account == CLIENT].sender_account_age_days.max())
    return pd.DataFrame([(f"ИГРА-{k}", t, a, b, float(round(x)), "mobile", city, age if a == CLIENT else AGE)
                         for k, (t, a, b, x) in enumerate(sorted(rows, key=lambda r: r[0]), 1)], columns=risk.COLUMNS)


def send(df, way, amount, pause, middles):
    """Прогнать переводы игрока через систему. Возвращает (D, операции, счета, номера операций игрока, найденная схема или "")."""
    mine = transfers(df, way, amount, pause, middles)
    both = pd.concat([df, mine], ignore_index=True)
    D, (tx, accounts, cases) = risk.Data(both), risk.analyze(both)
    ids = set(mine.transaction_id)
    seen = [(len(ids & set(c.transactions.split())), c.case) for c in cases.itertuples() if c.case != "Необычная сумма"]
    most, name = max(seen, key=lambda x: x[0], default=(0, ""))
    return D, tx, accounts, list(mine.transaction_id), name if most > len(ids) / 2 else ""


def helped(df, way, amount, pause, middles):
    """Какие настройки помогли спрятать схему: по одной, а если одной мало, по две и по три сразу."""
    now = {"amount": amount, "pause": pause, "middles": middles}
    odd = [k for k in PLAIN if now[k] != PLAIN[k]]
    for size in range(1, len(odd) + 1):
        found = [keys for keys in combinations(odd, size) if send(df, way, **{**now, **{k: PLAIN[k] for k in keys}})[4]]
        if found:
            return found
    return []


def play(df, way, amount, pause, middles):
    """Один ход игры. verdict: «схема» (видна схема), «признак» (тревога есть, схемы не видно), «обошли» (высокого риска нет)."""
    D, tx, accounts, ids, scheme = send(df, way, amount, pause, middles)
    mine = tx[tx.transaction_id.isin(ids)].sort_values("timestamp", kind="stable")
    top = int(mine.risk_score.max())
    verdict = "обошли" if top < 70 else "схема" if scheme else "признак"
    return {"D": D, "tx": tx, "accounts": accounts, "ids": ids, "mine": mine, "scheme": scheme, "top": top, "verdict": verdict,
            "helped": [] if scheme else helped(df, way, amount, pause, middles)}


def outcome(df, move):
    """Чем кончился ход, для таблицы всех положений. То же, что verdict в play(), но без поиска, что помогло: так в несколько раз быстрее."""
    _, tx, _, ids, scheme = send(df, *move)
    return "обошли" if tx[tx.transaction_id.isin(ids)].risk_score.max() < 70 else "схема" if scheme else "признак"


WORDS = {"amount": ("сумма", risk.tenge), "pause": ("пауза", lambda x: wait(x)), "middles": ("посредников", str)}
FEW = "Мало посредников: получить деньги и отправить их дальше может и честный человек."
WHY = {CHAIN: {"amount": "Мелкие суммы: обычные люди шлют их каждый день, поэтому ловим только быструю цепочку, с паузами до 2 часов.",
               "pause": "Длинная пауза: связь ищем 12–24 часа, у мелких сумм 2 часа. Потом пересылку трудно отличить от обычной траты.", "middles": FEW},
       PARTS: {"amount": "Мелкие части: такие переводы люди шлют каждый день, поэтому связываем их осторожнее, а совсем мелкие в одну схему не собираем.",
               "pause": "Длинная пауза: связь ищем 12–24 часа, потом пересылку трудно отличить от обычной траты.", "middles": FEW}}


def lesson(way, move, found):
    """Объяснение словами: при каких настройках система увидела бы схему и почему правило устроено так."""
    changes = ["; ".join(f"{WORDS[k][0]} {WORDS[k][1](PLAIN[k])} вместо {WORDS[k][1](move[k])}" for k in keys) for keys in found]
    return changes, [WHY[way][k] for k in PLAIN if any(k in keys for keys in found)]


def wait(hours):
    """0.2 -> 12 мин, 13 -> 13 ч."""
    return risk.duration(hours).replace(" 0 мин", "")


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")                        # в Windows-1251 нет знака ₸: вывод в файл иначе падает
    try:
        df = stage(risk.load(sys.argv[1] if len(sys.argv) > 1 else "transactions.csv"))
    except ValueError as e:
        sys.exit(f"Ошибка: {e}")
    moves = list(product(WAYS, AMOUNTS, PAUSES, MIDDLES))
    with ProcessPoolExecutor(4) as pool:                            # ходы не зависят друг от друга, четыре процесса быстрее одного
        ends = dict(zip(moves, pool.map(partial(outcome, df), moves, chunksize=20)))
    for way in WAYS:
        count = Counter(end for move, end in ends.items() if move[0] == way)
        passed = Counter(move[1] for move, end in ends.items() if move[0] == way and end == "обошли")
        every = sum(count.values())
        print(f"{way}: положений {every}, видна схема {count['схема']}, тревога без схемы {count['признак']}, обошли {count['обошли']}")
        print("  обошли по суммам: " + ", ".join(f"{risk.tenge(a)}: {passed[a]} из {every // len(AMOUNTS)}" for a in AMOUNTS))
