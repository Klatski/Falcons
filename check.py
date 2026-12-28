"""Проверка системы без разметки жюри.

Запуск:  python check.py transactions.csv
1) в копии файла вставляются придуманные схемы и честные ситуации, похожие на них;
2) в другие копии вставляются честные ситуации, на которых система ошибается чаще всего: их видно отдельной таблицей;
3) ещё в одни копии вставляются мелкие суммы: цепочки мошенников, быстрые и медленные, и честная пересылка между знакомыми;
4) время операций перемешивается: всё, что найдено после этого по схемам, случайно.
Ограничение: схемы придумали мы сами, точность на реальном мошенничестве это не доказывает.
"""
import sys

import numpy as np
import pandas as pd

import risk

COPIES, SHUFFLES = 60, 20
FRAUD, HONEST = "схема", "честно"


def inject(df, seed):
    """Копия файла со вставками. Возвращает таблицу с колонками kind и name."""
    r, rows = np.random.default_rng(seed), []
    people = sorted(set(df.sender_account))
    shops = sorted(risk.Data(df).shops) or people[:1]
    start, days = df.timestamp.min().normalize(), max(3, (df.timestamp.max() - df.timestamp.min()).days - 3)
    hours = lambda h: pd.Timedelta(hours=float(h))
    any_time = lambda: start + hours(r.uniform(0, days * 24))
    daytime = lambda: start + pd.Timedelta(days=int(r.integers(0, days))) + hours(r.uniform(9, 20))
    pick = lambda n: [str(x) for x in r.choice(people, n, replace=False)]
    shop = lambda: str(r.choice(shops))
    city = df.city.mode().iloc[0]

    def add(kind, name, t, a, b, amount):
        rows.append((f"X{len(rows):05d}", t, a, b, max(100.0, float(round(amount, -2))), "mobile", city, 300, kind, name))

    def chain(name, pause, closed=False):
        n = int(r.integers(3, 6)); acc = pick(n + 1); t, x = any_time(), r.uniform(20_000, 300_000)
        if closed:
            acc[-1] = acc[0]
        for i in range(n):
            add(FRAUD, name, t, acc[i], acc[i + 1], x)
            t += hours(r.uniform(*pause)); x *= r.uniform(.92, .99) if pause[1] > 12 else r.uniform(.8, .99)

    chain("цепочка, паузы до 6 ч", (.1, 6))
    chain("цепочка, паузы 12-22 ч", (12, 22))
    chain("круг", (.1, 6), closed=True)

    a, z, *mids = pick(6); t = any_time()
    for m in mids:
        x, q = r.uniform(15_000, 60_000), t + hours(r.uniform(0, .5))
        add(FRAUD, "веер и сбор", q, a, m, x)
        add(FRAUD, "веер и сбор", q + hours(r.uniform(.2, 5)), m, z, x * r.uniform(.85, .99))

    a, b, c1, c2, e = pick(5); t, x, part = any_time(), r.uniform(30_000, 300_000), r.uniform(.35, .65)
    add(FRAUD, "дробление внутри цепочки", t, a, b, x)
    t += hours(r.uniform(.2, 6)); x *= r.uniform(.9, .99)
    for c, y in ((c1, x * part), (c2, x * (1 - part))):
        add(FRAUD, "дробление внутри цепочки", t + hours(r.uniform(0, 1)), b, c, y)
        add(FRAUD, "дробление внутри цепочки", t + hours(r.uniform(1.2, 6)), c, e, y * r.uniform(.9, .99))

    b, z, *senders = pick(10); t, total = any_time(), 0
    for a in senders:
        x = r.uniform(10_000, 50_000); total += x
        add(FRAUD, "сбор и вывод", t + hours(r.uniform(0, 20)), a, b, x)
    add(FRAUD, "сбор и вывод", t + hours(22), b, z, total * .95)

    a, *to = pick(7); t = daytime()
    for b in to:
        add(FRAUD, "серия переводов", t + hours(r.uniform(0, .25)), a, b, r.uniform(8_000, 40_000))

    boss = "BOSS1"; staff = pick(11); t = daytime()
    for k, p in enumerate(staff):
        q, x = t + hours(r.uniform(0, .6)), r.uniform(120_000, 350_000)
        add(HONEST, "зарплата", q, boss, p, x)
        if k < 4:
            add(HONEST, "потратил зарплату", q + hours(r.uniform(.3, 20)), p, next(y for y in pick(3) if y not in (p, boss)), x * r.uniform(.4, .98))
    for _ in range(3):
        a, b = pick(2); t, x = daytime(), r.uniform(12_000, 60_000)
        add(HONEST, "получил и заплатил в магазине", t, a, b, x)
        add(HONEST, "получил и заплатил в магазине", t + hours(r.uniform(.2, 20)), b, shop(), x * r.uniform(.8, 1))
    b, *friends = pick(8); t = daytime()
    for a in friends:
        add(HONEST, "друзья скинулись", t + hours(r.uniform(0, 8)), a, b, 5_000)
    add(HONEST, "друзья скинулись", t + hours(9), b, shop(), 35_000)
    a, b = pick(2); t = daytime()
    add(HONEST, "вернули долг", t, a, b, 50_000); add(HONEST, "вернули долг", t + hours(r.uniform(1, 24)), b, a, 50_000)
    add(HONEST, "крупная покупка", daytime(), pick(1)[0], shop(), r.uniform(3e5, 3e6))

    # схемы, которые притворяются честными: люди переводят суммы, кратные 500
    a, *to = pick(13); t = start + pd.Timedelta(days=int(r.integers(0, days))) + hours(3)
    for b in to:
        add(FRAUD, "угон ночью на 12 счетов", t + hours(r.uniform(0, .3)), a, b, round(r.uniform(50_000, 300_000) / 500) * 500)
    for name, acc, lo, hi in (("накопитель, крупные суммы", "DROP1", 50_000, 200_000), ("накопитель, мелкие суммы", "DROP2", 10_000, 40_000)):
        for k, a in enumerate(pick(12)):
            add(FRAUD, name, start + pd.Timedelta(days=k * days // 12) + hours(r.uniform(9, 20)), a, acc, round(r.uniform(lo, hi) / 500) * 500)

    extra = pd.DataFrame(rows, columns=risk.COLUMNS + ["kind", "name"])
    return pd.concat([df.assign(kind="файл", name="файл"), extra], ignore_index=True)


def mistakes(df, seed):
    """Копия файла с четырьмя честными ситуациями, которые система принимает за мошенничество. Это её известные слабые места.
    Они лежат в отдельных копиях, чтобы не менять результаты inject()."""
    r, rows, D = np.random.default_rng(seed), [], risk.Data(df)
    people = sorted(set(df.sender_account))
    start, days = df.timestamp.min().normalize(), max(3, (df.timestamp.max() - df.timestamp.min()).days - 3)
    hours = lambda h: pd.Timedelta(hours=float(h))
    daytime = lambda: start + pd.Timedelta(days=int(r.integers(0, days))) + hours(r.uniform(9, 20))
    pick = lambda n, but=(): [str(x) for x in r.choice([p for p in people if p not in but], n, replace=False)]
    home = df.groupby("sender_account").city.agg(lambda x: x.mode().iloc[0])    # переводим из обычного города, чтобы не вышел «невозможный переезд»
    usual = [a for a in people if len(D.out[a]) >= 5 and not set(D.out[a]) & D.payout] or people    # счета с историей, но не зарплатные
    small = [a for a in usual if np.median(D.amt[D.out[a]]) <= D.median] or usual

    def add(name, t, a, b, amount):
        rows.append((f"Y{len(rows):05d}", t, a, b, float(amount), "mobile", home[a], 300, HONEST, name))

    a = str(r.choice(small))
    add("купил машину у человека", daytime(), a, pick(1, {a})[0], 3_000_000)

    b, seller, *friends = pick(8); t = daytime()
    for a in friends:
        add("6 друзей скинулись продавцу", t + hours(r.uniform(0, 1)), a, b, 10_000)
    add("6 друзей скинулись продавцу", t + hours(3), b, seller, 60_000)

    a, b = pick(2); t = daytime()
    add("получил и отправил родственнику", t, a, b, 50_000)
    add("получил и отправил родственнику", t + hours(2 / 3), b, pick(1, {a, b} | {D.dst[i] for i in D.out[b]})[0], 50_000)    # раньше ему не переводил

    a = str(r.choice(usual)); t = daytime()
    for b in pick(12, {a}):
        add("выплаты 12 сотрудникам", t + hours(r.uniform(0, .75)), a, b, 200_000)

    extra = pd.DataFrame(rows, columns=risk.COLUMNS + ["kind", "name"])
    return pd.concat([df.assign(kind="файл", name="файл"), extra], ignore_index=True)


def small(df, seed):
    """Копия файла с мелкими суммами: быстрая и медленная цепочки мошенников и честная пересылка между знакомыми, четыре раза за файл.
    Тоже отдельно: лишние мелкие переводы сдвинули бы обычную сумму файла."""
    r, rows, people = np.random.default_rng(seed), [], sorted(set(df.sender_account))
    start, days, city = df.timestamp.min().normalize(), max(3, (df.timestamp.max() - df.timestamp.min()).days - 3), df.city.mode().iloc[0]
    hours = lambda a, b: pd.Timedelta(hours=float(r.uniform(a, b)))
    for name, pause in (("мелкая цепочка, паузы до 2 ч", (.1, 2)), ("мелкая цепочка, паузы 2-6 ч", (2, 6))):
        path, t, x = [str(a) for a in r.choice(people, 5, replace=False)], start + hours(0, days * 24), r.uniform(5_000, 9_000)
        for a, b in zip(path, path[1:]):
            rows.append((f"Z{len(rows):05d}", t, a, b, float(round(x, -2)), "mobile", city, 300, FRAUD, name))
            t += hours(*pause); x *= r.uniform(.9, .99)
    home, x = df.groupby("sender_account").city.agg(lambda x: x.mode().iloc[0]), .3 * df.amount.median()
    friends = [str(a) for a in r.choice(people, 4, replace=False)]
    for k in range(4):                                          # пока знакомые не платили друг другу в два разных дня, система не знает, что они знакомы
        t, name = start + pd.Timedelta(days=k * days // 4) + hours(10, 18), "мелочь знакомым, " + ("первые 2 раза" if k < 2 else "потом")
        for a, b, share in zip(friends, friends[1:], (1, 1, .95)):
            rows.append((f"Z{len(rows):05d}", t, a, b, max(100.0, float(round(x * share, -2))), "mobile", home[a], 300, HONEST, name))
            t += hours(.1, 1.5)
    extra = pd.DataFrame(rows, columns=risk.COLUMNS + ["kind", "name"])
    return pd.concat([df.assign(kind="файл", name="файл"), extra], ignore_index=True)


def show(df, make):
    """Вставить ситуации в копии файла и напечатать, у какой доли операций вышло 70+."""
    parts = []
    for seed in range(COPIES):
        x = make(df, seed)
        tx, _, _ = risk.analyze(x[risk.COLUMNS])
        parts.append(x[["transaction_id", "kind", "name"]].merge(tx[["transaction_id", "risk_score"]], on="transaction_id"))
    x = pd.concat(parts); x["high"] = x.risk_score >= 70
    table = x[x.kind != "файл"].groupby(["kind", "name"]).high.agg(["size", "sum", "mean"])
    for (kind, name), v in table.iterrows():
        print(f"  {kind:7s} {name:32s} {int(v['sum']):5d} из {int(v['size']):5d}  {v['mean']:.0%}")


def main(path):
    df = risk.load(path)
    print(f"Вставки в {COPIES} копий файла: доля операций с оценкой 70+ (для схем нужно больше, для честных меньше)")
    show(df, inject)
    print(f"Где система ошибается чаще всего, ещё {COPIES} копий: эти люди ни в чём не виноваты, а тревога есть")
    show(df, mistakes)
    print(f"Мелкие суммы, ещё {COPIES} копий: цепочки мошенников и честная пересылка между знакомыми")
    show(df, small)

    timed = "круг|цепочка|веер|перевели на|отправител|транзит|на .* разн|чуть ниже .* одному"
    count = lambda tx: int(tx[tx.risk_score >= 70].reasons.str.contains(timed).sum())
    real = count(risk.analyze(df)[0])
    fake = []
    for seed in range(SHUFFLES):
        y = df.copy(); y["timestamp"] = np.random.default_rng(seed).permutation(y.timestamp.to_numpy())
        fake.append(count(risk.analyze(y)[0]))
    print(f"Операций 70+ в схемах: в настоящем файле {real}, после перемешивания времени в среднем {np.mean(fake):.1f}")


if __name__ == "__main__":
    try:
        main(sys.argv[1] if len(sys.argv) > 1 else "transactions.csv")
    except ValueError as e:
        sys.exit(f"Ошибка: {e}")
