"""Streamlit UI. All orders and document operations run inside the guest."""
from contextlib import closing
from base64 import b64encode
import os
from pathlib import Path
import re

import streamlit as st

from agent import DATABASE, Desk, answer
from documents import Documents, MAX_UPLOADS
from orders import Orders

ROOT = Path(__file__).resolve().parent
BACKEND = os.environ.get("ORDER_BACKEND", "local")
ISOLATED = os.environ.get("ORDER_ACCESS") == "isolated"
LIVE = BACKEND != "local"
BRAND = """<svg width="37" height="37" viewBox="0 0 40 40" fill="none" aria-hidden="true">
<rect width="40" height="40" rx="12" fill="#185742"/>
<path d="M10 15h18v5c0 5-4 9-9 9s-9-4-9-9zM28 17h1.5a3.5 3.5 0 0 1 0 7h-2.4M9 31h20" stroke="#fffbea" stroke-width="2.1" stroke-linecap="round"/>
<path d="M19 11c0-4 3-6 7-6 0 4-2 6-7 6" fill="#E8B07A"/></svg>"""
ART = """<svg viewBox="0 0 188 130" width="176" height="122" fill="none" aria-hidden="true">
<ellipse cx="93" cy="111" rx="67" ry="7" fill="#E8E8DF"/>
<g stroke="#1B5644" stroke-linejoin="round" stroke-width="2.1">
<path fill="#37765D" d="M35 105L26 44q-1-6 5-6h36l9 9h70q6 0 5 7l-6 51z"/>
<g transform="rotate(-8 80 60)"><rect x="51" y="16" width="73" height="80" rx="5" fill="#FFFEF8"/>
<path d="M63 30h25M63 38h43M63 46h30" stroke="#B1C4B6" stroke-linecap="round" stroke-width="3"/></g>
<g transform="rotate(8 108 53)"><rect x="79" y="13" width="60" height="77" rx="4" fill="#FFFEF8"/>
<path d="M90 27h19M90 36h36M90 44h30" stroke="#9CB6A8" stroke-linecap="round" stroke-width="3"/>
<path d="m116 24 4 4 8-9" stroke="#B75A37" stroke-linecap="round" stroke-width="3"/></g>
<path fill="#BCD5B0" d="M36 103l6-40q1-6 7-6h100q7 0 5 7l-8 39q-1 6-7 6H42q-7 0-6-6z"/>
<path fill="#fffdf5" d="M71 74h46v16H71z"/><path d="M81 82h26" stroke-linecap="round"/>
</g>
<path d="M156 13c1 10 5 12 12 13-9 1-11 5-12 13-1-8-4-12-12-13 9-1 11-4 12-13M32 11c0 7 3 9 8 10-6 1-7 3-8 9-1-6-3-8-9-9 6-1 8-4 9-10" fill="#C46B43"/>
</svg>"""

def graphic(svg):
    svg = svg.replace("<svg ", '<svg xmlns="http://www.w3.org/2000/svg" ', 1)
    return 'url("data:image/svg+xml;base64,' + b64encode(svg.encode()).decode() + '")'


st.set_page_config(page_title="Смена · Заказы", page_icon="☕", layout="wide",
                   initial_sidebar_state="expanded")
styles = (ROOT / 'style.css').read_text().replace('LOGO_URL', graphic(BRAND)).replace('ART_URL', graphic(ART))
st.html(f"<style>{styles}</style>")
state = st.session_state
for key, value in (("chat", []), ("history", []), ("uploads", {}), ("pending", None)):
    if key not in state:
        state[key] = value


def file_label(path):
    name = Path(path).name
    if path.startswith("uploads/"):
        return name
    m = re.fullmatch(r"order-(\d+)\.pdf", name)
    return f"Заявка № {m[1]}" if m else name


def submit(text, attached=None):
    state.pending = (text, attached or [])
    st.rerun()


@st.dialog("Входящая заявка")
def preview(path):
    st.caption(path)
    st.text(files.read_document(path))
    st.download_button("Скачать PDF", files.pdf_bytes(path), file_name=Path(path).name,
                       mime="application/pdf", icon=":material/download:", on_click="ignore")
    if st.button("Разобрать в чате", type="primary", icon=":material/arrow_forward:"):
        submit("Прочитай заявку и выдели заказчика, товар, количество и примечание.", [path])


@st.dialog("Заказы в базе", width="large")
def show_orders():
    with closing(Orders(DATABASE)) as db:
        rows = db.recent(50)
    if not rows:
        st.info("Сохранённых заказов пока нет.")
    for row in rows:
        with st.expander(f"№ {row['id']}  ·  {row['customer']}  ·  {row['item']} × {row['quantity']}"):
            st.text(f"Дата: {row['created_at'][:10]}\nПримечание: {row['note'] or '—'}")


@st.dialog("Как работать с заказами")
def help_panel():
    if LIVE:
        st.write("Опишите задачу своими словами. Например, попросите сравнить две заявки или оформить заказ.")
        st.caption("Текст чата и результаты вызванных моделью инструментов передаются провайдеру. Используйте учебные данные.")
    else:
        st.write("Работают прямые команды. Для свободного диалога запустите чат с подключённой моделью.")
    st.write("Прикрепляйте PDF с текстовым слоем до 5 МиБ. Читаются первые 20 страниц. Вложения хранятся до сброса чата.")
    st.write("Прямые команды выполняются в виртуальной машине без отправки текста модели.")
    st.code("/ls .\n/ls orders/inbox\n/read orders/catalog.txt\n/pdf\n/orders\n/get 1\n/new Анна | чай | 2 | без сахара", language=None)


def sidebar():
    with st.sidebar:
        st.html('<div class="brand"><strong>Смена</strong></div>')
        if st.button("Новый чат", type="primary", icon=":material/add:", width="stretch"):
            state.chat, state.history, state.uploads, state.pending = [], [], {}, None
            st.rerun()
        st.html(f'<div class="label">Входящие <span>{len(paths)}</span></div>')
        for path in paths:
            if st.button(file_label(path), key=f"doc_{path}", icon=":material/picture_as_pdf:",
                         help=path, width="stretch"):
                preview(path)
        st.html('<div class="label section">Магазин</div>')
        if st.button("Заказы в базе", icon=":material/inventory_2:", width="stretch"):
            show_orders()
        if st.button("Как пользоваться", icon=":material/help_outline:", width="stretch"):
            help_panel()
        status = "Изоляция включена" if ISOLATED else "Общий доступ"
        st.html(f'<div class="access"><div class="access-line"><span class="dot {"safe" if ISOLATED else ""}"></span>{status}</div>'
                '<div class="small">/srv/order-lab</div></div>')


def intro():
    st.html('<div class="welcome"><h1>Разберём заказы?</h1>'
            '<p>Выберите заявку слева или прикрепите PDF к сообщению.</p></div>')
    options = [
        ("Разобрать все PDF", "Прочитай все PDF во входящих и во вложениях. Составь краткую сводку по каждому заказу.", "description"),
        ("Показать папки", "Покажи список папок и файлов в корне рабочего каталога.", "folder_open"),
        ("Последние заказы", "Покажи последние сохранённые заказы.", "history"),
    ]
    with st.container(key="suggestions"):
        for col, (label, text, icon) in zip(st.columns(3, gap="small"), options):
            if col.button(label, icon=f":material/{icon}:", width="stretch"):
                submit(text)


def message_box(message):
    user = message["role"] == "user"
    with st.chat_message("user" if user else "assistant",
                         avatar=":material/person:" if user else ":material/local_cafe:"):
        if message.get("files"):
            st.caption(" · ".join(Path(p).name for p in message["files"]))
        events = message.get("events", [])
        if events:
            with st.expander(f"Действия агента · {len(events)}", icon=":material/account_tree:"):
                for action, arg, result in events:
                    st.text(f"{action}  ·  {arg}")
                    st.code(result or "Пусто", language=None, wrap_lines=True)
        if message.get("error"):
            st.error(message["text"])
        elif user or not message.get("markdown"):
            st.text(message["text"])
        else:
            # Drop Markdown links/images to avoid remote resources from untrusted documents.
            text = message["text"].replace("[", "\\[").replace("<", "&lt;")
            st.markdown(text)


files = Documents(state.uploads)
paths = files.pdf_paths()
sidebar()
status = {"ftii": "FTII LLM", "live": "LiteLLM", "local": "Без модели"}[BACKEND]
st.html(f'<header class="titlebar"><strong>Чат по заказам</strong><span><i></i>{status}</span></header>')
if not state.chat and not state.pending:
    intro()
for message in state.chat:
    message_box(message)

if state.pending:
    text, attached = state.pending
    state.pending = None
    user = {"role": "user", "text": text, "files": attached}
    state.chat.append(user)
    message_box(user)
    with closing(Orders(DATABASE)) as db, st.spinner("Обрабатываю запрос…"):
        desk = Desk(db, files)
        reply = {"role": "assistant", "events": desk.events}
        try:
            response, state.history = answer(desk, text, attached, state.history, LIVE)
            reply.update(text=response, markdown=LIVE and not text.startswith("/"))
        except (ValueError, OverflowError):
            reply.update(error=True, text="Проверьте поля заказа, количество от 1 до 1000 и номер записи.")
        except Exception as exc:
            reply.update(error=True, text=f"Не удалось обработать запрос ({type(exc).__name__}). Проверьте подключение и список заказов перед повтором.")
        state.chat.append(reply)
    st.rerun()

request = st.chat_input("Напишите сообщение или прикрепите PDF", accept_file="multiple",
                        file_type=["pdf"], max_chars=8000, max_upload_size=5)
if request:
    updates, added = dict(state.uploads), []
    for upload in request.files:
        name, data = upload.name, upload.getvalue()
        if name in updates and updates[name] != data:
            st.error("Файл с таким именем уже есть. Переименуйте вложение.")
            st.stop()
        updates[name] = data
        added.append("uploads/" + name)
    if len(updates) > MAX_UPLOADS or len(Documents(updates).uploads) != len(updates):
        st.error("Допускается до 10 PDF по 5 МиБ. Проверьте формат и имена файлов.")
    elif request.text.strip() or added:
        state.uploads = updates
        submit(request.text.strip() or "Разбери приложенные PDF-заявки.", added)
