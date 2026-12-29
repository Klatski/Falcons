"""TRACE Lite: «Честная версия». Как то же дело могло выйти у честных людей, что в файле за это, что против и что спросить.

Запуск:  python honest.py transactions.csv    # версии всех дел подряд
Риск здесь не считаем и оценки не меняем. Сама версия это предположение, а доводы за и против это факты из файла: их можно проверить по таблице.
Доводов «за» может не быть совсем, тогда так и пишем: честную версию не приукрашиваем.
"""
import sys
from collections import Counter, defaultdict

import numpy as np

import risk

MOST = 3                                                        # столько доводов с каждой стороны: длинный список никто не дочитает
STAY = 48                                                       # часов: сколько смотрим, не ушли ли деньги дальше
LATER = 7                                                       # дней: столько ищем похожую сумму, которую получатель отправил позже
NIGHT = 6                                                       # ночь до 6 часов, как в risk.py
YOUNG, OLD = 60, 180                                            # дней: счёт ещё новый и счёт уже не новый
FEE = .015                                                      # меньшая доля может быть и комиссией банка, это не довод
MOVERS = {"Цепочка посредников", "Круг", "Веер и сбор", "Дробление под порог"}      # здесь отправитель сам двигает деньги, а в сборе и угоне он мог пострадать
STORY, GOOD, BAD, ASK = "Как это могло быть честно", "В файле за эту версию", "В файле против неё", "Что спросить у клиента"
NOTHING = {GOOD: "подтверждений не нашлось", BAD: "явных противоречий не нашлось"}


class Facts:
    """Факты об одной группе переводов. ids: номера переводов в D. Каждый метод кладёт готовую фразу в good или bad или молчит.
    elsewhere: переводы из любых дел, обычными операциями их не считаем. number: номер этого дела, links: где ещё есть счёт, см. every()."""
    def __init__(self, D, ids, elsewhere=frozenset(), number=0, links=None):
        self.D, self.ids, self.inside, self.elsewhere, self.number, self.links = D, sorted(ids), set(ids), elsewhere, number, links or {}
        self.good, self.bad = [], []
        self.src, self.dst = [D.src[i] for i in self.ids], [D.dst[i] for i in self.ids]
        self.first, self.last = self.ids[0], self.ids[-1]
        self.cashed = str(D.df.channel[self.last]).lower() == "atm"      # после банкомата «не переслал дальше» ничего не значит

    def total(self, ids):
        return float(sum(self.D.amt[i] for i in ids))

    def when(self, i):
        return f"{self.D.df.timestamp[i]:%d.%m в %H:%M}"

    def others(self, a):
        """Операции счёта, которых нет в этой группе."""
        return [i for i in self.D.out.get(a, []) + self.D.inn.get(a, []) if i not in self.inside]

    def plain(self, a):
        """Обычные операции счёта: ни в это дело, ни в другие они не вошли."""
        return [i for i in self.others(a) if i not in self.elsewhere]

    def middles(self):
        """Счета, которые и получали, и отправляли деньги группы. Первый отправитель сюда не входит, даже если деньги вернулись к нему."""
        return [a for a in dict.fromkeys(self.dst) if a in self.src and a != self.src[0]]

    # ---------- доводы ----------
    def known(self, people="участники"):
        """Платили ли эти люди друг другу кроме этого дела. Магазины не в счёт: в них платят незнакомые."""
        pairs = [p for p in dict.fromkeys(zip(self.src, self.dst)) if p[1] not in self.D.shops]
        skip = self.inside | self.elsewhere
        found = {(a, b): sum(i not in skip for i in self.D.pair.get((a, b), []) + self.D.pair.get((b, a), [])) for a, b in pairs}
        for (a, b), n in found.items():
            if n:
                self.good.append(f"{a} и {b} платили друг другу и в другой раз ({risk.plural(n, 'перевод', 'перевода', 'переводов')}): похоже, они знакомы")
                return
        if len(pairs) == 1:
            self.bad.append(f"других переводов между {pairs[0][0]} и {pairs[0][1]} в файле нет")
        elif pairs:
            self.bad.append(f"{people} больше ни разу в файле друг другу не платили")

    def carriers(self):
        """Счета посредников: новые и пустые или обычные, которыми давно пользуются."""
        mids = self.middles()
        if not mids:
            return
        ages = [self.D.age[next(i for i in self.ids if self.D.src[i] == a)] for a in mids]
        many, least = len(mids) > 1, min(len(self.plain(a)) for a in mids)
        low, top = min(ages), max(ages)                         # с пустым возрастом (NaN) сравнения ложны, и о возрасте не пишем
        empty = not any(self.others(a) for a in mids)
        if top < YOUNG:
            age = risk.plural(int(top), "день", "дня", "дней") if int(low) == int(top) else f"от {int(low)} до " + risk.plural(int(top), "дня", "дней", "дней")
            self.bad.append((f"счетам посредников {age}" if many else f"счёту {mids[0]} {age}") + (f", других операций на {'них' if many else 'нём'} нет" if empty else ""))
        elif empty:
            self.bad.append("у посредников нет других операций в файле" if many else f"у {mids[0]} нет других операций в файле")
        elif least >= 3:
            old = low >= OLD
            self.good.append((f"счета посредников не новые, от {risk.plural(int(low), 'дня', 'дней', 'дней')}, и " if old else "") + f"у каждого посредника есть обычные операции, не меньше {least}" if many
                             else (f"счёт {mids[0]} не новый, ему {risk.plural(int(low), 'день', 'дня', 'дней')}, и " if old else f"у {mids[0]} ") + f"есть обычные операции: {least}")

    def fee(self):
        """Сколько посредники оставили себе. Берём только тех, у кого виден и приход, и расход."""
        kept = []
        for a in self.middles():
            came, gone = (self.total(i for i in self.ids if side[i] == a) for side in (self.D.dst, self.D.src))
            if gone > came:
                return
            kept.append(1 - gone / came)
        if not kept:
            return
        many, low, top = len(kept) > 1, f"{min(kept):.0%}", f"{max(kept):.0%}"
        if max(kept) < .005:
            self.good.append("посредники передали всё и ничего себе не оставили" if many else "вся сумма передана дальше, себе ничего не оставлено")
        elif min(kept) >= FEE:
            self.bad.append(("каждый посредник оставил" if many else f"{self.middles()[0]} оставил") + " себе " + (low if low == top else f"от {low[:-1]} до {top}") + ", похоже на плату за пересылку")

    def pause(self):
        """Самая долгая остановка денег у посредника."""
        gaps = []
        for a in self.middles():
            came = [i for i in self.ids if self.D.dst[i] == a]
            gone = [i for i in self.ids if self.D.src[i] == a and i > came[0]]
            if gone:
                gaps.append(self.D.t[gone[0]] - self.D.t[max(i for i in came if i < gone[0])])
        if gaps and max(gaps) <= 2:
            self.bad.append(f"деньги ни у кого не лежали дольше {risk.duration(max(gaps))}")
        elif gaps and min(gaps) >= 6:
            self.good.append(f"пересылать не спешили: между переводами не меньше {risk.duration(min(gaps))}")

    def cash(self):
        if self.cashed:
            self.bad.append("последний перевод прошёл через банкомат: деньги, возможно, сразу сняли")

    def clock(self):
        """Ночь это довод против. День доводом за не считаем: мошенники работают и днём. Если в файле только дни, время у всех 00:00, и довода нет."""
        times = self.D.df.timestamp[self.ids]
        if (times == times.dt.normalize()).all():
            return
        span = f"в {times.iloc[0]:%H:%M}" if len(times) == 1 else f"с {times.iloc[0]:%H:%M} до {times.iloc[-1]:%H:%M}"
        if times.dt.date.nunique() > 1:
            return
        if (times.dt.hour < NIGHT).all():
            self.bad.append(f"это было ночью, {span}")

    def city(self):
        """Первый перевод ушёл не из обычного города. Один город ничего не доказывает, поэтому довод стоит в конце списка."""
        i, a = self.first, self.src[0]
        rest = Counter(self.D.city[j] for j in self.D.out[a] if j not in self.inside and self.D.city[j])
        if sum(rest.values()) >= 3 and self.D.city[i]:
            home, n = rest.most_common(1)[0]
            if home != self.D.city[i] and n >= .8 * sum(rest.values()):
                self.bad.append(f"обычный город {a} это {home}, а здесь {self.D.city[i]}")

    def size(self, i):
        """Сумма перевода i против остальных трат отправителя."""
        a, rest = self.D.src[i], [self.D.amt[j] for j in self.D.out[self.D.src[i]] if j not in self.inside]
        if len(rest) < 3:
            self.good.append(f"истории мало: у {a} кроме этого {risk.plural(len(rest), 'расход', 'расхода', 'расходов')}, какая сумма для него обычная, непонятно" if rest
                             else f"истории нет: других расходов у {a} в файле не видно, какая сумма для него обычная, непонятно")
        elif max(rest) >= .5 * self.D.amt[i]:
            self.good.append(f"у {a} есть и другие крупные расходы, до {risk.tenge(max(rest))}")
        elif self.D.amt[i] >= 2 * max(rest):
            self.bad.append(f"сумма в {risk.plural(int(self.D.amt[i] / max(rest)), 'раз', 'раза', 'раз')} больше самого крупного другого расхода {a}, {risk.tenge(max(rest))}")

    def stayed(self, b, money):
        """Отправил ли получатель деньги дальше. Остатков в файле нет, поэтому «деньги на счёте» не пишем."""
        t, out = self.D.t[self.last], [j for j in self.D.out.get(b, []) if j > self.last]
        if b in self.D.shops:
            return
        soon = self.total(j for j in out if self.D.t[j] - t <= STAY)
        same = next((j for j in out if self.D.t[j] - t <= 24 * LATER and .75 * money <= self.D.amt[j] <= 1.05 * money), None)
        if same is not None:
            gap = self.D.t[same] - t
            self.bad.append(f"через {risk.plural(int(gap // 24), 'день', 'дня', 'дней') if gap >= 24 else risk.duration(gap)} {b} отправил дальше похожую сумму, {risk.tenge(self.D.amt[same])}")
        elif soon >= .75 * money:
            self.bad.append(f"за двое суток с {b} ушло {risk.tenge(soon)}")
        elif self.D.t[-1] - t >= STAY:                          # иначе файл кончился раньше, чем мы это узнали
            self.good.append(f"{b} не переслал деньги дальше: за двое суток " + (f"с него ушло только {risk.tenge(soon)}" if soon else "переводов с него не было"))

    def life(self, b):
        """Обычный это счёт, заведён только под эти деньги или замечен и в других делах. Плательщик чужого сбора не в счёт: он мог сам пострадать."""
        n, near = len(self.plain(b)), [x for x in self.links.get(b, []) if x[0] != self.number]
        came, gone = ([k for k, first, side in near if side == want and (side == "получил" or first > self.last)] for want in ("получил", "отправил"))
        where = lambda cases: f"{'деле' if len(cases) == 1 else 'делах'} {', '.join(map(str, cases[:4]))}"
        if b in self.D.shops:
            self.good.append(f"{b} похож на магазин")
        elif came:
            self.bad.append(f"{b} получил деньги и в {where(came)}")
        elif gone:
            self.bad.append(f"{b} потом сам отправил деньги в {where(gone)}")
        elif n >= 5:
            self.good.append(f"{b} похож на обычный счёт: у него ещё {risk.plural(n, 'операция', 'операции', 'операций')}")
        elif not self.others(b):
            self.bad.append(f"у {b} других операций в файле нет")

    def used(self):
        """Счётом пользовались и потом: после угона его обычно закрывают."""
        n = sum(j > self.last and j not in self.elsewhere for j in self.D.out[self.src[0]])
        if n >= 3:
            self.good.append(f"счётом {self.src[0]} пользовались и потом: ещё {risk.plural(n, 'расход', 'расхода', 'расходов')}")

    def equal(self, ids, good, bad=""):
        """Одинаковые или разные суммы. Без фразы bad разные суммы доводом не считаем."""
        x = [self.D.amt[i] for i in ids]
        if min(x) == max(x):
            self.good.append(f"{good}: {risk.tenge(x[0])}")
        elif bad:
            self.bad.append(f"{bad}: от {risk.tenge(min(x)).removesuffix(' ₸')} до {risk.tenge(max(x))}")


# ---------- версии по схемам ----------
def chain(f):
    D, a, b = f.D, f.src[0], f.dst[0]
    mids, end = f.middles(), next((x for x in reversed(f.dst) if x not in f.src), f.dst[-1])
    f.carriers(); f.fee(); f.cash(); f.known(); f.pause(); f.clock(); f.city()
    if not f.cashed:
        f.stayed(end, f.total(i for i in f.ids if D.dst[i] == end))
    passed = next((i for i in f.ids if D.src[i] == b), None)
    asks = [f"У владельца {a}: сам ли он отправил {risk.tenge(D.amt[f.first])} {f.when(f.first)} и знает ли {b}?"]
    if passed is not None:
        asks.append(f"У владельца {b}: чьи это деньги и почему через {risk.duration(D.t[passed] - D.t[f.first])} он переслал {risk.tenge(D.amt[passed])}?")
    way = (f"через {risk.plural(len(mids), 'знакомого', 'знакомых', 'знакомых')}: каждый по просьбе отправил деньги дальше" if len(mids) > 1
           else f"через знакомого: {b} по просьбе отправил деньги дальше")
    return f"{a} хотел передать {risk.tenge(D.amt[f.first])} на {end} и сделал это {way}", " ".join(asks)


def circle(f):
    D, a = f.D, f.src[0]
    back = max((i for i in f.ids if D.dst[i] == a), default=f.last)
    share = D.amt[back] / D.amt[f.first]
    if .9 <= share <= 1.001:
        f.good.append(f"вернулась почти вся сумма, {share:.0%}" if share < .9995 else "вернулась вся сумма")
    f.known(); f.carriers(); f.fee(); f.pause(); f.clock()
    if D.src[back] != f.dst[0]:
        f.bad.append(f"деньги ушли к {f.dst[0]}, а вернулись от {D.src[back]}")
    return (f"{a} дал в долг {risk.tenge(D.amt[f.first])}, и через {risk.duration(D.t[back] - D.t[f.first])} долг вернулся через общих знакомых: {risk.tenge(D.amt[back])}",
            f"У владельца {a}: за что ушли {risk.tenge(D.amt[f.first])} {f.when(f.first)} и почему вернулись от {D.src[back]}?")


def fan(f):
    D = f.D
    hub, end = Counter(f.src).most_common(1)[0][0], Counter(f.dst).most_common(1)[0][0]
    parts = [i for i in f.ids if D.src[i] == hub]
    n = len({D.dst[i] for i in parts})
    f.carriers(); f.fee(); f.cash(); f.pause(); f.known(); f.life(end); f.clock()
    if not f.cashed:
        f.stayed(end, f.total(i for i in f.ids if D.dst[i] == end))
    asks = [f"У владельца {hub}: чьи это {risk.tenge(f.total(parts))}, зачем их разделили и кому принадлежит {end}?"]
    if f.src[0] != hub:
        asks.insert(0, f"У владельца {f.src[0]}: сам ли он отправил {risk.tenge(D.amt[f.first])} {f.when(f.first)}?")
    return f"{hub} разделил {risk.tenge(f.total(parts))} на {risk.plural(n, 'счёт', 'счёта', 'счетов')} родных, чтобы уложиться в лимит перевода, и деньги снова собрали на {end}", " ".join(asks)


def collected(f):
    """Общее для двух сборов: (собиравший счёт, взносы, сколько людей)."""
    b = Counter(f.dst).most_common(1)[0][0]
    gave = [i for i in f.ids if f.D.dst[i] == b]
    return b, gave, risk.plural(len({f.D.src[i] for i in gave}), "человек", "человека", "человек")


def collect_out(f):
    D, (b, gave, people) = f.D, collected(f)
    drain = next((i for i in f.ids if D.src[i] == b), f.last)
    f.carriers()
    f.equal(gave, "взносы одинаковые, как в складчину", "взносы разные, а в складчину обычно дают поровну")
    f.known("плательщики и получатель"); f.life(D.dst[drain]); f.cash()
    if not f.cashed:
        f.stayed(D.dst[drain], D.amt[drain])
    return (f"{people} скинулись, {b} собрал {risk.tenge(f.total(gave))} и заплатил за всех: {risk.tenge(D.amt[drain])} на {D.dst[drain]}",
            f"У владельца {b}: на что собирали и кто такой {D.dst[drain]}? У владельца {D.src[gave[0]]}: кто попросил прислать {risk.tenge(D.amt[gave[0]])}?")


def collect(f):
    D, (b, gave, people) = f.D, collected(f)
    f.equal(gave, "взносы одинаковые, как в складчину", "взносы разные, а в складчину обычно дают поровну")
    f.stayed(b, f.total(gave)); f.known("плательщики и получатель"); f.life(b)
    return (f"{people} собрали {risk.tenge(f.total(gave))} на подарок, помощь или общую аренду, а хранит их {b}",
            f"У владельца {b}: на что собирали деньги? У владельца {D.src[gave[0]]}: кто попросил прислать {risk.tenge(D.amt[gave[0]])}?")


def series(f):
    a, n = f.src[0], len(set(f.dst))
    f.clock()
    f.equal(f.ids, "суммы одинаковые, как при выплате")
    f.known(f"{a} и эти получатели"); f.used(); f.city()
    live = sum(len(f.plain(b)) >= 3 for b in set(f.dst))
    if live == n:
        f.good.append("у всех получателей есть и обычные операции")
    start, end = (f.D.df.timestamp[i] for i in (f.first, f.last))
    return (f"владелец {a} сам разослал {risk.tenge(f.total(f.ids))} на {risk.plural(n, 'счёт', 'счёта', 'счетов')}: раздал долги или заплатил работникам",
            f"У владельца {a}: сам ли он отправил {risk.plural(len(f.ids), 'перевод', 'перевода', 'переводов')} {start:%d.%m} с {start:%H:%M} до {end:%H:%M} и кто эти получатели?")


def split(f):
    D, a, b, whole = f.D, f.src[0], f.dst[0], f.total(f.ids)
    top = next((x for x in risk.ROUND_SUMS if x > max(D.amt[i] for i in f.ids)), None)
    f.known(); f.stayed(b, whole); f.life(b); f.clock()
    x = [D.amt[i] for i in f.ids]
    f.bad.insert(0, f"все суммы подобраны под одну границу: от {risk.tenge(min(x)).removesuffix(' ₸')} до {risk.tenge(max(x))}" if min(x) < max(x) else f"все суммы одинаковые, {risk.tenge(x[0])}")
    f.city()
    limit = f"чуть ниже {risk.tenge(top)}" if top else "почти одинаковыми суммами"
    return (f"{a} платил {b} за одну покупку, всего {risk.tenge(whole)}, и разбил её на {risk.plural(len(f.ids), 'часть', 'части', 'частей')} из-за лимита на один перевод",
            f"У владельца {a}: за что платили {b} и почему {risk.plural(len(f.ids), 'раз', 'раза', 'раз')} {limit}?")


def big(f):
    D, i = f.D, max(f.ids, key=lambda i: f.D.amt[i])
    a, b = D.src[i], D.dst[i]
    f.size(i); f.stayed(b, D.amt[i]); f.known(); f.life(b); f.clock(); f.city()
    what = "купил машину или внёс деньги за жильё" if D.amt[i] >= 1_000_000 else "оплатил ремонт, лечение или дорогую технику"
    return f"{a} один раз {what}: {risk.tenge(D.amt[i])}, а {b} это продавец или мастер", f"У владельца {a}: за что {risk.tenge(D.amt[i])} {f.when(i)} и кто такой {b}?"


def travel(f):
    D, (i, j), a = f.D, (f.first, f.last), f.src[0]
    card = all(str(D.df.channel[k]).lower() == "card" for k in (i, j))
    shops = [D.dst[k] in D.shops for k in (i, j)]
    if all(shops):
        f.good.append("обе операции это оплата в магазинах, а не перевод людям")
    for b in dict.fromkeys((D.dst[i], D.dst[j])):
        n = sum(k not in f.inside for k in D.pair[a, b])
        if n:
            f.good.append(f"на {b} с этого счёта платили и в другие дни: {risk.plural(n, 'раз', 'раза', 'раз')}")
    f.used()
    km = risk.distance_km(D.city[i], D.city[j]) if D.city[i] in risk.CITIES and D.city[j] in risk.CITIES else None
    if km:
        f.bad.append(f"между городами {risk.tenge(km).removesuffix(' ₸')} км, а прошло {risk.duration(D.t[j] - D.t[i])}: не успеть даже самолётом")
    top = max((i, j), key=lambda k: D.amt[k])
    rest = [D.amt[k] for k in D.out[a] if k != top]             # как usual() в risk.py: иначе рядом с причинами стояла бы другая обычная сумма
    if len(rest) >= 4 and D.amt[top] >= 2 * np.median(rest):
        f.bad.append(f"одна из сумм, {risk.tenge(D.amt[top])}, выше обычных для счёта {risk.tenge(np.median(rest))}")
    what, late = "картой" if card else "счётом", " Или магазин провёл оплату позже" if any(shops) else ""
    return (f"{what} {a} пользуются двое: одна операция прошла в {D.df.timestamp[i]:%H:%M} ({D.city[i]}), другая в {D.df.timestamp[j]:%H:%M} ({D.city[j]})." + late if late
            else f"{what} {a} пользуются двое: одна операция прошла в {D.df.timestamp[i]:%H:%M} ({D.city[i]}), другая в {D.df.timestamp[j]:%H:%M} ({D.city[j]})",
            f"У владельца {a}: где была {'карта' if card else 'сам клиент'} {f.when(j)} и есть ли доступ к счёту у кого-то ещё?")


def probe(f):
    D, a, b, i, j = f.D, f.src[0], f.dst[0], f.first, f.last
    f.size(j); f.stayed(b, D.amt[j]); f.life(b); f.clock(); f.city()
    return (f"{a} сначала отправил {risk.tenge(D.amt[i])}, чтобы проверить номер счёта, а через {risk.duration(D.t[j] - D.t[i])} всю сумму, {risk.tenge(D.amt[j])}",
            f"У владельца {a}: сам ли он отправил оба перевода, кто такой {b} и за что платёж?")


def other(f):
    D, a, b = f.D, f.src[0], f.dst[0]
    f.size(f.first); f.stayed(b, D.amt[f.first]); f.known(); f.life(b); f.clock(); f.city()
    return f"у перевода {risk.tenge(D.amt[f.first])} с {a} на {b} был обычный повод, которого в файле не видно", f"У владельца {a}: за что {risk.tenge(D.amt[f.first])} {f.when(f.first)} и кто такой {b}?"


KINDS = {"Цепочка посредников": chain, "Круг": circle, "Веер и сбор": fan, "Сбор и вывод": collect_out, "Сбор на один счёт": collect,
         "Серия переводов": series, "Дробление под порог": split, "Необычная сумма": big, "Невозможный переезд": travel}


# ---------- вход ----------
def every(D, cases):
    """Честные версии всех дел, в порядке списка дел. Версия это [(надпись, текст или список доводов), …]."""
    row = {x: i for i, x in enumerate(D.id)}
    groups, links = [sorted(row[x] for x in ids.split()) for ids in cases.transactions], defaultdict(list)
    for number, (kind, ids) in enumerate(zip(cases.case, groups), 1):       # счёт -> [(дело, первый перевод, "получил" или "отправил"), …]
        for name, side, fits in (("получил", D.dst, True), ("отправил", D.src, kind in MOVERS)):
            for a in dict.fromkeys(side[i] for i in ids if fits):
                links[a].append((number, next(i for i in ids if side[i] == a), name))
    busy = {i for ids in groups for i in ids}
    return [build(KINDS.get(kind, other), Facts(D, ids, busy, number, links)) for number, (kind, ids) in enumerate(zip(cases.case, groups), 1)]


def alone(D, i, reasons):
    """То же для тревоги, которая ни в одно дело не вошла. reasons: её причины из risk.py, по главной узнаём, с каким переводом она связана."""
    if reasons.startswith("транзит"):
        a, b = D.src[i], D.dst[i]
        near = lambda j: j != i and abs(D.t[j] - D.t[i]) <= 1 and .9 <= D.amt[max(i, j)] / D.amt[min(i, j)] <= 1.05
        pair = next((j for j in D.out.get(b, []) if j > i and near(j)), None) if f"через {b}:" in reasons else next((j for j in reversed(D.inn.get(a, [])) if j < i and near(j)), None)
        if pair is not None:
            return build(chain, Facts(D, [i, pair]))
    if reasons.startswith("пробный перевод"):
        return build(probe, Facts(D, D.pair[D.src[i], D.dst[i]][:2]))
    return build(big if reasons.startswith("сумма") else other, Facts(D, [i]))


def build(tell, facts):
    story, ask = tell(facts)
    return [(STORY, story), (GOOD, facts.good[:MOST]), (BAD, facts.bad[:MOST]), (ASK, ask)]


def html(version, clean):
    """Версия куском страницы: рассказ, под ним доводы за и против рядом, ниже вопросы. clean: экранирует текст, номера счетов приходят из чужого файла."""
    (_, story), good, bad, (_, ask) = version
    side = lambda title, facts: f"<div><h4>{title}</h4>" + ("<ul>" + "".join(f"<li>{clean(x)}</li>" for x in facts) + "</ul>" if facts else f"<p>{NOTHING[title].capitalize()}</p>") + "</div>"
    return f'<div class="honest"><p><b>{STORY}:</b> {clean(story)}.</p><div class="sides">{side(*good)}{side(*bad)}</div><p><b>{ASK}:</b> {clean(ask)}</p></div>'


def lines(version):
    """Версия строками, для отчёта и консоли."""
    return [f"{title}: {'; '.join(x) or NOTHING[title] if isinstance(x, list) else x}" for title, x in version]


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")                        # в Windows-1251 нет знака ₸: вывод в файл иначе падает
    try:
        df = risk.load(sys.argv[1] if len(sys.argv) > 1 else "transactions.csv")
    except ValueError as e:
        sys.exit(f"Ошибка: {e}")
    D, cases = risk.Data(df), risk.analyze(df)[2]
    for n, (kind, version) in enumerate(zip(cases.case, every(D, cases)), 1):
        print(f"Дело {n}. {kind}", *lines(version), sep="\n  ")
