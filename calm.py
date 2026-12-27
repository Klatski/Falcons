"""TRACE Lite: «Почему не тревога». Объяснение для операций и счетов с низким риском.

Оценки здесь не меняются, их ставит только risk.analyze(). Для спокойной операции risk.py пишет одну общую фразу,
а здесь она заменяется фактами из файла, которые можно проверить: магазин, постоянный получатель, обычная сумма, деньги остались на месте.
"""
from bisect import bisect_right

import numpy as np

import risk

USUAL = "сумма, время и получатель обычные"                     # общая фраза risk.py, когда признаков риска нет
STAY = 48                                                       # часов: сколько смотрим, не ушли ли деньги дальше


def facts(D, i, own, end):
    """Факты в пользу операции i, сначала самые понятные. own: медиана сумм отправителя или None, если операций мало."""
    a, b, found = D.src[i], D.dst[i], []
    if i in D.payout:
        people = len({D.dst[j] for j in D.out[a] if abs(D.t[j] - D.t[i]) <= 1})
        found.append(f"похоже на зарплату: {risk.plural(people, 'получатель', 'получателя', 'получателей')} за час, днём")
    if b in D.shops:
        found.append(f"получатель похож на магазин: ему платили {risk.plural(len({D.src[j] for j in D.inn[b]}), 'человек', 'человека', 'человек')} в разные дни")
    before = bisect_right(D.pair[a, b], i) - 1
    if before:
        found.append(f"этому получателю уже платили: {risk.plural(before, 'перевод', 'перевода', 'переводов')} раньше")
    usual, where = (own, "обычная для счёта") if own else (D.median, "обычная для файла")
    if D.amt[i] <= 1.5 * usual:
        found.append(f"сумма {where}: {risk.tenge(D.amt[i])}, обычно около {risk.tenge(usual)}")
    elif D.amt[i] < 3 * usual:
        found.append(f"сумма {risk.tenge(D.amt[i])} выше обычных {risk.tenge(usual)}, но меньше чем в 3 раза")
    if b not in D.shops and end - D.t[i] >= STAY:               # в последние двое суток файла этого ещё не знаем
        sent = D.out.get(b, [])
        k = bisect_right(sent, i)
        if k == len(sent) or D.t[sent[k]] - D.t[i] > STAY:
            found.append("деньги остались у получателя: за двое суток он ничего не отправил")
    return found


def explain(D, tx, accounts):
    """Причины для таблиц и графа: у низкого риска пишем, почему это не тревога. Возвращает (причины операций, причины счетов)."""
    own = {a: float(np.median(D.amt[L])) if len(L) >= 5 else None for a, L in D.out.items()}
    end, reasons = float(D.t[-1]), tx.reasons.tolist()
    for i in np.flatnonzero((tx.level == "низкий").to_numpy()):
        good = facts(D, i, own[D.src[i]], end)
        weak = [x for x in reasons[i].split("; ") if x != USUAL and not ("массовую выплату" in x and i in D.payout)]
        reasons[i] = "; ".join(good[:2 if weak else 3] + ([f"слабый признак, одного его для тревоги мало: {weak[0]}"] if weak else [])) or reasons[i]
    texts = accounts.reasons.tolist()
    for k, x in enumerate(accounts.itertuples()):
        if x.level == "низкий" and x.account not in D.shops:    # у магазина своё объяснение, оно уже понятное
            count = x.n_in + x.n_out
            texts[k] = f"у {'единственной операции' if count == 1 else f'всех операций счёта ({count})'} низкий риск; деньги не проходили через счёт по подозрительной схеме"
    return reasons, texts
