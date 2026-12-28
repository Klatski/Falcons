"""Сравнение с простыми правилами: шесть примеров из условия кейса, каждый в самом простом виде.

Запуск:  python baseline.py transactions.csv
1) сколько операций демо-файла отметили бы простые правила и сколько из них оставляет risk.py;
2) то же на копиях файла с придуманными случаями из check.py: кто больше ловит и кто чаще тревожит честных.
Ограничение: случаи придумали мы сами, точность на реальном мошенничестве это не доказывает.
"""
import sys
from collections import defaultdict

import numpy as np
import pandas as pd

import check
import risk


def simple_rules(D):
    """{название правила: номера отмеченных операций}"""
    found = defaultdict(set)
    for L in D.out.values():
        for i in L:
            own = [D.amt[k] for k in L if k != i]
            usual = np.median(own) if len(own) >= 4 else D.median
            burst = [j for j in L if 0 <= D.t[j] - D.t[i] <= 20 / 60]
            if D.amt[i] >= 5 * usual:
                found["сумма в 5 раз выше обычной"].add(i)
            if D.hour[i] < 6:
                found["операция ночью"].add(i)
            if len(burst) >= 4:
                found["4+ перевода за 20 минут"] |= set(burst)
            if any(0.97 * T <= D.amt[i] < T for T in risk.ROUND_SUMS):
                found["чуть ниже круглой суммы"].add(i)
            if D.age[i] < 30 and D.amt[i] >= 100_000:
                found["новый счёт, крупная сумма"].add(i)
    for i in range(D.n):
        for j in D.out.get(D.dst[i], []):
            if j > i and D.t[j] - D.t[i] <= 1 and 0.8 * D.amt[i] <= D.amt[j] <= 1.02 * D.amt[i]:
                found["пришло и ушло за час"] |= {i, j}
    for L in D.inn.values():
        for q, i in enumerate(L):
            day = [j for j in L[q:] if D.t[j] - D.t[i] <= 24]
            if len({D.src[j] for j in day}) >= 5:
                found["5+ отправителей за сутки"] |= set(day)
    return found


def versus(df, copies=check.COPIES):
    """Доля вставленных операций с тревогой: простые правила и risk.py на одних и тех же копиях файла."""
    parts = []
    for make in (check.inject, check.mistakes, check.small):
        for seed in range(copies):
            x = make(df, seed)
            D, tx = risk.Data(x[risk.COLUMNS]), risk.analyze(x[risk.COLUMNS])[0]
            simple = {D.id[i] for ids in simple_rules(D).values() for i in ids}
            ours = set(tx.transaction_id[tx.risk_score >= 70])
            x = x[x.kind != "файл"]
            parts.append(pd.DataFrame({"kind": x.kind, "name": x["name"], "simple": x.transaction_id.isin(simple), "ours": x.transaction_id.isin(ours)}))
    return pd.concat(parts).groupby(["kind", "name"])[["simple", "ours"]].mean()


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")                        # консоль с другой кодировкой не должна ронять вывод
    try:
        df = risk.load(sys.argv[1] if len(sys.argv) > 1 else "transactions.csv")
    except ValueError as e:
        sys.exit(f"Ошибка: {e}")
    D, tx = risk.Data(df), risk.analyze(df)[0]
    ours = set(np.where(tx.risk_score >= 70)[0])
    rules = simple_rules(D)
    for name, ids in rules.items():
        print(f"{name:30s} отмечено {len(ids):4d}, из них у нас 70+: {len(ids & ours)}")
    simple = set().union(*rules.values())
    extra = simple - ours
    wage = extra & D.payout
    shop = {i for i in extra - wage if D.dst[i] in D.shops}
    print(f"\nПростые правила вместе: {len(simple)}. Наша система: {len(ours)}, общих {len(simple & ours)}")
    print(f"Сняли тревогу: {len(extra)} (зарплата {len(wage)}, магазины {len(shop)}, прочее {len(extra - wage - shop)})")
    print("Нашли только мы:", ", ".join(D.id[i] for i in sorted(ours - simple)))
    print(f"\nПридуманные случаи в копиях файла, по {check.COPIES} на набор: доля операций с тревогой (для схем нужно больше, для честных меньше)")
    print(f"  {'':40s} простые правила  наша система")
    for (kind, name), v in versus(df).iterrows():
        print(f"  {kind:7s} {name:32s} {v.simple:15.0%} {v.ours:13.0%}")
