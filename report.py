"""TRACE Lite: связанные дела и отчёт для аналитика.

Риск здесь не считаем: все оценки, роли и причины берём из результата risk.analyze().
Отчёт это CSV для Excel. Кодировка UTF-16 и табуляция выбраны нарочно: такой файл Excel сам делит на столбцы
при любых настройках Windows, и кириллица со знаком ₸ не портятся. С запятой или «;» это зависит от страны в настройках.
"""
import csv
import io
from collections import defaultdict

import risk

NOTE = ("Оценка риска это подсказка, что проверить в первую очередь, а не обвинение.",
        "Система может ошибаться, решение принимает человек.")
ACCOUNTS_NOTE = ("Причины взяты из самой рискованной операции счёта, а если счёт есть в нескольких делах, то из двух. "
                 "Обычная сумма в них относится к отправителю операции.")
SHOP = "похож на магазин"
SCHEMES = {                                                     # что значит название дела, простыми словами
    "Цепочка посредников": "Деньги прошли через несколько счетов подряд: каждый получал их и вскоре отправлял дальше.",
    "Круг": "Деньги прошли через несколько счетов и вернулись туда, откуда ушли.",
    "Веер и сбор": "Деньги разошлись с одного счёта по нескольким и снова сошлись на одном.",
    "Сбор и вывод": "Много людей перевели деньги на один счёт, и собранное ушло дальше одним переводом.",
    "Сбор на один счёт": "Необычно много людей за короткое время перевели деньги на один счёт.",
    "Серия переводов": "С одного счёта за несколько минут ушли переводы на разные счета.",
    "Дробление под порог": "Несколько переводов одному получателю, и каждый чуть меньше круглой суммы.",
    "Необычная сумма": "Перевод намного больше обычного для этого счёта или для всего файла. Схемы здесь не видно.",
    "Невозможный переезд": "Две операции одного счёта в разных городах, а доехать между ними за это время нельзя.",
}
# Такая же картина бывает и у честных людей: (как это могло выйти, что спросить). Это повод для разговора, а не вывод из данных
HONEST = {
    "Цепочка посредников": ("родственник получил деньги и сразу переслал их другому", "за что был каждый перевод"),
    "Круг": ("деньги ходят внутри семьи или вернулся долг через общего знакомого", "почему деньги вернулись на первый счёт"),
    "Веер и сбор": ("большую сумму разделили между родными, чтобы уложиться в лимит перевода, и снова собрали", "зачем понадобилось делить сумму"),
    "Сбор и вывод": ("друзья скинулись, а один заплатил за всех", "на что собирали и кому заплатили"),
    "Сбор на один счёт": ("люди собирают на подарок, помощь или общую аренду", "на что собирали деньги"),
    "Серия переводов": ("предприниматель платит сотрудникам со своего обычного счёта", "сам ли клиент отправил эти переводы"),
    "Дробление под порог": ("банк ограничивает сумму одного перевода, и платёж разбили на части", "за что платили и почему частями"),
    "Необычная сумма": ("человек купил машину, оплатил ремонт или лечение", "за что был платёж"),
    "Невозможный переезд": ("картой пользуются двое или магазин провёл оплату позже", "где была карта в это время"),
    # с маленькой буквы: тревога без дела, ключ это начало её главной причины
    "транзит": ("родственник попросил передать деньги дальше", "за что был каждый перевод"),
    "пробный перевод": ("человек сначала проверил, что счёт верный, а потом отправил всю сумму", "кто получатель и за что платёж"),
    "сумма": ("человек купил машину, оплатил ремонт или лечение", "за что был платёж"),
}


# ---------- связанные дела ----------
def account_cases(tx, accounts, cases):
    """Счёт -> номера дел, где он есть. Номер дела это его место в списке дел.
    Магазины пропускаем: в них платят все подряд, и общий магазин дела не связывает."""
    shops = set(accounts.account[accounts.role == SHOP])
    sides = dict(zip(tx.transaction_id, zip(tx.sender_account, tx.receiver_account)))
    found = defaultdict(list)
    for number, ids in enumerate(cases.transactions, 1):
        for account in {a for x in ids.split() for a in sides[x]} - shops:
            found[account].append(number)
    return dict(found)


def related_cases(number, members, links):
    """Другие дела с теми же счетами: номер дела -> общие счета. Сами дела не объединяем."""
    found = defaultdict(list)
    for account in members:
        for other in links.get(account, []):
            if other != number:
                found[other].append(account)
    return dict(sorted(found.items()))


def groups(links):
    """Группы дел, связанных общими счетами: номер дела -> номера всех дел его группы. Дел без общих счетов здесь нет.
    Это связные части графа: если общий счёт есть у дел 5 и 8, а другой у дел 8 и 12, все три дела в одной группе."""
    found = {}
    for numbers in links.values():
        if len(numbers) > 1:
            whole = set(numbers).union(*(found.get(n, ()) for n in numbers))
            found.update(dict.fromkeys(whole, whole))
    return {n: tuple(sorted(whole)) for n, whole in found.items()}


# ---------- отчёт ----------
def cell(x):
    """Номер из файла как текст. Иначе Excel превратит 00123 в 123, а текст с «=» в начале посчитает формулой."""
    x = str(x)
    return '="' + x.replace('"', '""') + '"' if x[:1].isdigit() or x[:1] in tuple("=+-@") else x


def money(x):
    """Сумма числом, чтобы её можно было сложить в Excel. Тиыны пишем через запятую, как в русской Windows."""
    return int(x) if x == int(x) else f"{x:.2f}".replace(".", ",")


def moment(t):
    """Запятая нужна: дату без неё Excel в узком столбце показывает решётками."""
    return f"{t:%d.%m.%Y, %H:%M:%S}"


def build(title, facts, operations, members_title, members, links):
    """Собирает файл: заголовок, пояснения по одному на строке, таблица операций, таблица счетов."""
    rows = [[title], *([x] for x in NOTE), [], *([x] for x in facts), []]
    rows += [["Операции по порядку времени"],
             ["Операция", "Дата и время", "Отправитель", "Получатель", "Сумма, ₸", "Канал", "Город", "Риск", "Уровень", "Причины"]]
    rows += [[cell(x.transaction_id), moment(x.timestamp), cell(x.sender_account), cell(x.receiver_account), money(x.amount),
              cell(x.channel), cell(x.city), x.risk_score, x.level, x.reasons] for x in operations.itertuples()]
    rows += [[], [members_title], [ACCOUNTS_NOTE], ["Счёт", "Риск", "Уровень", "Роль", "Пришло, ₸", "Ушло, ₸", "Дела", "Причины"]]
    rows += [[cell(x.account), x.risk_score, x.level, x.role, money(x.sum_in), money(x.sum_out),
              ", ".join(f"№{n}" for n in links.get(x.account, [])), x.reasons] for x in members.itertuples()]
    file = io.StringIO()
    csv.writer(file, delimiter="\t", lineterminator="\r\n").writerows(rows)
    return ("\ufeff" + file.getvalue()).encode("utf-16-le")


def honest(what):
    """Две надписи: как это могло быть честно и что спросить у клиента. what: схема дела или причины тревоги, которая ни в одно дело не вошла."""
    story, ask = next((x for key, x in HONEST.items() if what.startswith(key)), ("был обычный повод, которого не видно в файле", "за что были переводы"))
    return [("Как это могло быть честно", story), ("Что спросить у клиента", ask)]


def why(reasons):
    return [f"Причина {k}: {text}" for k, text in enumerate(reasons.split("; "), 1)]


def case_report(number, cases, operations, members, links, marked, source):
    """Отчёт по делу. operations и members: операции и счета этого дела, marked: счета, которые отметил аналитик."""
    case = cases.iloc[number - 1]
    top = operations.loc[operations.risk_score.idxmax()]
    first, last = operations.timestamp.min(), operations.timestamp.max()
    amount = "самый крупный перевод" if case.amount == operations.amount.max() else "все операции дела вместе"
    near = related_cases(number, members.account, links)
    checked = [a for a in members.account if a in marked]
    facts = [
        f"Файл с операциями: {source}",
        f"Схема: {case.case}. {SCHEMES.get(case.case, '')}",
        f"Риск дела: {case.risk_score} из 100, {risk.level(case.risk_score)}",
        f"Сумма: {risk.tenge(case.amount)}, это {amount}" if len(operations) > 1 else f"Сумма: {risk.tenge(case.amount)}",
        f"Операций: {len(operations)}, счетов: {len(members)}",
        f"Начало: {moment(first)}" + (f". Конец: {moment(last)}. Длилось: {case.duration}" if len(operations) > 1 else ""),
        f"Самая рискованная операция: {top.transaction_id}", *why(top.reasons),
        *(f"{title}: {text}" for title, text in honest(case.case)),
        *(f"Связано с делом №{n} ({cases.case[n - 1]}), общие счета: {', '.join(a)}" for n, a in near.items()),
        *([] if near else ["Связанных дел нет. Общие магазины не считаем"]),
        "Отмечены для проверки: " + (", ".join(checked) or "пока нет"),
    ]
    return build(f"Отчёт по делу №{number}", facts, operations, "Счета дела", members, links)


def account_report(row, tx, accounts, cases, links, marked, source):
    """Отчёт по счёту. row: его строка из accounts."""
    operations = tx[(tx.sender_account == row.account) | (tx.receiver_account == row.account)]
    others = accounts[accounts.account.isin({*operations.sender_account, *operations.receiver_account} - {row.account})]
    own, inside = set(operations.transaction_id), []
    for n in links.get(row.account, []):
        ids = [x for x in cases.transactions[n - 1].split() if x in own]
        inside.append(f"Есть в деле №{n} ({cases.case[n - 1]}), операции счёта: {', '.join(ids)}")
    facts = [
        f"Файл с операциями: {source}",
        f"Роль: {row.role}",
        f"Риск счёта: {row.risk_score} из 100, {row.level}", *why(row.reasons),
        f"Пришло: {risk.tenge(row.sum_in)}, операций: {row.n_in}. Ушло: {risk.tenge(row.sum_out)}, операций: {row.n_out}",
        *(inside or ["Счёт похож на магазин, поэтому дела с ним не перечисляем" if row.role == SHOP else "В делах этого счёта нет"]),
        "Отмечен для проверки: " + ("да" if row.account in marked else "нет"),
    ]
    return build(f"Отчёт по счёту {row.account}", facts, operations, "С кем были переводы", others, links)
