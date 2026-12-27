"""TRACE Lite: интерфейс для аналитика.

Запуск:  streamlit run app.py
Риск здесь не считаем: оценки даёт только risk.analyze(), поэтому на экране то же, что в results.csv.
"""
import re
from functools import partial

import streamlit as st

import report
import risk
from graph import COLORS, draw, find
from report import ACCOUNTS_NOTE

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
CASES = {"number": st.column_config.NumberColumn("Дело", width=60)} | RISK | {
    "case": "Схема",
    "transfers": "Операций",
    "accounts": "Счетов",
    "amount": st.column_config.NumberColumn("Сумма, ₸", format="localized", help="Цепочка, круг, веер, сбор и вывод: "
                                            "самый крупный перевод. Остальные схемы: сумма всех операций дела."),
    "start": "Начало",
    "duration": "Длилось",
    "reason": st.column_config.TextColumn("Главная причина", width=340),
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
    """Один расчёт на файл: щелчки по таблицам его не повторяют. К результату risk.analyze() добавлены только номера дел у счетов."""
    tx, accounts, cases = risk.analyze(df)
    links = report.account_cases(tx, accounts, cases)
    accounts["cases"] = [", ".join(f"№{n}" for n in links.get(a, [])) for a in accounts.account]
    return tx, accounts, cases, links


# ---------- что помнит страница: вкладка, выбранный счёт и дело, отметки ----------
def new_file():
    """Другой файл: прежние отметки и выбранные строки к нему не относятся."""
    st.session_state.update(marked=[], file_no=st.session_state.file_no + 1, account=None, scheme=None, operation=None, case=None)


def open_case(number):
    """Переход к связанному делу. Список дел создаётся заново, и в нём уже выбрана нужная строка."""
    st.session_state.update(case=number, case_no=st.session_state.case_no + 1)


def open_graph(account, scheme=None, operation=None):
    """Переход к счёту на вкладке «Граф». scheme: номер дела или операция, след которой рисуем."""
    st.session_state.update(tab="Граф", account=account, scheme=scheme, operation=operation)


def mark(account):
    """«Отметить для проверки» и обратно. На оценки не влияет."""
    marked = st.session_state.marked
    st.session_state.marked = [a for a in marked if a != account] if account in marked else marked + [account]


# ---------- вкладки ----------

def data_tab():
    """Вкладка «Данные». Возвращает операции из файла или None, если файла нет или он с ошибкой."""
    file = st.file_uploader("CSV-файл с операциями", type="csv", key="file", on_change=new_file)
    if file is None:
        st.info("Выберите файл с операциями. В нём должны быть колонки: " + ", ".join(risk.COLUMNS))
        return None
    try:
        df = risk.load(file)
    except ValueError as e:
        st.error(f"Файл «{file.name}» не загружен. {e}")
        return None
    accounts = set(df.sender_account) | set(df.receiver_account)
    left, middle, right = st.columns(3)
    left.metric("Операций", len(df), format="localized")
    middle.metric("Счетов", len(accounts), format="localized")
    right.metric("Общая сумма", risk.tenge(df.amount.sum()))
    st.dataframe(df, column_config=OPERATIONS, hide_index=True)
    return df


def show(table, columns, height=None, **options):
    """Таблица с оценками. Колонки и их порядок берём из columns, цвета уровней те же, что на графе.
    До 15 строк таблица видна целиком, дальше с прокруткой."""
    table = table[list(columns)].copy()
    text = list(columns)[-1]                                    # последней всегда идёт колонка с причинами
    table[text] = [re.sub(r"(?<=\d) (?=[\d₸])", "\u00a0", x) for x in table[text]]      # сумма не рвётся между строчками
    height = height or ("content" if len(table) <= 15 else 600)
    if len(table) <= 5000:                                      # раскраска длинных таблиц замедляет страницу
        table = table.style.map(lambda x: f"background-color: {COLORS[x]}33", subset=["level"])
    return st.dataframe(table, column_config=columns, hide_index=True, height=height,
                        row_height=68, **options)               # длинный текст переносится, только если строка выше 64


def pick(table, columns, key, **options):
    """Таблица, где выбирают одну строку. Возвращает её или None."""
    rows = show(table, columns, key=f"{key}_{st.session_state.file_no}", on_select="rerun",
                selection_mode="single-row", **options).selection.rows
    return table.iloc[rows[0]] if rows and rows[0] < len(table) else None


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
    """Список дел, под ним операции и счета выбранного дела."""
    if cases.empty:
        st.info("Подозрительных схем в файле не нашлось. Оценки всех операций смотрите на вкладке «Операции».")
        return
    operations = tx.set_index("transaction_id", drop=False)
    top = [operations.risk_score[ids.split()].idxmax() for ids in cases.transactions]     # самая рискованная операция дела
    cases = cases.assign(number=range(1, len(cases) + 1), level=cases.risk_score.map(risk.level),
                         reason=[text.split("; ")[0] for text in operations.reasons[top]])
    st.caption("Дело это одна схема. Выберите дело квадратиком слева, и под списком откроются его операции и счета.")
    state = st.session_state
    case = pick(cases, CASES, f"cases_{state.case_no}", height=400,
                selection_default={"selection": {"rows": [state.case - 1] if state.get("case") else []}})
    case = cases.iloc[0] if case is None else case
    number = int(case.number)
    inside = operations.loc[case.transactions.split()]
    members = accounts[accounts.account.isin({*inside.sender_account, *inside.receiver_account})]
    st.subheader(f"Дело {number}. {case.case}")
    st.markdown(report.SCHEMES.get(case.case, ""))
    near = {n: f"Дело {n}: {', '.join(a[:3])}{' и другие' if len(a) > 3 else ''}"
            for n, a in report.related_cases(number, members.account, links).items()}
    if near:
        links_view("Счета этого дела есть ещё в других делах:", near, f"case_{number}_to", open_case)
    else:
        st.caption("Счета этого дела в других делах не встречаются. Магазины не считаем.")
    download(f"Скачать отчёт по делу {number}", f"Отчёт по делу {number}", key="report_case",
             data=report.case_report(number, cases, inside, members, links, state.marked, state.file.name))
    st.markdown("Операции дела по порядку времени")
    show(inside, RISKY_OPERATIONS)
    st.markdown("Счета дела")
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
    st.caption("Риск от 0 до 100. Низкий 0–39, средний 40–69, высокий 70–100.")
    by_case, by_operation, by_account, by_mark = st.tabs(
        [f"Дела ({len(cases)})", f"Операции ({len(tx)})", f"Счета ({len(accounts)})", "Отмеченные"])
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
    show(row, ACCOUNTS)
    near = {n: f"Дело {n}. {cases.case[n - 1]}" for n in links.get(account, []) if n != scheme}
    if near:
        links_view(f"{account} есть {'в деле' if isinstance(scheme, str) else 'ещё в деле'}:", near, "graph_to", partial(open_graph, account))
    left, middle, right = st.columns([2, 2, 5], vertical_alignment="center")
    marked = account in state.marked
    left.button("Снять отметку" if marked else "Отметить для проверки", key="mark", on_click=mark, args=(account,),
                type="secondary" if marked else "primary", width="stretch")
    if marked:
        right.markdown(f"**{account} отмечен для проверки.** Все отмеченные счета: вкладка «Риски», список «Отмеченные».")
    else:
        right.caption(ACCOUNTS_NOTE)
    with middle:
        download(f"Скачать отчёт по счёту {account}", f"Отчёт по счёту {account}", key="report_account",
                 data=report.account_report(row.iloc[0], tx, accounts, cases, links, state.marked, state.file.name))
    if visible:
        case = None if isinstance(scheme, str) else cases.transactions[scheme - 1]
        start = D.id.index(case.split()[0] if case else scheme)
        st.iframe(draw(D, tx, accounts, start, path=None, case=case, account=account, steps=steps), height=600)
        st.caption("Выбранный счёт обведён тёмным. Наведите мышь на счёт или стрелку, чтобы увидеть причины. Граф можно двигать мышью, масштаб меняют кнопки в углу.")


st.set_page_config(page_title="TRACE Lite", layout="wide")
st.session_state.setdefault("marked", [])
st.session_state.setdefault("file_no", 0)
st.session_state.setdefault("case_no", 0)
st.title("TRACE Lite")
data, risks, graph = st.tabs(["Данные", "Риски", "Граф"], key="tab", on_change="rerun")
with data:
    df = data_tab()
if df is None:
    for place in (risks, graph):
        place.info("Сначала загрузите файл на вкладке «Данные».")
else:
    result = analyze(df)
    with risks:
        risks_tab(*result)
    with graph:
        graph_tab(risk.Data(df), *result, visible=graph.open)
