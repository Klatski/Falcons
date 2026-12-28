"""TRACE Lite: риск-скор операций и счетов.

Запуск:  python risk.py transactions.csv
Создаёт: results.csv (для жюри), details.csv (причины), accounts.csv (счета), cases.csv (дела)
В интерфейсе вызывайте ту же функцию analyze(), тогда оценки не разойдутся.
"""
import io
import sys
from collections import defaultdict
from math import exp, log

import numpy as np
import pandas as pd

COLUMNS = ["transaction_id", "timestamp", "sender_account", "receiver_account",
           "amount", "channel", "city", "sender_account_age_days"]
SPACES = "[\\s\u00a0\u202f\u2009]"   # пробелы внутри числа. Без r"": в pandas 3.0 запись \u в самом выражении роняет pyarrow
ROUND_SUMS = [50_000, 100_000, 200_000, 300_000, 500_000, 1_000_000]
CITIES = {"Актобе": (50.28, 57.17), "Алматы": (43.24, 76.89), "Астана": (51.17, 71.45),
          "Шымкент": (42.34, 69.60), "Атырау": (47.10, 51.90), "Караганда": (49.80, 73.10),
          "Уральск": (51.23, 51.37), "Актау": (43.65, 51.17), "Павлодар": (52.29, 76.95),
          "Костанай": (53.21, 63.63), "Кокшетау": (53.28, 69.39), "Тараз": (42.90, 71.37),
          "Кызылорда": (44.85, 65.51), "Семей": (50.41, 80.23), "Усть-Каменогорск": (49.95, 82.61),
          "Петропавловск": (54.87, 69.15), "Талдыкорган": (45.02, 78.37), "Туркестан": (43.30, 68.25)}


FLOW = {"Цепочка посредников", "Круг", "Веер и сбор", "Сбор и вывод", "Сбор на один счёт"}


# ---------- загрузка ----------
def read_text(source):
    """Текст файла: путь, байты или загруженный через интерфейс файл. UTF-8 или Windows-1251."""
    if hasattr(source, "read"):
        if hasattr(source, "seek"):
            source.seek(0)
        raw = source.read()
    else:
        with open(source, "rb") as f:
            raw = f.read()
    if isinstance(raw, str):
        return raw.lstrip("\ufeff")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1251")

def parse_dates(col):
    """2026-11-14 03:12:45 или 14.11.2026 03:12:45. День и месяц не угадываем."""
    col = col.astype(str).str.strip()
    dates = pd.to_datetime(col, format="ISO8601", errors="coerce")
    for fmt in ("%d.%m.%Y %H:%M:%S", "%d.%m.%Y %H:%M"):
        dates = dates.fillna(pd.to_datetime(col, format=fmt, errors="coerce"))
    return dates

def load(source):
    """Читает CSV и проверяет его. При ошибке бросает ValueError с понятным текстом."""
    try:
        text = read_text(source)
        first = text.split("\n", 1)[0]
        df = pd.read_csv(io.StringIO(text), sep=";" if first.count(";") > first.count(",") else ",", dtype=str)
    except FileNotFoundError:
        raise ValueError(f"Файл не найден: {source}") from None
    except Exception as e:
        raise ValueError(f"Это не похоже на CSV-файл: {e}") from e
    df.columns = [str(c).strip().lower() for c in df.columns]
    missing = [c for c in COLUMNS if c not in df.columns]
    if missing:
        raise ValueError("Нет колонок: " + ", ".join(missing))
    double = [c for c in COLUMNS if list(df.columns).count(c) > 1]
    if double:                                              # например, Amount и amount
        raise ValueError("Колонка повторяется: " + ", ".join(double))
    if df.empty:
        raise ValueError("В файле нет операций")
    df = df[COLUMNS].copy()
    for c in ("transaction_id", "sender_account", "receiver_account", "channel", "city"):
        df[c] = df[c].str.strip().replace("", np.nan)
    try:
        dates = parse_dates(df["timestamp"])
    except (ValueError, TypeError):
        dates = None
    if not pd.api.types.is_datetime64_any_dtype(dates):     # pandas 2 здесь не падает, а возвращает не даты
        raise ValueError("В колонке «timestamp» разные часовые пояса, приведите даты к одному")
    df["timestamp"] = dates
    for c in ("amount", "sender_account_age_days"):
        df[c] = pd.to_numeric(df[c].str.replace(SPACES, "", regex=True).str.replace(",", ".", regex=False), errors="coerce")
    for c, name in (("transaction_id", "номером операции"), ("timestamp", "датой"), ("sender_account", "счётом отправителя"),
                    ("receiver_account", "счётом получателя"), ("amount", "суммой")):
        bad = (df[c].isna() | ((df[c] <= 0) | np.isinf(df[c]) if c == "amount" else False)).to_numpy()
        if bad.any():
            raise ValueError(f"Строк с пустым или неверным полем «{c}» ({name}): {int(bad.sum())}, первая: строка {int(bad.argmax()) + 2}")
    if df["transaction_id"].duplicated().any():
        raise ValueError(f"Номер операции повторяется: {df.transaction_id[df.transaction_id.duplicated()].iloc[0]}")
    spaced = df["transaction_id"].str.contains(r"\s")
    if spaced.any():                                        # номера операций дела записаны через пробел, с пробелом внутри они распадутся
        raise ValueError(f"В номере операции есть пробел: «{df.transaction_id[spaced].iloc[0]}»")
    df["city"], df["channel"] = df["city"].fillna(""), df["channel"].fillna("")   # пустой город: правило места просто не сработает
    return df


# ---------- вспомогательное ----------
def level(score):
    return "высокий" if score >= 70 else "средний" if score >= 40 else "низкий"

def plural(n, one, few, many):
    n10, n100 = n % 10, n % 100
    word = one if n10 == 1 and n100 != 11 else few if 2 <= n10 <= 4 and not 12 <= n100 <= 14 else many
    return f"{n} {word}"

def tenge(x):
    return f"{x:,.0f} ₸".replace(",", " ")

def duration(hours):
    m = round(hours * 60)
    return f"{m} мин" if m < 60 else f"{m // 60} ч {m % 60} мин"

def distance_km(a, b):
    p, q, s, t = map(np.radians, (*CITIES[a], *CITIES[b]))
    h = np.sin((s - p) / 2) ** 2 + np.cos(p) * np.cos(s) * np.sin((t - q) / 2) ** 2
    return 6371 * 2 * np.arcsin(np.sqrt(h))

def poisson_tail(k, rate):
    """Вероятность получить k и больше событий при среднем rate."""
    term = total = exp(-rate)
    for i in range(1, k):
        term *= rate / i
        total += term
    return max(0.0, 1 - total)

class Data:
    """Файл, отсортированный по времени, и быстрые списки операций по счетам."""
    def __init__(self, df):
        self.df = df.sort_values(["timestamp", "transaction_id"], kind="stable").reset_index(drop=True)
        d = self.df
        self.n = len(d)
        self.id = d.transaction_id.tolist()
        self.t = ((d.timestamp - d.timestamp.min()).dt.total_seconds() / 3600).to_numpy()  # часы
        self.src, self.dst = d.sender_account.tolist(), d.receiver_account.tolist()
        self.amt = d.amount.to_numpy(float)
        self.hour, self.city = d.timestamp.dt.hour.to_numpy(), d.city.tolist()
        self.age = d.sender_account_age_days.to_numpy()
        self.out, self.inn, self.pair = defaultdict(list), defaultdict(list), defaultdict(list)
        for i in range(self.n):
            self.out[self.src[i]].append(i)
            self.inn[self.dst[i]].append(i)
            self.pair[self.src[i], self.dst[i]].append(i)
        self.median = float(np.median(self.amt))
        self.days = max(1.0, (self.t.max() - self.t.min()) / 24)
        # массовая выплата (зарплата): 10+ разных получателей за час. Ночью зарплату не платят, это похоже на угон
        self.payout = {i for L in self.out.values() for i in L
                       if self.hour[i] >= 7 and len({self.dst[j] for j in L if abs(self.t[j] - self.t[i]) <= 1}) >= 10}
        # магазин: 8+ разных плательщиков в 4+ разных дня, наружу ничего не уходит, зарплату не получает.
        # Цены в чеках не круглые, а люди переводят круглые суммы: счёт с круглыми приходами это не магазин
        # зарплатный счёт только платит зарплату. Обычный счёт с такой рассылкой похож на угон, даже днём
        self.payout -= {i for L in self.out.values() if any(j not in self.payout for j in L) for i in L}
        self.shops = {a for a, L in self.inn.items() if not self.out.get(a) and not set(L) & self.payout
                      and np.mean(self.amt[L] % 500 == 0) < 0.5 and len({self.src[i] for i in L}) >= 8 and len({int(self.t[i] // 24) for i in L}) >= 4}

    def regular(self, i):
        """Постоянный получатель: ему уже платили в 2 разных дня, и новая сумма не больше 5 прошлых максимумов.
        Иначе два мелких платежа «прогревают» счёт, и крупный перевод проходит незамеченным."""
        past = [j for j in self.pair[self.src[i], self.dst[i]] if j < i]
        return len({int(self.t[j] // 24) for j in past}) >= 2 and self.amt[i] <= 5 * max(self.amt[past])


# ---------- поток денег ----------
def money_links(D, window=12, lo=0.75, hi=1.05):
    """Связь i -> j: перевод j тратит деньги, пришедшие переводом i."""
    links = defaultdict(list)
    for i in range(D.n):
        for j in D.out.get(D.dst[i], []):
            if (j > i and D.t[j] - D.t[i] <= window and lo * D.amt[i] <= D.amt[j] <= hi * D.amt[i]
                    and D.dst[j] != D.src[i]):              # возврат долга схемой не считаем
                links[i].append(j)
            elif (j > i and window < D.t[j] - D.t[i] <= 24 and D.dst[j] != D.src[i]
                  and 0.9 * D.amt[i] <= D.amt[j] <= D.amt[i] and D.amt[i] >= D.median):
                links[i].append(j)                          # дольше 12 ч верим только почти точной сумме
    split_links(D, links)
    return links

def split_links(D, links, span=2):
    """Дробление внутри цепочки: одна сумма ушла 2-4 частями за span часов или так же собралась."""
    for b in set(D.out) & set(D.inn):
        for whole, parts, sign in ((D.inn[b], D.out[b], 1), (D.out[b], D.inn[b], -1)):
            for k in whole:
                if D.amt[k] < D.median:
                    continue
                near = [p for p in parts if (p - k) * sign > 0 and abs(D.t[p] - D.t[k]) <= 12 and D.amt[p] >= 0.1 * D.amt[k]]
                for q, first in enumerate(near):
                    w = [p for p in near[q:] if D.t[p] - D.t[first] <= span]
                    other = {D.dst[p] if sign > 0 else D.src[p] for p in w}
                    share = D.amt[w].sum() / D.amt[k]
                    if 2 <= len(w) <= 4 and len(other) == len(w) and (0.85 <= share <= 1.02 if sign > 0 else 0.98 <= share <= 1.18):
                        for p in w:
                            i, j = (k, p) if sign > 0 else (p, k)
                            if D.dst[j] != D.src[i] and j not in links[i]:
                                links[i].append(j)
                        break

def find_chains(D, links, min_len=3, max_len=7):
    found = []
    # мелкие суммы люди шлют друг другу каждый день: такой цепочке верим, только если каждый за 2 часа отдал дальше почти всё.
    # Магазин, постоянный получатель и зарплата не в счёт, как и у быстрого транзита в analyze()
    calm = lambda i: D.dst[i] in D.shops or D.regular(i) or i in D.payout
    quick = {i: [j for j in js if D.t[j] - D.t[i] <= 2 and 0.85 * D.amt[i] <= D.amt[j] <= D.amt[i] and not calm(j)]
             for i, js in links.items() if D.amt[i] < D.median and not calm(i)}
    def dfs(path, seen, links):
        extended = False
        if len(path) < max_len:
            for j in links.get(path[-1], []):
                if D.dst[j] == D.src[path[0]]:
                    if len(path) + 1 >= min_len:
                        found.append(("Круг", path + [j])); extended = True
                elif D.dst[j] not in seen:
                    extended = True
                    dfs(path + [j], seen | {D.dst[j]}, links)
        if not extended and len(path) >= min_len:
            found.append(("Цепочка посредников", path))
    for i in list(links):
        dfs([i], {D.src[i], D.dst[i]}, links if D.amt[i] >= D.median else quick)
    found.sort(key=lambda s: (-len(s[1]), s[0] != "Круг"))
    result = []
    for kind, p in found:                                   # убираем куски более длинных схем
        if not any(set(p) <= set(q) for _, q in result):
            result.append((kind, p))
    return result

def find_fans(D, links, min_mids=3, span=18):
    """Веер и сбор: 3+ посредника между одним источником и одним получателем."""
    groups = defaultdict(dict)
    for i, js in links.items():
        if D.amt[i] >= 0.3 * D.median:
            for j in js:
                groups[D.src[i], D.dst[j]].setdefault(D.dst[i], (i, j))
    result = []
    for (a, _), mids in groups.items():
        ids = sorted({k for pair in mids.values() for k in pair})
        if len(mids) < min_mids or D.t[ids[-1]] - D.t[ids[0]] > span:
            continue
        parts = [i for i, _ in mids.values()]
        for k in D.inn.get(a, []):                          # откуда взялись деньги на раздачу
            if k < min(parts) and D.t[min(parts)] - D.t[k] <= 12 \
                    and 0.75 <= D.amt[parts].sum() / D.amt[k] <= 1.05:
                ids = [k] + ids
                break
        result.append(("Веер и сбор", ids, len(mids)))
    return result

def find_collectors(D):
    """Сбор на один счёт сверх его обычного темпа и вывод собранного одним переводом."""
    result = []
    for b, L in D.inn.items():
        hit = set()
        for q, i in enumerate(L):
            w = [j for j in L[q:] if D.t[j] - D.t[i] <= 24]
            people = len({D.src[j] for j in w})
            usual = (len(L) - len(w)) / max(D.days - 1, 1)
            if people >= 5 and poisson_tail(people, usual + 0.2) < 1e-4:
                hit |= set(w)
        if not hit:
            continue
        hit = sorted(hit)
        drain = None
        for j in D.out.get(b, []):
            if D.dst[j] in D.shops:                         # скинулись и оплатили покупку: это не вывод
                continue
            before = [i for i in L if i < j and D.t[j] - D.t[i] <= 48]
            if len({D.src[i] for i in before}) >= 5 and 0.75 <= D.amt[j] / D.amt[before].sum() <= 1.05:
                drain, hit = j, sorted(set(hit) & set(before)) or before
                break
        result.append((b, hit, drain))
    return result


# ---------- скор ----------
def combine(evidence):
    """evidence: {семейство: (баллы, причина)}. Внутри семейства максимум уже взят, семейства складываются."""
    e = dict(evidence)
    if "контекст" in e:                                     # новый получатель и возраст счёта только усиливают
        e["контекст"] = (min(e["контекст"][0], 15), e["контекст"][1])
    score = min(100, sum(p for p, _ in e.values()))
    if not set(e) - {"место", "контекст"}:                  # город и возраст сами высокий риск не дают
        score = min(score, 65)
    reasons = [r for _, r in sorted(e.values(), key=lambda x: -x[0])[:3]]
    return int(round(score)), reasons or ["сумма, время и получатель обычные"]

def analyze(df):
    """Возвращает (операции, счета, дела). Единственное место, где считается риск."""
    D = Data(df)
    ev = [dict() for _ in range(D.n)]
    cases, roles = [], defaultdict(set)

    def put(i, family, points, reason):
        if points > ev[i].get(family, (0, ""))[0]:
            ev[i][family] = (points, reason)

    # 1. Поток денег
    links = money_links(D)
    # потратил зарплату: крупный приход и крупный расход это один факт, а не две улики
    wage = {j for i in D.payout for j in D.out.get(D.dst[i], [])
            if j > i and D.t[j] - D.t[i] <= 48 and D.amt[j] <= 1.05 * D.amt[i]}
    for kind, p in find_chains(D, links):
        gaps = [D.t[b] - D.t[a] for a, b in zip(p, p[1:])]
        points = 90 if kind == "Круг" or len(p) >= 4 else 85 if max(gaps) <= 2 else 72
        for q, i in enumerate(p):
            if q + 1 < len(p):
                share = D.amt[p[q + 1]] / D.amt[i]
                tail = f"через {duration(gaps[q])} " + (f"дальше ушло {share:.0%} суммы" if 0.75 <= share <= 1.05
                                                        else "деньги ушли дальше частями" if share < 0.75 else "собраны части суммы")
            else:
                tail = "деньги вернулись к началу" if kind == "Круг" else "последний найденный перевод"
            put(i, "поток", points, f"{'круг' if kind == 'Круг' else 'цепочка'}: звено {q + 1} из {len(p)}, {tail}")
            if q:
                roles[D.src[i]].add("транзит")
        roles[D.dst[p[-1]]].add("транзит" if kind == "Круг" else "конец")
        if kind != "Круг":
            roles[D.src[p[0]]].add("источник")
        cases.append((kind, p))
    for kind, ids, mids in find_fans(D, links):
        for i in ids:
            put(i, "поток", 90, f"веер и сбор: деньги разошлись через {plural(mids, 'счёт', 'счёта', 'счетов')} и сошлись на {D.dst[ids[-1]]}")
        for a in {D.src[i] for i in ids} & {D.dst[i] for i in ids}:
            roles[a].add("транзит")
        roles[D.dst[ids[-1]]].add("сборщик")
        roles[D.src[ids[0]]].add("источник")
        cases.append((kind, ids))
    cases = merge_cases(cases)
    for i, js in links.items():
        for j in js:
            gap = D.t[j] - D.t[i]
            if D.amt[i] < D.median:
                continue
            if gap > 12 or j in wage or not 0.75 <= D.amt[j] / D.amt[i] <= 1.05:
                continue
            points = 70 if gap <= 1 and D.amt[j] >= 0.9 * D.amt[i] else 40
            if D.dst[j] in D.shops:                         # получил и заплатил в магазине
                points = 15
            elif D.regular(i) or D.regular(j) or i in D.payout:
                points = 25
            for k in (i, j):
                put(k, "поток", points, f"транзит через {D.dst[i]}: через {duration(gap)} ушло {D.amt[j] / D.amt[i]:.0%}")
            if points == 70:
                roles[D.dst[i]].add("транзит")

    # 2. Получатель: сбор денег и пробный платёж
    for b, ids, drain in find_collectors(D):
        people, total = len({D.src[i] for i in ids}), D.amt[ids].sum()
        same = pd.Series(D.amt[ids]).value_counts().iloc[0] / len(ids) >= 0.8
        if drain is not None:
            gap = D.t[drain] - D.t[ids[-1]]
            text = f"{plural(people, 'человек', 'человека', 'человек')} перевели на {b} {tenge(total)}, через {duration(gap)} ушло {D.amt[drain] / total:.0%} одним переводом"
            for i in ids + [drain]:
                put(i, "поток", 90, text)
            roles[b].add("сборщик"); roles[D.dst[drain]].add("конец")
            for i in ids:
                roles[D.src[i]].add("источник")
            cases.append(("Сбор и вывод", ids + [drain]))
        else:
            points = 40 if same else 72 if np.median(D.amt[ids]) >= 0.75 * D.median else 45
            text = f"{plural(people, 'разный отправитель', 'разных отправителя', 'разных отправителей')} за короткое время на {b}"
            text += ", но суммы одинаковые и деньги остались на счёте: похоже на сбор в складчину" if same else ""
            for i in ids:
                put(i, "получатель", points, text)
            if points >= 70:
                roles[b].add("сборщик"); cases.append(("Сбор на один счёт", ids))
                for i in ids:
                    roles[D.src[i]].add("источник")
    for L in D.pair.values():
        if len(L) > 1:
            i, j = L[0], L[1]
            if D.t[j] - D.t[i] <= 24 and D.amt[i] <= 1000 and D.amt[j] >= max(20 * D.amt[i], D.median):
                own = [D.amt[k] for k in D.out[D.src[i]] if k not in (i, j)]
                strong = D.amt[j] >= 4 * (np.median(own) if len(own) >= 4 else D.median)
                for k in (i, j):
                    put(k, "получатель", 75 if strong else 45,
                        f"пробный перевод {tenge(D.amt[i])}, через {duration(D.t[j] - D.t[i])} тому же получателю {tenge(D.amt[j])}")

    # 3. Ритм: серия переводов и ночь
    for a, L in D.out.items():
        for q, i in enumerate(L):
            w = [j for j in L[q:] if D.t[j] - D.t[i] <= 20 / 60]
            people = len({D.dst[j] for j in w})
            if people < 4:
                continue
            night = all(D.hour[j] < 6 for j in w)
            points = 25 if set(w) & D.payout else 75 if night else 72 if people >= 5 and np.median(D.amt[w]) >= D.median else 55
            text = f"{plural(len(w), 'перевод', 'перевода', 'переводов')} на {plural(people, 'разный счёт', 'разных счёта', 'разных счетов')} за {duration(D.t[w[-1]] - D.t[w[0]])}"
            text += ": похоже на массовую выплату" if points == 25 else " ночью" if night else ""
            for j in w:
                put(j, "ритм", points, text)
            if points >= 70 and not any(k == "Серия переводов" and set(w) <= set(p) for k, p in cases):
                cases.append(("Серия переводов", w))
        share = np.mean([D.hour[i] < 6 for i in L])
        for i in L:
            if D.hour[i] < 6:
                put(i, "ритм", 8 if len(L) >= 5 and share > 0.4 else 20,
                    f"операция ночью, в {D.df.timestamp[i]:%H:%M}")

    # 4. Сумма: против истории счёта, при короткой истории против файла
    lg = np.log(D.amt)
    ratio = np.empty(D.n)
    for L in D.out.values():
        s = lg[L].sum()
        for i in L:
            ratio[i] = lg[i] - (s - lg[i] + 3 * log(D.median)) / (len(L) + 2)
    spread = max(0.4, 1.4826 * np.median(np.abs(ratio - np.median(ratio))))
    def usual(i):
        own = [D.amt[k] for k in D.out[D.src[i]] if k != i]
        return (np.median(own), f"обычно у счёта около {tenge(np.median(own))}") if len(own) >= 4 \
            else (D.median, f"типичная сумма в файле {tenge(D.median)}")
    for i in range(D.n):
        r, z = exp(ratio[i]), ratio[i] / spread
        points = 70 if r >= 8 and z >= 2.5 else 45 if r >= 5 and z >= 2 else 25 if r >= 3 and z >= 1.5 else 0
        if not points:
            continue
        text = f"сумма {tenge(D.amt[i])}, {usual(i)[1]}"
        if D.regular(i):
            points, text = min(points, 25), text + ", но получатель постоянный"
        elif D.dst[i] in D.shops:
            points, text = min(points, 45), text + ", но получатель похож на магазин"
        elif i in D.payout:
            points, text = min(points, 10), text + ", но это массовая выплата"
        elif i in wage:
            points, text = min(points, 40), text + ", но до этого пришла зарплата"
        put(i, "сумма", points, text)
        if points == 70 and not any(i in p for _, p in cases):
            cases.append(("Необычная сумма", [i]))
    near = [next((T for T in ROUND_SUMS if 0.97 * T <= x < T), None) for x in D.amt]
    for L in D.pair.values():
        done = set()
        for i in L:
            if near[i] and i not in D.payout:
                put(i, "сумма", 25, f"сумма {tenge(D.amt[i])} чуть ниже {tenge(near[i])}")
                w = [j for j in L if near[j] == near[i] and 0 <= D.t[j] - D.t[i] <= 48]
                if len(w) >= 3 and not set(w) <= done:
                    done |= set(w)
                    for j in w:
                        put(j, "сумма", 75, f"{plural(len(w), 'перевод', 'перевода', 'переводов')} чуть ниже {tenge(near[i])} одному получателю, всего {tenge(D.amt[w].sum())}")
                    roles[D.dst[i]].add("конец")
                    cases.append(("Дробление под порог", w))
    for kind, p in cases:                                   # получил деньги схемы, а позже сам раздробил их: это не конец пути
        a = D.src[p[0]]
        if kind == "Дробление под порог" and any(D.dst[j] == a and j < p[0] for k, q in cases if k in FLOW or k == kind for j in q):
            roles[a].add("транзит")

    # 5. Место: физически невозможный переезд. Включается, только если города в файле осмысленные
    known = {a: [i for i in L if D.city[i]] for a, L in D.out.items()}
    big = [L for L in known.values() if len(L) >= 3]
    home = {a: pd.Series([D.city[i] for i in L]).mode().iloc[0] for a, L in known.items() if L}
    stable = sum(sum(D.city[i] == home[D.src[i]] for i in L) for L in big) / max(1, sum(map(len, big)))
    if big and stable >= 0.8:
        for L in big:
            for a, b in zip(L, L[1:]):
                if D.city[a] == D.city[b] or D.city[a] not in CITIES or D.city[b] not in CITIES:
                    continue
                km, h = distance_km(D.city[a], D.city[b]), D.t[b] - D.t[a]
                if km < 200 or km <= 900 * h:
                    continue
                i = b if D.city[b] != home[D.src[b]] else a  # подозрительна операция вне обычного города
                put(i, "место", 50, f"{D.city[a]} → {D.city[b]} за {duration(h)}, это {km:.0f} км")
                u, text = usual(i)
                if D.amt[i] >= 2 * u:
                    put(i, "сумма", 25, f"сумма {tenge(D.amt[i])}, {text}")
                    cases.append(("Невозможный переезд", [a, b]))

    # 6. Контекст: только усиливает
    for i in range(D.n):
        first = D.pair[D.src[i], D.dst[i]][0] == i and len(D.out[D.src[i]]) > 1 and D.dst[i] not in D.shops
        young = D.age[i] < 30
        if first or young:
            text = " и ".join(x for x in ("новый получатель" if first else "",
                                          f"перевод с нового счёта ({D.age[i]:.0f} дн.)" if young else "") if x)
            put(i, "контекст", 5 * first + 10 * young, text)

    scored = [combine(e) for e in ev]
    tx = D.df.copy()
    tx["risk_score"] = [s for s, _ in scored]
    tx["level"] = tx.risk_score.map(level)
    tx["reasons"] = ["; ".join(r) for _, r in scored]
    return tx, score_accounts(D, tx, roles, cases), make_cases(D, tx, cases)

def merge_cases(cases):
    """Схемы с общими переводами это одно дело. Название берём у самой сложной."""
    rank = {"Веер и сбор": 0, "Круг": 1, "Цепочка посредников": 2}
    merged = []
    for kind, p in sorted(cases, key=lambda c: rank[c[0]]):
        ids = set(p)
        for m in [m for m in merged if m[1] & ids]:
            merged.remove(m)
            kind, ids = min(kind, m[0], key=rank.get), ids | m[1]
        merged.append((kind, ids))
    return [(k, sorted(ids)) for k, ids in merged]

def score_accounts(D, tx, roles, cases):
    s = tx.risk_score.to_numpy()
    scheme = {i for kind, p in cases if kind in FLOW for i in p}    # за эти операции отвечает схема, а не отправитель
    rows = []

    def explain(main, ops):
        """Причины операции main. Если у счёта есть высокий риск и в другом деле, последней ставим причину оттуда."""
        own = {i for _, p in cases if main in p for i in p}
        other = max((i for i in ops if s[i] >= 70 and i not in own), key=lambda i: (s[i], D.amt[i]), default=None)
        if other is None:
            return tx.reasons[main]
        text = tx.reasons[other].split("; ")[0]
        return "; ".join(tx.reasons[main].split("; ")[:2] + [text if D.src[other] == a else "получил подозрительный перевод: " + text])

    for a in sorted(set(D.src) | set(D.dst)):
        out, inn, r = D.out.get(a, []), D.inn.get(a, []), roles.get(a, set())
        best_out, best_in = (max(L, key=lambda i: (s[i], i in scheme), default=None) for L in (out, inn))     # при равном риске важнее схема
        so, si = s[best_out] if out else 0, s[best_in] if inn else 0
        if a in D.shops:
            role, score, why = "похож на магазин", min(si, 39), f"{len({D.src[i] for i in inn})} покупателей в разные дни, наружу деньги не уходят"
        elif r & {"транзит", "сборщик", "конец"}:
            role = "похож на транзитный" if "транзит" in r else "похож на сборщика" if "сборщик" in r else "конечная точка"
            score = max(so, si)
            why = explain(best_out if so >= si and out else best_in, out + inn)
        else:
            own = [i for i in out if not ("источник" in r and i in scheme)]
            k = max(own, key=lambda i: s[i], default=None)
            sk = s[k] if k is not None else 0
            if "источник" in r and sk < 70:
                role, score, why = "источник, возможно пострадавший", 60, "отсюда деньги ушли в схему: " + explain(best_out, out + inn)
            elif sk >= 70:
                role, score, why = "необычное поведение, возможен угон", sk, explain(k, out + inn)
            else:
                role, score = "обычный", max(so, min(si, 60))
                why = tx.reasons[best_out] if so >= min(si, 60) and out else "получил подозрительный перевод: " + tx.reasons[best_in] if si >= 40 else tx.reasons[best_in]
        rows.append((a, int(score), level(score), role, why, len(inn), len(out), D.amt[inn].sum(), D.amt[out].sum()))
    return pd.DataFrame(rows, columns=["account", "risk_score", "level", "role", "reasons", "n_in", "n_out", "sum_in", "sum_out"]) \
        .sort_values(["risk_score", "sum_in"], ascending=False, ignore_index=True)

def make_cases(D, tx, cases):
    """Дело = одна схема. Сортировка: риск, затем сумма первого перевода или всей группы."""
    rows = []
    for kind, p in cases:
        p = sorted(p)
        money = D.amt[p].max() if kind in FLOW - {"Сбор на один счёт"} else D.amt[p].sum()
        rows.append((kind, int(tx.risk_score[p].max()), len(p), len({D.src[i] for i in p} | {D.dst[i] for i in p}), money,
                     f"{D.df.timestamp[p[0]]:%d.%m %H:%M}", duration(D.t[p[-1]] - D.t[p[0]]), " ".join(D.id[i] for i in p)))
    return pd.DataFrame(rows, columns=["case", "risk_score", "transfers", "accounts", "amount", "start", "duration", "transactions"]) \
        .sort_values(["risk_score", "amount"], ascending=False, ignore_index=True)


if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else "transactions.csv"
    try:
        data = load(path)
    except ValueError as e:
        sys.exit(f"Ошибка: {e}")
    tx, accounts, cases = analyze(data)
    # порядок строк как в исходном файле
    out = data[["transaction_id"]].merge(tx, on="transaction_id")
    out[["transaction_id", "risk_score"]].to_csv("results.csv", index=False)
    out.to_csv("details.csv", index=False, encoding="utf-8-sig")
    accounts.to_csv("accounts.csv", index=False, encoding="utf-8-sig")
    cases.to_csv("cases.csv", index=False, encoding="utf-8-sig")
    print(f"Операций {len(out)}, высокий риск {sum(out.risk_score >= 70)}, средний {sum(out.risk_score.between(40, 69))}, дел {len(cases)}")
