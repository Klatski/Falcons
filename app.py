"""TRACE Lite: интерфейс для аналитика.

Запуск:  streamlit run app.py
Риск здесь не считаем: оценки даёт только risk.analyze(), поэтому на экране то же, что в results.csv.
Как всё выглядит: look.py, граф: graph.py.
"""
import re
from functools import partial
from pathlib import Path
from types import SimpleNamespace

import streamlit as st

import look
import report
import risk
from graph import COLORS, find, height, render, scene, sign
from report import ACCOUNTS_NOTE

SAMPLE = Path(__file__).with_name("transactions.csv")             # демо-файл организаторов для ссылки «Посмотреть на примере»

OPERATIONS = {                                                  # колонки таблицы, как их видит аналитик
    "transaction_id": "Операция",
    "timestamp": st.column_config.DatetimeColumn("Дата и время", format="DD.MM.YYYY HH:mm:ss"),
    "sender_account": "Отправитель",
    "receiver_account": "Получатель",
    "amount": st.column_config.NumberColumn("Сумма, ₸", format="localized"),
    "channel": "Канал",
    "city": "Город",
    "sender_account_age_days": "Возраст счёта отправителя, дней",
}
RISK = {                                                        # общие колонки трёх таблиц вкладки «Риски»
    "risk_score": st.column_config.NumberColumn("Риск", width=60),
    "level": st.column_config.TextColumn("Уровень", width=80),
}
REASONS = {"reasons": st.column_config.TextColumn("Причины", width=460)}
RISKY_OPERATIONS = RISK | {c: OPERATIONS[c] for c in ("transaction_id", "timestamp", "sender_account", "receiver_account", "amount")} | REASONS
CASES = {"number": st.column_config.NumberColumn("Дело", width=52)} | RISK | {
    "picture": st.column_config.ImageColumn("Ход денег", width=130, help="Точка это счёт, цвет точки его риск. Линия это перевод: чем толще, тем больше сумма. Деньги идут слева направо."),
    "case": "Схема",
    "transfers": "Операций",
    "accounts": "Счетов",
    "amount": st.column_config.NumberColumn("Сумма, ₸", format="localized", help="Цепочка, круг, веер, сбор и вывод: "
                                            "самый крупный перевод. Остальные схемы: сумма всех операций дела."),
    "start": "Начало",
    "duration": "Длилось",
    "reason": st.column_config.TextColumn("Главная причина", width=250),
}
ACCOUNTS = {"account": "Счёт"} | RISK | {
    "role": st.column_config.TextColumn("Роль", width=165),
    "sum_in": st.column_config.NumberColumn("Пришло, ₸", format="localized"),
    "sum_out": st.column_config.NumberColumn("Ушло, ₸", format="localized"),
    "cases": st.column_config.TextColumn("Дела", width=70, help="Номера дел, где есть этот счёт. У магазинов не указываем: в них платят все подряд."),
    "reasons": st.column_config.TextColumn("Причины", width=560),
}
STEPS = {0: "нет", 1: "1 шаг", 2: "2 шага"}
MAX_LINKS = 8                                                   # больше кнопок с делами рядом не ставим


@st.cache_data(show_spinner="Считаем риск…", max_entries=5)
def analyze(df):
    """Один расчёт на файл: щелчки по таблицам его не повторяют. К результату risk.analyze() добавлены только номера дел у счетов и рисунки схем у дел."""
    tx, accounts, cases = risk.analyze(df)
    links = report.account_cases(tx, accounts, cases)
    accounts["cases"] = [", ".join(f"№{n}" for n in links.get(a, [])) for a in accounts.account]
    money, row = SimpleNamespace(src=tx.sender_account.tolist(), dst=tx.receiver_account.tolist(), amt=tx.amount.tolist()), {x: i for i, x in enumerate(tx.transaction_id)}
    levels = dict(zip(accounts.account, accounts.level))
    cases["sign"] = [sign(money, [row[x] for x in ids.split()], levels) for ids in cases.transactions]
    return tx, accounts, cases, links


@st.cache_data(show_spinner=False)
def november():
    """Демо-файл для живой сцены первого экрана: те же оценки и номера дел, что увидит аналитик, когда откроет пример."""
    tx, _, cases = risk.analyze(risk.load(SAMPLE))
    return look.city(tx, cases)


# ---------- что помнит страница: вкладка, выбранный счёт и дело, отметки ----------
def new_file():
    """Другой файл: прежние отметки и выбранные строки к нему не относятся."""
    st.session_state.update(marked=[], file_no=st.session_state.file_no + 1, account=None, scheme=None, operation=None, sample=False)


def open_sample(on):
    """Открыть демо-файл вместо своего или закрыть его."""
    new_file()
    st.session_state.sample = on


def open_picture(key):
    """Щелчок по карточке на первом экране или по переводу на ленте: вкладка «Риски» сразу на том деле, куда он входит."""
    number = st.session_state[key].open
    if number:
        if key == "city":                                       # на первом экране файла ещё нет: карточки из демо-файла
            open_sample(True)
        open_risks(int(number))


def open_risks(number):
    """Переход к делу с другой вкладки: «Риски», список «Дела»."""
    open_case(number)
    state = st.session_state
    state.tab, lists = "Риски", f"lists_{state.file_no}"
    if lists in state:                                          # до первого показа этого файла и так открыт список «Дела»
        state[lists] = state.first_list


def open_case(number):
    """Выбрать дело в списке, будто щёлкнули по его строке."""
    state = st.session_state
    state[f"pick_cases_{state.file_no}"] = {"selection": {"rows": [number - 1]}}
    state.opened += 1


def open_row():
    """Кнопка «Открыть» в строке дела."""
    open_case(st.session_state.open_row.row + 1)


def open_graph(account, scheme=None, operation=None):
    """Переход к счёту на вкладке «Граф». scheme: номер дела или операция, след которой рисуем."""
    st.session_state.update(tab="Граф", account=account, scheme=scheme, operation=operation)


def mark(account):
    """«Отметить для проверки» и обратно. На оценки не влияет."""
    marked = st.session_state.marked
    st.session_state.marked = [a for a in marked if a != account] if account in marked else marked + [account]


# ---------- вкладки ----------

def read_file():
    """Операции из файла: (таблица, имя файла, ошибка). Без файла всё пустое."""
    file = st.session_state.get("file")
    source = SAMPLE if file is None and st.session_state.sample else file
    if source is None:
        return None, "", ""
    try:
        return risk.load(source), source.name, ""
    except ValueError as e:
        return None, source.name, f"Файл «{source.name}» не загружен. {e}"


def upload(label="CSV-файл с операциями"):
    st.file_uploader(label, type="csv", key="file", on_change=new_file)


def first_screen(error):
    """Вкладка «Данные», пока файла нет: загрузка, а за ней живая сцена из демо-файла."""
    if SAMPLE.exists():
        look.CITY(key="city", data=november(), on_open_change=partial(open_picture, "city"))
    with st.container(key="hero"):
        look.hero()
        upload()
        if error:
            st.error(error)
        with st.container(horizontal=True, vertical_alignment="center", key="sample"):
            if SAMPLE.exists():
                st.markdown("Нет файла под рукой?", width="content")
                st.button("Посмотреть на примере", key="demo", type="tertiary", on_click=open_sample, args=(True,))
            with st.popover("Какие нужны колонки", type="tertiary"):
                st.markdown("В файле должны быть колонки:\n" + "\n".join(f"- `{c}`" for c in risk.COLUMNS))


def data_tab(df, name, tx, cases):
    """Вкладка «Данные», когда файл загружен: лента всех переводов, итоги и таблица."""
    high = int((tx.level == "высокий").sum())
    left, right = st.columns([3, 2], gap="large", vertical_alignment="center")
    with left:
        look.top(f"{look.number(len(df))} {risk.plural(len(df), 'операция', 'операции', 'операций').split()[1]}. " + (f"Проверить первыми {high}" if high else "Высокого риска нет"),
                 f"{name}, {look.period(df.timestamp)}")
    with right:
        upload("CSV-файл с операциями" if st.session_state.get("file") else "Открыт пример. Загрузите свой файл")
        if st.session_state.sample:
            st.button("Закрыть пример", key="demo", type="tertiary", on_click=open_sample, args=(False,))
    line = f"timeline_{st.session_state.file_no}"
    look.timeline(tx, cases, line, partial(open_picture, line))
    left, middle, right = st.columns(3)
    left.metric("Операций", len(df), format="localized")
    middle.metric("Счетов", len(set(df.sender_account) | set(df.receiver_account)), format="localized")
    right.metric("Общая сумма", risk.tenge(df.amount.sum()))
    st.dataframe(df, column_config=OPERATIONS, hide_index=True)


def show(table, columns, height=None, **options):
    """Таблица с оценками. Колонки и их порядок берём из columns, цвета риска те же, что на графе.
    До 15 строк таблица видна целиком, дальше с прокруткой."""
    table = table[list(columns)].copy()
    text = next(c for c in columns if c.startswith("reason"))
    table[text] = [look.solid(x) for x in table[text]]
    height = height or ("content" if len(table) <= 15 else 600)
    if len(table) <= 5000:                                      # раскраска длинных таблиц замедляет страницу
        table = table.style.apply(lambda row: [f"color: {COLORS[row.level]}" if c in ("risk_score", "level") else f"color: {look.LINK}" if c == "open" else "" for c in row.index], axis=1)
    return st.dataframe(table, column_config=columns, hide_index=True, height=height,
                        row_height=68, **options)               # длинный текст переносится, только если строка выше 64


def pick(table, columns, key, height=None):
    """Таблица, где выбирают одну строку щелчком в любом её месте. Возвращает её или None."""
    key = f"pick_{key}_{st.session_state.file_no}"
    rows = show(table, columns, height, key=key, on_select=partial(whole_row, key), selection_mode=["single-row", "single-cell"]).selection.rows
    st.session_state[f"was_{key}"] = list(rows)
    return table.iloc[rows[0]] if rows and rows[0] < len(table) else None


def whole_row(key):
    """Streamlit сам выбирает строку только квадратиком слева, а щелчок по ячейке выбирает ячейку: переводим его на всю строку.
    Ячейка остаётся в ответе и после щелчка по квадратику, поэтому сначала смотрим, не поменялись ли строки."""
    chosen = st.session_state[key].selection
    rows = list(chosen.rows)
    if chosen.cells and rows == st.session_state.get(f"was_{key}", []):
        rows = [chosen.cells[0][0]]
    st.session_state[key] = {"selection": {"rows": rows}}


def accounts_view(table, key, scheme=None):
    """Счета с причинами и кнопка, которая открывает выбранный счёт на графе."""
    st.caption(ACCOUNTS_NOTE)
    place = st.container()                                      # кнопка стоит над таблицей, а счёт узнаём из таблицы
    row = pick(table, ACCOUNTS, key)
    place.button("Выберите счёт в таблице, чтобы открыть его на графе" if row is None else f"Открыть {row.account} на графе",
                 key=f"open_{key}", type="primary", disabled=row is None, on_click=open_graph,
                 args=(None if row is None else row.account, scheme))


def links_view(text, found, key, on_click):
    """«Этот счёт есть ещё в деле №…». found: номер дела -> надпись на кнопке, которая его открывает."""
    place = st.container(horizontal=True, vertical_alignment="center", gap="small")
    place.markdown(text, width="content")
    for number in list(found)[:MAX_LINKS]:
        place.button(found[number], key=f"{key}_{number}", on_click=on_click, args=(number,))
    if len(found) > MAX_LINKS:
        place.caption(f"и ещё в {risk.plural(len(found) - MAX_LINKS, 'деле', 'делах', 'делах')}, номера в колонке «Дела»", width="content")


def download(label, name, data, key):
    """Кнопка «Скачать отчёт». Страницу она не перерисовывает."""
    st.download_button(label, data, file_name=re.sub(r'[\\/:*?"<>|]', "_", name) + ".csv", mime="text/csv", key=key, on_click="ignore",
                       help="Таблица CSV, открывается в Excel. Внутри риск, причины, номера операций, суммы, время и счета.")


def cases_view(tx, accounts, cases, links):
    """Список дел, под ним выбранное дело: схема, операции и счета. Граф дела на вкладке «Граф»."""
    if cases.empty:
        st.info("Подозрительных схем в файле не нашлось. Оценки всех операций смотрите на вкладке «Операции».")
        return
    operations = tx.set_index("transaction_id", drop=False)
    top = [operations.risk_score[ids.split()].idxmax() for ids in cases.transactions]     # самая рискованная операция дела
    cases = cases.assign(number=range(1, len(cases) + 1), level=cases.risk_score.map(risk.level),
                         reason=[text.split("; ")[0] for text in operations.reasons[top]], picture=[look.picture(x) for x in cases.sign], open="Открыть")
    st.caption("Дело это одна схема. Нажмите на строку, чтобы открыть дело.")
    state = st.session_state
    case = pick(cases, CASES | {"open": st.column_config.ButtonColumn("", width=90, type="tertiary", key="open_row", on_click=open_row)}, "cases", height=400)
    with st.container(key="chosen"):
        look.reveal("" if case is None else f"{state.opened} {case.number}")
        if case is None:
            look.empty("Выберите дело в списке", "Здесь откроются его операции по порядку времени, счета с причинами и отчёт. Отсюда же можно перейти к графу дела.")
            return
        number = int(case.number)
        look.top(f"Дело {number}. {case.case}", report.SCHEMES.get(case.case, ""), "h2", case.sign)
        facts = (("Риск", int(case.risk_score)), ("Сумма", risk.tenge(case.amount)), ("Операций", int(case.transfers)), ("Счетов", int(case.accounts)), ("Длилось", case.duration))
        for place, (name, value) in zip(st.columns([2, 3, 2, 2, 3]), facts):
            place.metric(name, value, help=CASES["amount"]["help"] if name == "Сумма" else None)
        inside = operations.loc[case.transactions.split()]
        members = accounts[accounts.account.isin({*inside.sender_account, *inside.receiver_account})]
        with st.container(horizontal=True, gap="small"):
            st.button(f"Показать дело {number} на графе", key="case_graph", type="primary", on_click=open_graph, args=(members.account.iloc[0], number))
            download(f"Скачать отчёт по делу {number}", f"Отчёт по делу {number}", key="report_case",
                     data=report.case_report(number, cases, inside, members, links, state.marked, state.source))
    near = {n: f"Дело {n}: {', '.join(a[:3])}{' и другие' if len(a) > 3 else ''}"
            for n, a in report.related_cases(number, members.account, links).items()}
    if near:
        links_view("Счета этого дела есть ещё в других делах:", near, f"case_{number}_to", open_case)
    else:
        st.caption("Счета этого дела в других делах не встречаются. Магазины не считаем.")
    st.markdown("### Операции дела по порядку времени")
    show(inside, RISKY_OPERATIONS)
    st.markdown("### Счета дела")
    marked = [a for a in members.account if a in state.marked]
    if marked:
        st.caption("Уже отмечены для проверки: " + ", ".join(marked))
    accounts_view(members, f"case_{number}", number)


def operations_view(tx, cases):
    """Все операции. От выбранной можно перейти к отправителю или получателю на графе."""
    high, middle = sum(tx.level == "высокий"), sum(tx.level == "средний")
    st.caption(f"Высокий риск: {high}, средний: {middle}. При равном риске выше та операция, где сумма больше.")
    left, right, _ = st.columns([2, 2, 1])
    row = pick(tx.sort_values(["risk_score", "amount"], ascending=False, kind="stable"), RISKY_OPERATIONS, "operations")
    for place, side, name in ((left, "sender_account", "отправителя"), (right, "receiver_account", "получателя")):
        if row is None:
            place.button(f"Выберите операцию, чтобы открыть {name} на графе", key=f"open_{side}", disabled=True)
            continue
        case = next((n for n, ids in enumerate(cases.transactions, 1) if row.transaction_id in ids.split()), None)
        place.button(f"Открыть {name} {row[side]} на графе", key=f"open_{side}", type="primary", on_click=open_graph,
                     args=(row[side], case or row.transaction_id, row.transaction_id))


def marked_view(accounts):
    """Счета, которые аналитик отметил на вкладке «Граф»."""
    marked = st.session_state.marked
    if not marked:
        st.info("Пока ничего не отмечено. Откройте счёт на вкладке «Граф» и нажмите «Отметить для проверки».")
        return
    st.caption("Отметка это заметка аналитика, на оценку риска она не влияет. Список хранится, пока открыта страница и не загружен другой файл.")
    accounts_view(accounts[accounts.account.isin(marked)], f"marked_{len(marked)}")


def risks_tab(tx, accounts, cases, links):
    """Вкладка «Риски»: дела, операции и счета, самые рискованные сверху."""
    st.info("Оценка риска подсказывает, что проверить в первую очередь. Это не обвинение: система может ошибаться, решение принимает человек.")
    look.share(tx)
    st.space("small")
    names = [f"Дела ({len(cases)})", f"Операции ({len(tx)})", f"Счета ({len(accounts)})", "Отмеченные"]
    st.session_state.first_list = names[0]
    by_case, by_operation, by_account, by_mark = st.tabs(names, key=f"lists_{st.session_state.file_no}", on_change="rerun")
    with by_case:
        cases_view(tx, accounts, cases, links)
    with by_operation:
        operations_view(tx, cases)
    with by_account:
        accounts_view(accounts, "accounts")
    with by_mark:
        marked_view(accounts)


def graph_tab(D, tx, accounts, cases, links, visible):
    """Вкладка «Граф»: выбранный счёт, его дело или след денег, соседи и отметка для проверки.
    Поля выбора рисуем всегда, иначе Streamlit их забудет. Сам граф только на открытой вкладке: в скрытой он не знает своего размера."""
    state = st.session_state
    if state.get("account") not in set(accounts.account):
        state.account = accounts.account[0]                     # пока ничего не выбрано: самый рискованный счёт
    left, middle, right, _ = st.columns([4, 4, 3, 1])                # справа пусто: там всплывает панель таблицы
    names = {a: f"{a}, риск {score}, {role}" for a, score, role in zip(accounts.account, accounts.risk_score, accounts.role)}
    account = left.selectbox("Счёт", list(names), key="account", format_func=names.get)
    own = {D.id[i] for i in D.out.get(account, []) + D.inn.get(account, [])}
    operation = state.get("operation") if state.get("operation") in own else D.id[find(D, tx, account)]
    schemes = [n for n, ids in enumerate(cases.transactions, 1) if own & set(ids.split())] + [operation]
    if state.get("scheme") not in schemes:
        state.scheme = schemes[0]
    scheme = middle.selectbox("Что показать", schemes, key="scheme", format_func=lambda x: f"След денег операции {x}"
                              if isinstance(x, str) else f"Дело {x}. {cases.case[x - 1]}")
    steps = right.radio("Соседи счёта", list(STEPS), index=1, key="steps", format_func=STEPS.get, horizontal=True)
    row = accounts[accounts.account == account]
    look.person(row.iloc[0], ACCOUNTS_NOTE)
    near = {n: f"Дело {n}. {cases.case[n - 1]}" for n in links.get(account, []) if n != scheme}
    if near:
        links_view(f"{account} есть {'в деле' if isinstance(scheme, str) else 'ещё в деле'}:", near, "graph_to", partial(open_graph, account))
    marked = account in state.marked
    with st.container(horizontal=True, vertical_alignment="center", gap="small", key="actions"):
        st.button("Снять отметку" if marked else "Отметить для проверки", key="mark", on_click=mark, args=(account,),
                  type="secondary" if marked else "primary", width=210)
        download(f"Скачать отчёт по счёту {account}", f"Отчёт по счёту {account}", key="report_account",
                 data=report.account_report(row.iloc[0], tx, accounts, cases, links, state.marked, state.source))
        if not isinstance(scheme, str):
            st.button(f"Операции и счета дела {scheme}", key="to_case", on_click=open_risks, args=(scheme,))
        if marked:
            st.markdown(f"**{account} отмечен для проверки.** Он в списке «Отмеченные» на вкладке «Риски».")
    if visible:
        case = None if isinstance(scheme, str) else cases.transactions[scheme - 1]
        start = D.id.index(case.split()[0] if case else scheme)
        title = f"Дело {scheme}. {cases.case[scheme - 1]}" if case else f"След денег операции {scheme}"
        picture = scene(D, tx, accounts, start, case=case, account=account, steps=steps, title=title)
        look.frame(render(picture), height(picture), f"Граф счёта {account}. {picture['title']}. {picture['note']}")
        st.caption("Выбранный счёт в светлой рамке. Наведите мышь на счёт или ленту, чтобы увидеть причины. Граф можно двигать мышью, масштаб меняют кнопки в углу или колесо с Ctrl."
                   + (" Белую метку на шкале времени можно вести мышью: граф покажет, куда деньги дошли к этой минуте." if len(picture["flows"]) > 1 else ""))


st.set_page_config(page_title="TRACE Lite", page_icon=str(Path(__file__).with_name("static") / "icon.png"), layout="wide")
for name, value in {"marked": [], "file_no": 0, "opened": 0, "sample": False}.items():
    st.session_state.setdefault(name, value)
df, st.session_state.source, error = read_file()
look.style(photo=df is None and (st.session_state.get("tab", "Данные") != "Данные" or not SAMPLE.exists()))
look.brand()
data, risks, graph = st.tabs(["Данные", "Риски", "Граф"], key="tab", on_change="rerun")
if df is None:
    with data:
        first_screen(error)
    for place in (risks, graph):
        place.info("Сначала загрузите файл на вкладке «Данные».")
else:
    with data:
        result = analyze(df)
        data_tab(df, st.session_state.source, result[0], result[2])
    D = risk.Data(df)
    with risks:
        risks_tab(*result)
    with graph:
        graph_tab(D, *result, visible=graph.open)
