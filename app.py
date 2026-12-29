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

import calm
import dossier
import honest
import look
import report
import rescue
import risk
import trick
from graph import COLORS, find, height, render, rescue_words, scene, sign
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
    "scheme": st.column_config.TextColumn("Схема", help="★ это свой признак: в примерах кейса его нет, его добавили мы."),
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
LEVELS = ["Все", "Высокий", "Средний", "Низкий"]
STEPS = {0: "нет", 1: "1 шаг", 2: "2 шага"}
MAX_LINKS = 8                                                   # больше кнопок с делами рядом не ставим
MAX_REASONS = 3                                                 # сколько связей между делами объясняем словами
FIRST = 3                                                       # сколько дел показываем в блоке «Проверить первыми»


@st.cache_data(show_spinner="Считаем риск…", max_entries=5)
def analyze(df):
    """Один расчёт на файл: щелчки по таблицам его не повторяют. К результату risk.analyze() добавлены только номера дел у счетов, след денег между делами, рисунки схем и честные версии у дел и слова «почему не тревога» у низкого риска."""
    tx, accounts, cases = risk.analyze(df)
    tx["reasons"], accounts["reasons"] = calm.explain(risk.Data(df), tx, accounts)
    links = report.account_cases(tx, accounts, cases)
    accounts["cases"] = [", ".join(f"№{n}" for n in links.get(a, [])) for a in accounts.account]
    money, row = SimpleNamespace(src=tx.sender_account.tolist(), dst=tx.receiver_account.tolist(), amt=tx.amount.tolist()), {x: i for i, x in enumerate(tx.transaction_id)}
    levels = dict(zip(accounts.account, accounts.level))
    cases["honest"] = honest.every(risk.Data(df), cases)
    cases["sign"] = [sign(money, [row[x] for x in ids.split()], levels) for ids in cases.transactions]
    return tx, accounts, cases, links, report.bonds(tx, accounts, cases)


@st.cache_data(show_spinner=False)
def november():
    """Демо-файл для живой сцены первого экрана: те же оценки и номера дел, что увидит аналитик, когда откроет пример."""
    tx, _, cases = risk.analyze(risk.load(SAMPLE))
    return look.city(tx, cases)


@st.cache_data(show_spinner="Перематываем дело по минутам…", max_entries=60)
def story(df, kind, ids):
    """Перемотка дела и его окно спасения. df: операции по порядку времени, kind: схема, пустая строка для следа одной операции."""
    D = risk.Data(df)
    steps = rescue.replay(D, ids) if len(ids) > 1 else None         # у одного перевода перематывать нечего
    return steps, rescue.window(D, kind, ids, steps)


@st.cache_data(show_spinner="Считаем цену минуты…", max_entries=5)
def price(df, cases):
    return rescue.price(risk.Data(df), cases)


@st.cache_data(show_spinner=False, max_entries=5)
def first(df, cases):
    return rescue.first(risk.Data(df), cases)


@st.cache_data(show_spinner=False, max_entries=5)
def live(df, _progress):
    """Проверка «каждый перевод сразу». Долгая, поэтому только по кнопке."""
    tx = risk.analyze(df)[0]
    return rescue.live(risk.Data(df), tx, _progress)


@st.cache_data(show_spinner=False)
def trick_file():
    """Копия демо-файла для игры «Обмани нас»."""
    return trick.stage(risk.load(SAMPLE))


@st.cache_data(show_spinner="Система проверяет ваши переводы…", max_entries=100)
def trick_move(way, amount, pause, middles):
    """Один ход игры: итог, переводы игрока с оценками и готовый граф. Загруженный файл и его оценки здесь не участвуют."""
    x = trick.play(trick_file(), way, amount, pause, middles)
    D, tx, accounts, ids = x["D"], x["tx"], x["accounts"], x["ids"]
    tx["reasons"], accounts["reasons"] = calm.explain(D, tx, accounts)
    mine = tx.set_index("transaction_id", drop=False).loc[ids].reset_index(drop=True)
    picture = scene(D, tx, accounts, D.id.index(ids[0]), case=" ".join(ids), title="Ваши переводы")
    changes, why = trick.lesson(way, {"amount": amount, "pause": pause, "middles": middles}, x["helped"])
    return {"verdict": x["verdict"], "scheme": x["scheme"], "top": x["top"], "mine": mine, "changes": changes, "why": why,
            "night": mine.reasons.str.contains("ноч").any(), "html": render(picture), "height": height(picture), "note": picture["note"]}


# ---------- что помнит страница: вкладка, выбранный счёт и дело, отметки ----------
def new_file():
    """Другой файл: прежние отметки и выбранные строки к нему не относятся."""
    st.session_state.update(marked=[], decisions={}, file_no=st.session_state.file_no + 1, account=None, scheme=None, operation=None, sample=False)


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
    """Переход к счёту на вкладке «Граф». scheme: номер дела, номера дел группы или операция, след которой рисуем."""
    st.session_state.update(tab="Граф", account=account, scheme=scheme, operation=operation)


def mark(account):
    """«Отметить для проверки» и обратно. На оценки не влияет."""
    marked = st.session_state.marked
    st.session_state.marked = [a for a in marked if a != account] if account in marked else marked + [account]


def decide(number, keys):
    """Решение и комментарий аналитика по делу. Храним отдельно: поля закрытого дела Streamlit забывает."""
    st.session_state.decisions[number] = tuple(st.session_state.get(k) for k in keys)


TRICK = ("trick_way", "trick_amount", "trick_pause", "trick_middles")


def trick_send(example=None):
    """«Отправить» или готовый пример: запоминаем ход. Пример заодно ставит ползунки."""
    state = st.session_state
    if example:
        state.update(zip(TRICK, trick.EXAMPLES[example]))
    state.move = (state.trick_way or trick.CHAIN, *(state[k] for k in TRICK[1:]))      # способ можно снять щелчком, тогда берём цепочку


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
            st.error(look.plain(error))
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
        look.top(f"{look.number(len(df))} {risk.plural(len(df), 'операция', 'операции', 'операций').split()[1]}. " + (f"Высокий риск у {high}" if high else "Высокого риска нет"),
                 f"{name}, {look.period(df.timestamp)}")
    with right:
        upload("CSV-файл с операциями" if st.session_state.get("file") else "Открыт пример. Загрузите свой файл")
        if st.session_state.sample:
            st.button("Закрыть пример", key="demo", type="tertiary", on_click=open_sample, args=(False,))
    no_time(df)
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


def live_view(df):
    """Кнопка «Сколько тревог были бы лишними» и её ответ. На оценки не влияет."""
    state, key = st.session_state, f"live_{st.session_state.file_no}"
    if len(df) * (len(df) + 1) / 2 > rescue.LIVE_BUDGET:        # большой файл считался бы слишком долго
        return
    place = st.empty()
    if not state.get(key) and place.button("Сколько быстрых тревог окажутся лишними?", key="live", type="tertiary", help="Проверим каждый перевод так, будто следующих ещё не было. Для демо-файла это занимает от одной до трёх минут, зависит от компьютера."):
        bar = place.progress(0.0, "Проверяем переводы по одному…")
        state[key] = live(df, lambda x: bar.progress(x, "Проверяем переводы по одному…"))
    if state.get(key):
        place.empty()
        look.live(state[key])


def no_time(df):
    """Предупреждение о датах без времени: такие операции стоят на 00:00 и выглядят ночными."""
    empty = int((df.timestamp == df.timestamp.dt.normalize()).sum())
    if empty >= max(2, 0.05 * len(df)):
        st.warning(f"У {empty} из {risk.plural(len(df), 'операции', 'операций', 'операций')} в дате нет времени, есть только день. Система считает, что они прошли в 00:00, "
                   "поэтому ночь, паузы и серии переводов посчитаны неверно и лишних тревог будет больше. Лучше загрузить файл, где время указано.")


def accounts_view(table, key, scheme=None, by_role=False):
    """Счета с причинами и кнопка, которая открывает выбранный счёт на графе. by_role: над таблицей можно выбрать роль."""
    st.caption(ACCOUNTS_NOTE)
    if by_role:
        table, n = role_view(table)
        key = f"{key}_{n}"                                      # у каждой роли своя таблица: выбранная строка хранится по номеру и в другой роли указала бы на чужой счёт
    place = st.container()                                      # кнопка стоит над таблицей, а счёт узнаём из таблицы
    row = pick(table, ACCOUNTS, key)
    place.button("Выберите счёт в таблице, чтобы открыть его на графе" if row is None else f"Открыть {look.plain(row.account)} на графе",
                 key=f"open_{key}", type="primary", disabled=row is None, on_click=open_graph,
                 args=(None if row is None else row.account, scheme))


def role_view(accounts):
    """Выбор роли над списком счетов. Роли и сколько в них счетов берём из файла, первыми идут роли самых рискованных. Возвращает (счета этой роли, номер роли), 0 значит все."""
    roles = {"Все": len(accounts)} | accounts.role.value_counts(sort=False).to_dict()
    chosen = st.pills("Показать роль", list(roles), default="Все", key=f"role_{st.session_state.file_no}",
                      format_func=lambda x: f"{x[:1].upper()}{x[1:]} ({roles[x]})") or "Все"
    return (accounts if chosen == "Все" else accounts[accounts.role == chosen]), list(roles).index(chosen)


def links_view(text, found, key, on_click):
    """«Этот счёт есть ещё в деле №…». found: номер дела -> надпись на кнопке, которая его открывает."""
    place = st.container(horizontal=True, vertical_alignment="center", gap="small")
    place.markdown(look.plain(text), width="content")
    for number in list(found)[:MAX_LINKS]:
        place.button(look.plain(found[number]), key=f"{key}_{number}", on_click=on_click, args=(number,))
    if len(found) > MAX_LINKS:
        place.caption(f"и ещё в {risk.plural(len(found) - MAX_LINKS, 'деле', 'делах', 'делах')}, номера в колонке «Дела»", width="content")


def trail(bonds):
    """Почему дела связаны, словами: первые связи и сколько их ещё. bonds: связи из report.bonds()."""
    more = len(bonds) - MAX_REASONS
    return look.solid(look.plain(". ".join(x[3] for x in bonds[:MAX_REASONS]))) + "." + (f" И ещё связей: {more}." if more > 0 else "")


def download(label, name, data, key):
    """Кнопка «Скачать отчёт». Страницу она не перерисовывает."""
    st.download_button(label, data, file_name=re.sub(r'[\\/:*?"<>|]', "_", name) + ".csv", mime="text/csv", key=key, on_click="ignore",
                       help="Таблица CSV, открывается в Excel. Внутри риск, причины, номера операций, суммы, время и счета.")


def decision_view(number):
    """Решение аналитика по делу: попадает в досье, на оценку риска не влияет. Возвращает (решение, комментарий)."""
    state = st.session_state
    choice, comment = state.decisions.get(number) or (dossier.DECISIONS[0], "")
    keys = [f"{x}_{state.file_no}_{number}" for x in ("choice", "comment")]
    for key, value in zip(keys, (choice or dossier.DECISIONS[0], comment or "")):
        state.setdefault(key, value)
    left, right = st.container(key="decision").columns([3, 2], vertical_alignment="bottom")
    left.segmented_control("Решение аналитика для досье", dossier.DECISIONS, key=keys[0], on_change=decide, args=(number, keys))
    right.text_input("Комментарий для досье", key=keys[1], max_chars=300, placeholder="Например: спросить, знает ли клиент получателя", on_change=decide, args=(number, keys))
    return state[keys[0]] or dossier.DECISIONS[0], state[keys[1]]


def first_view(D, cases):
    """Блок «Проверить первыми» над списком дел. Сам список и номера дел он не меняет."""
    found = first(D.df, cases[["case", "transactions"]])
    if not found:
        st.caption("Среди цепочек, кругов, вееров и сборов с выводом нет дел, где деньги, возможно, ещё на последнем счёте. Начните с верхней строки списка: там самый высокий риск.")
        return
    look.first(len(found), min(len(found), FIRST))
    with st.container(key="first"):
        for x in found[:FIRST]:
            number = x["number"]
            with st.container(horizontal=True, vertical_alignment="center", gap="small", key=f"first_{number}"):
                look.first_case(cases.case[number - 1], x, D.df.timestamp[x["last"]])
                st.button("Открыть", key=f"open_first_{number}", on_click=open_case, args=(number,))


def cases_view(D, tx, accounts, cases, links, bonds):
    """Список дел, под ним выбранное дело: схема, операции и счета. Граф дела на вкладке «Граф»."""
    alone = sum(tx.level[~tx.transaction_id.isin({x for ids in cases.transactions for x in ids.split()})] == "высокий")      # тревоги, которые ни в одно дело не вошли
    if cases.empty:
        st.info("Подозрительных схем в файле не нашлось. " + (
            f"Но у {risk.plural(alone, 'операции', 'операций', 'операций')} высокий риск: начните с них на вкладке «Операции»." if alone else "Оценки всех операций смотрите на вкладке «Операции»."))
        return
    operations = tx.set_index("transaction_id", drop=False)
    top = [operations.risk_score[ids.split()].idxmax() for ids in cases.transactions]     # самая рискованная операция дела
    cases = cases.assign(number=range(1, len(cases) + 1), level=cases.risk_score.map(risk.level),
                         reason=[text.split("; ")[0] for text in operations.reasons[top]], picture=[look.picture(x) for x in cases.sign], scheme=[look.starred(x) for x in cases.case], open="Открыть")
    first_view(D, cases)
    st.caption("Дело это одна схема. Нажмите на строку, чтобы открыть дело." + (
        f" Ещё у {risk.plural(alone, 'операции', 'операций', 'операций')} высокий риск без схемы, они на вкладке «Операции»." if alone else ""))
    state = st.session_state
    case = pick(cases, CASES | {"open": st.column_config.ButtonColumn("", width=90, type="tertiary", key="open_row", on_click=open_row)}, "cases", height=400)
    with st.container(key="chosen"):
        look.reveal("" if case is None else f"{state.opened} {case.number}")
        if case is None:
            look.empty("Выберите дело в списке", "Здесь откроются его операции по порядку времени, счета с причинами и отчёт. Отсюда же можно перейти к графу дела.")
            return
        number = int(case.number)
        ours = " ★ Это свой признак: в примерах кейса его нет, его добавили мы." if case.case in look.OWN else ""
        look.top(f"Дело {number}. {case.scheme}", report.SCHEMES.get(case.case, "") + ours, "h2", case.sign)
        facts = (("Риск", int(case.risk_score)), ("Сумма", risk.tenge(case.amount)), ("Операций", int(case.transfers)), ("Счетов", int(case.accounts)), ("Длилось", case.duration))
        for place, (name, value) in zip(st.columns([2, 3, 2, 2, 3]), facts):
            place.metric(name, value, help=CASES["amount"]["help"] if name == "Сумма" else None)
        inside = operations.loc[case.transactions.split()]
        members = accounts[accounts.account.isin({*inside.sender_account, *inside.receiver_account})]
        with st.container(horizontal=True, gap="small"):
            st.button(f"Показать дело {number} на графе", key="case_graph", type="primary", on_click=open_graph, args=(members.account.iloc[0], number))
            download(f"Скачать отчёт по делу {number}", f"Отчёт по делу {number}", key="report_case",
                     data=report.case_report(number, cases, inside, members, links, bonds, state.marked, state.source))
            place = st.container(width="content")               # досье собираем после решения аналитика, оно ниже
        st.html(look.version(case.honest))                      # другая версия стоит рядом с решением: человек видит её до того, как выберет
        choice, comment = decision_view(number)
        ids = [D.id.index(x) for x in inside.transaction_id]
        saved = story(D.df, case.case, ids)[1]
        with place:
            look.print_button(f"Досье по делу {number} для печати", dossier.page(number, D, cases, inside, members, links, bonds,
                              rescue_words(D, sorted(ids), saved)["whole"] if saved else None, choice, comment, state.source))
    near = {n: f"Дело {n}: {', '.join(a[:3])}{' и другие' if len(a) > 3 else ''}"
            for n, a in report.related_cases(number, members.account, links).items()}
    if near:
        links_view("Счета этого дела есть ещё в других делах:", near, f"case_{number}_to", open_case)
        group = report.groups(bonds).get(number, ())
        own = sorted((x for x in bonds if number in x[:2]), key=lambda x: not {*x[:2]} <= {*group})      # сначала связи внутри группы
        if own:
            with st.container(horizontal=True, vertical_alignment="center", gap="small"):
                if group:                                       # в большую группу дело могло не поместиться, но его связи всё равно показываем
                    st.button("Показать группу на графе", key="group_graph", on_click=open_graph, args=(own[0][2], group))
                st.markdown((f"Дела {', '.join(map(str, group[:-1]))} и {group[-1]}, возможно, связаны. " if group else "") + trail(own))
        else:
            st.caption(f"Общий счёт ещё не доказывает связь. Явного следа денег за {risk.plural(report.NEAR, 'день', 'дня', 'дней')} правило не нашло, но видит оно не всё: сравните дела сами.")
    else:
        st.caption("Счета этого дела в других делах не встречаются. Магазины не считаем.")
    st.markdown("### Операции дела по порядку времени")
    show(inside, RISKY_OPERATIONS)
    st.markdown("### Счета дела")
    marked = [a for a in members.account if a in state.marked]
    if marked:
        st.caption("Уже отмечены для проверки: " + look.plain(", ".join(marked)))
    accounts_view(members, f"case_{number}", number)


def operations_view(D, tx, cases):
    """Все операции. От выбранной можно перейти к отправителю или получателю на графе."""
    high, middle = sum(tx.level == "высокий"), sum(tx.level == "средний")
    st.caption(f"Высокий риск: {high}, средний: {middle}. При равном риске выше та операция, где сумма больше.")
    chosen = st.segmented_control("Показать риск", LEVELS, default=LEVELS[0], key=f"level_{st.session_state.file_no}") or LEVELS[0]
    left, right, _ = st.columns([2, 2, 1])
    why = st.container()                                        # объяснение стоит над таблицей, а операцию узнаём из таблицы
    rows = tx if chosen == LEVELS[0] else tx[tx.level == chosen.lower()]
    row = pick(rows.sort_values(["risk_score", "amount"], ascending=False, kind="stable"), RISKY_OPERATIONS, f"operations_{LEVELS.index(chosen)}")
    with why:
        if row is None:
            look.empty("Выберите операцию в списке", "Здесь появится объяснение: почему это тревога или почему нет.")
        else:
            case = next((n for n, ids in enumerate(cases.transactions, 1) if row.transaction_id in ids.split()), None)
            look.why(row, () if row.level != "высокий" else cases.honest[case - 1] if case else honest.alone(D, D.id.index(row.transaction_id), row.reasons))
    for place, side, name in ((left, "sender_account", "отправителя"), (right, "receiver_account", "получателя")):
        if row is None:
            place.button(f"Выберите операцию, чтобы открыть {name} на графе", key=f"open_{side}", disabled=True)
            continue
        place.button(f"Открыть {name} {look.plain(row[side])} на графе", key=f"open_{side}", type="primary", on_click=open_graph,
                     args=(row[side], case or row.transaction_id, row.transaction_id))


def marked_view(accounts):
    """Счета, которые аналитик отметил на вкладке «Граф»."""
    marked = st.session_state.marked
    if not marked:
        st.info("Пока ничего не отмечено. Откройте счёт на вкладке «Граф» и нажмите «Отметить для проверки».")
        return
    st.caption("Отметка это заметка аналитика, на оценку риска она не влияет. Список хранится, пока открыта страница и не загружен другой файл.")
    accounts_view(accounts[accounts.account.isin(marked)], f"marked_{len(marked)}")


def risks_tab(D, tx, accounts, cases, links, bonds):
    """Вкладка «Риски»: дела, операции и счета, самые рискованные сверху."""
    st.info("Оценка риска подсказывает, что проверить в первую очередь. Это не обвинение: система может ошибаться, решение принимает человек.")
    no_time(tx)
    minute = price(tx[risk.COLUMNS], cases[["case", "transactions"]]) if len(cases) else None
    left, right = st.columns([1, 1], gap="large")
    with left:
        look.share(tx)
    with right.container(gap="xsmall"):                         # свёрнуто в две строки, чтобы список дел был виден сразу
        if minute:
            with st.expander(look.minute_title(minute), key=f"minute_{st.session_state.file_no}"):
                look.minute(minute)
                live_view(tx[risk.COLUMNS])
        with st.expander("**Как считается риск:** признаки, баллы и граница 70", key=f"weights_{st.session_state.file_no}"):
            look.weights(tx.risk_score, cases.case)
    st.space("small")
    names = [f"Дела ({len(cases)})", f"Операции ({len(tx)})", f"Счета ({len(accounts)})", "Отмеченные"]
    st.session_state.first_list = names[0]
    by_case, by_operation, by_account, by_mark = st.tabs(names, key=f"lists_{st.session_state.file_no}", on_change="rerun")
    with by_case:
        cases_view(D, tx, accounts, cases, links, bonds)
    with by_operation:
        operations_view(D, tx, cases)
    with by_account:
        accounts_view(accounts, "accounts", by_role=True)
    with by_mark:
        marked_view(accounts)


def graph_tab(D, tx, accounts, cases, links, bonds, visible):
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
    groups = report.groups(bonds)
    groups = list(dict.fromkeys(groups[n] for n in links.get(account, []) if n in groups))      # группы дел, где есть этот счёт
    schemes = [n for n, ids in enumerate(cases.transactions, 1) if own & set(ids.split())] + groups + [operation]
    if state.get("scheme") not in schemes:
        state.scheme = schemes[0]
    scheme = middle.selectbox("Что показать", schemes, key="scheme", format_func=lambda x: f"След денег операции {x}" if isinstance(x, str)
                              else f"Дело {x}. {cases.case[x - 1]}" if isinstance(x, int) else f"Группа из {risk.plural(len(x), 'дела', 'дел', 'дел')}: {', '.join(map(str, x))}")
    steps = right.radio("Соседи счёта", list(STEPS), index=1, key="steps", format_func=STEPS.get, horizontal=True)
    row = accounts[accounts.account == account]
    look.person(row.iloc[0], ACCOUNTS_NOTE if row.level.iloc[0] != "низкий" else "Причины каждой операции есть на вкладке «Риски», список «Операции».")
    near = {n: f"Дело {n}. {cases.case[n - 1]}" for n in links.get(account, []) if n != scheme}
    if near:
        links_view(f"{account} есть {'ещё ' * isinstance(scheme, int)}в {'деле' if len(near) == 1 else 'делах'}:", near, "graph_to", partial(open_graph, account))
    marked = account in state.marked
    with st.container(horizontal=True, vertical_alignment="center", gap="small", key="actions"):
        st.button("Снять отметку" if marked else "Отметить для проверки", key="mark", on_click=mark, args=(account,),
                  type="secondary" if marked else "primary", width=210)
        download(f"Скачать отчёт по счёту {look.plain(account)}", f"Отчёт по счёту {account}", key="report_account",
                 data=report.account_report(row.iloc[0], tx, accounts, cases, links, state.marked, state.source))
        if isinstance(scheme, int):
            st.button(f"Операции и счета дела {scheme}", key="to_case", on_click=open_risks, args=(scheme,))
        if marked:
            st.markdown(f"**{look.plain(account)} отмечен для проверки.** Он в списке «Отмеченные» на вкладке «Риски».")
    if visible:
        shown = [scheme] if isinstance(scheme, int) else scheme if isinstance(scheme, tuple) else []      # дела на графе: одно, вся группа или ни одного
        case, kind = " ".join(cases.transactions[n - 1] for n in shown), cases.case[scheme - 1] if len(shown) == 1 else ""
        start = min(map(D.id.index, case.split() or [scheme]))
        title = f"Группа связанных дел: {', '.join(map(str, shown))}" if len(shown) > 1 else f"Дело {scheme}. {kind}" if case else f"След денег операции {scheme}"
        picture = scene(D, tx, accounts, start, case=case, account=account, steps=steps, title=title,
                        story=None if len(shown) > 1 else lambda ids: story(D.df, kind, ids))      # у группы перемотки нет: дела идут неделями
        look.frame(render(picture), height(picture), f"Граф счёта {account}. {picture['title']}. {picture['note']}")
        st.caption("Выбранный счёт в светлой рамке. Наведите мышь на счёт или ленту, чтобы увидеть причины. Граф можно двигать мышью или пальцем, масштаб меняют кнопки в углу или колесо с Ctrl."
                   + (" Белую метку на шкале времени можно вести мышью: граф покажет, "
                      + ("где были деньги и что система знала в ту минуту." if picture["past"] else "какие переводы к той минуте уже прошли.") if len(picture["flows"]) > 1 else ""))
        if len(shown) > 1:
            st.caption(f"Почему дела в одной группе. {trail([x for x in bonds if {*x[:2]} <= {*shown}])} Группа подсказывает, что посмотреть вместе, но связь не доказывает.")
        if picture["rescue"]:
            st.caption("Окно спасения это оценка по переводам из файла. Остаток на счёте и снятие наличных в файле не видны, а остановить перевод может только банк.")


def trick_tab(visible):
    """Вкладка «Обмани нас»: человек играет за мошенника на копии демо-файла и видит, где система ошибается."""
    if not SAMPLE.exists():
        st.info("Для игры нужен демо-файл transactions.csv в папке проекта.")
        return
    state = st.session_state
    for key, value in zip(TRICK, next(iter(trick.EXAMPLES.values()))):
        state.setdefault(key, value)
    left, right = st.columns([2, 3], gap="large")
    with left:
        look.section("Попробуйте обмануть систему", "Вы мошенник: надо перевести деньги клиента на свой счёт через посредников. "
                     "Все переводы вымышленные и уходят в копию демо-файла. На ваш файл, оценки и отчёты игра не влияет.")
        with st.form("trick", border=False):
            st.segmented_control("Как отправить", trick.WAYS, key="trick_way")
            st.select_slider("Сумма", trick.AMOUNTS, key="trick_amount", format_func=risk.tenge)
            st.select_slider("Пауза перед каждой пересылкой", trick.PAUSES, key="trick_pause", format_func=trick.wait)
            st.select_slider("Сколько посредников", trick.MIDDLES, key="trick_middles")
            st.form_submit_button("Отправить", type="primary", on_click=trick_send)
        st.caption("Или готовый пример:")
        with st.container(horizontal=True, gap="small"):
            for n, name in enumerate(trick.EXAMPLES):
                st.button(name, key=f"trick_{n}", on_click=trick_send, args=(name,))
    if not visible:
        return
    move = state.get("move")
    with right:
        if not move:
            look.empty("Здесь появится ответ системы", "Поставьте ползунки и нажмите «Отправить». Мы покажем, поймала ли вас система, а если нет, что вам помогло.")
            return
        x = trick_move(*move)
        way, amount, pause, middles = move
        look.trick(x, f"{way}, {risk.tenge(amount)}, пауза {trick.wait(pause)}, посредников: {middles}")
    look.frame(x["html"], x["height"], f"Граф ваших переводов. {x['note']}")
    show(x["mine"], RISKY_OPERATIONS)


st.set_page_config(page_title="TRACE Lite", page_icon=str(Path(__file__).with_name("static") / "icon.png"), layout="wide")
for name, value in {"marked": [], "decisions": {}, "file_no": 0, "opened": 0, "sample": False}.items():
    st.session_state.setdefault(name, value)
df, st.session_state.source, error = read_file()
look.style(photo=df is None and (st.session_state.get("tab", "Данные") in ("Риски", "Граф") or not SAMPLE.exists()))
look.brand()
data, risks, graph, game = st.tabs(["Данные", "Риски", "Граф", "Обмани нас"], key="tab", on_change="rerun")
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
        risks_tab(D, *result)
    with graph:
        graph_tab(D, *result, visible=graph.open)
with game:
    trick_tab(visible=game.open)
