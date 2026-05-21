import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import streamlit as st

# ============================================================
# Prototipo tipo Kahoot en Streamlit
# - Profesor proyecta la pregunta.
# - Estudiantes responden desde celular.
# - Se guardan respuestas, tiempos y puntajes en SQLite.
# ============================================================

DB_PATH = Path("kahoot_algebra.db")
SESSION_CODE = "ALG-100"
ADMIN_PIN = "1234"  # Cambia este PIN antes de usarlo en clase.

QUESTIONS = [
    {
        "id": 1,
        "prompt": "Si 2x + 3 = 11, ¿cuánto vale x?",
        "options": ["2", "3", "4", "5"],
        "correct": "C",
        "time_limit": 30,
    },
    {
        "id": 2,
        "prompt": "Simplifica: 3a + 2a - a",
        "options": ["4a", "5a", "6a", "2a"],
        "correct": "A",
        "time_limit": 30,
    },
    {
        "id": 3,
        "prompt": "Expande: (x + 2)(x + 3)",
        "options": ["x² + 6", "x² + 5x + 6", "x² + x + 6", "2x² + 5x"],
        "correct": "B",
        "time_limit": 40,
    },
    {
        "id": 4,
        "prompt": "Si y = 2x - 1 y x = 5, ¿cuánto vale y?",
        "options": ["7", "8", "9", "10"],
        "correct": "C",
        "time_limit": 30,
    },
    {
        "id": 5,
        "prompt": "Resuelve: x / 3 = 4",
        "options": ["7", "9", "12", "15"],
        "correct": "C",
        "time_limit": 30,
    },
    {
        "id": 6,
        "prompt": "¿Cuál es la pendiente de la recta y = -3x + 7?",
        "options": ["7", "3", "-3", "-7"],
        "correct": "C",
        "time_limit": 30,
    },
    {
        "id": 7,
        "prompt": "Factoriza: x² - 9",
        "options": ["(x - 9)(x + 1)", "(x - 3)(x + 3)", "(x - 3)²", "x(x - 9)"],
        "correct": "B",
        "time_limit": 40,
    },
    {
        "id": 8,
        "prompt": "Si a = 2 y b = 3, ¿cuánto vale 2a² + b?",
        "options": ["7", "10", "11", "14"],
        "correct": "C",
        "time_limit": 35,
    },
    {
        "id": 9,
        "prompt": "Resuelve: x² = 25",
        "options": ["x = 5", "x = -5", "x = ±5", "x = 25"],
        "correct": "C",
        "time_limit": 35,
    },
    {
        "id": 10,
        "prompt": "Simplifica: 2(x + 4) - x",
        "options": ["x + 8", "2x + 8", "x + 4", "8x"],
        "correct": "A",
        "time_limit": 35,
    },
]

OPTION_LABELS = ["A", "B", "C", "D"]


# -------------------------
# Base de datos
# -------------------------
def get_conn():
    conn = sqlite3.connect(DB_PATH, timeout=30, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA busy_timeout=5000;")
    return conn


def init_db():
    conn = get_conn()
    with conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS questions (
                id INTEGER PRIMARY KEY,
                prompt TEXT NOT NULL,
                option_a TEXT NOT NULL,
                option_b TEXT NOT NULL,
                option_c TEXT NOT NULL,
                option_d TEXT NOT NULL,
                correct TEXT NOT NULL,
                time_limit INTEGER NOT NULL
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS students (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_code TEXT NOT NULL,
                name TEXT NOT NULL,
                identifier TEXT NOT NULL,
                created_at TEXT NOT NULL,
                UNIQUE(session_code, identifier)
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS answers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_code TEXT NOT NULL,
                question_id INTEGER NOT NULL,
                student_id INTEGER NOT NULL,
                selected TEXT NOT NULL,
                is_correct INTEGER NOT NULL,
                response_time_s REAL NOT NULL,
                score INTEGER NOT NULL,
                answered_at TEXT NOT NULL,
                UNIQUE(student_id, question_id)
            );
            """
        )

        for q in QUESTIONS:
            conn.execute(
                """
                INSERT OR REPLACE INTO questions
                (id, prompt, option_a, option_b, option_c, option_d, correct, time_limit)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    q["id"],
                    q["prompt"],
                    q["options"][0],
                    q["options"][1],
                    q["options"][2],
                    q["options"][3],
                    q["correct"],
                    q["time_limit"],
                ),
            )

        defaults = {
            "session_code": SESSION_CODE,
            "status": "lobby",  # lobby | question | closed | finished
            "current_question_id": "1",
            "question_started_at": "",
            "show_correct_answer": "0",
        }
        for key, value in defaults.items():
            conn.execute(
                "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?);",
                (key, value),
            )
    conn.close()


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def get_setting(key, default=None):
    conn = get_conn()
    row = conn.execute("SELECT value FROM settings WHERE key = ?;", (key,)).fetchone()
    conn.close()
    return row["value"] if row else default


def set_setting(key, value):
    conn = get_conn()
    with conn:
        conn.execute(
            "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?);",
            (key, str(value)),
        )
    conn.close()


def get_question(question_id):
    conn = get_conn()
    row = conn.execute("SELECT * FROM questions WHERE id = ?;", (question_id,)).fetchone()
    conn.close()
    return row


def get_all_questions():
    conn = get_conn()
    rows = conn.execute("SELECT * FROM questions ORDER BY id;").fetchall()
    conn.close()
    return rows


def register_student(session_code, name, identifier):
    conn = get_conn()
    with conn:
        conn.execute(
            """
            INSERT OR IGNORE INTO students
            (session_code, name, identifier, created_at)
            VALUES (?, ?, ?, ?);
            """,
            (session_code, name.strip(), identifier.strip(), now_iso()),
        )
        row = conn.execute(
            """
            SELECT * FROM students
            WHERE session_code = ? AND identifier = ?;
            """,
            (session_code, identifier.strip()),
        ).fetchone()
    conn.close()
    return row


def has_answered(student_id, question_id):
    conn = get_conn()
    row = conn.execute(
        "SELECT * FROM answers WHERE student_id = ? AND question_id = ?;",
        (student_id, question_id),
    ).fetchone()
    conn.close()
    return row


def calculate_score(is_correct, response_time_s, time_limit):
    if not is_correct:
        return 0
    if response_time_s > time_limit:
        return 0
    time_factor = max(0, (time_limit - response_time_s) / time_limit)
    return int(500 + 500 * time_factor)  # Entre 500 y 1000 puntos si es correcta.


def save_answer(session_code, student_id, question, selected):
    started_at_text = get_setting("question_started_at", "")
    if not started_at_text:
        return False, "La pregunta todavía no ha iniciado."

    started_at = datetime.fromisoformat(started_at_text)
    answered_at = datetime.now(timezone.utc)
    response_time_s = max(0, (answered_at - started_at).total_seconds())
    is_correct = selected == question["correct"]
    score = calculate_score(is_correct, response_time_s, question["time_limit"])

    conn = get_conn()
    try:
        with conn:
            conn.execute(
                """
                INSERT INTO answers
                (session_code, question_id, student_id, selected, is_correct,
                 response_time_s, score, answered_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    session_code,
                    question["id"],
                    student_id,
                    selected,
                    int(is_correct),
                    response_time_s,
                    score,
                    answered_at.isoformat(),
                ),
            )
        ok, msg = True, "Respuesta registrada."
    except sqlite3.IntegrityError:
        ok, msg = False, "Ya habías respondido esta pregunta."
    finally:
        conn.close()
    return ok, msg


def get_answer_counts(question_id):
    conn = get_conn()
    rows = conn.execute(
        """
        SELECT selected, COUNT(*) AS n
        FROM answers
        WHERE session_code = ? AND question_id = ?
        GROUP BY selected
        ORDER BY selected;
        """,
        (SESSION_CODE, question_id),
    ).fetchall()
    conn.close()
    counts = {label: 0 for label in OPTION_LABELS}
    for row in rows:
        counts[row["selected"]] = row["n"]
    return counts


def get_total_students():
    conn = get_conn()
    row = conn.execute(
        "SELECT COUNT(*) AS n FROM students WHERE session_code = ?;",
        (SESSION_CODE,),
    ).fetchone()
    conn.close()
    return int(row["n"])


def get_total_answers_for_question(question_id):
    conn = get_conn()
    row = conn.execute(
        """
        SELECT COUNT(*) AS n
        FROM answers
        WHERE session_code = ? AND question_id = ?;
        """,
        (SESSION_CODE, question_id),
    ).fetchone()
    conn.close()
    return int(row["n"])


def get_ranking(limit=20):
    conn = get_conn()
    df = pd.read_sql_query(
        """
        SELECT
            s.name AS estudiante,
            s.identifier AS identificador,
            COALESCE(SUM(a.score), 0) AS puntaje,
            COALESCE(SUM(a.is_correct), 0) AS aciertos,
            COUNT(a.id) AS respondidas
        FROM students s
        LEFT JOIN answers a ON a.student_id = s.id
        WHERE s.session_code = ?
        GROUP BY s.id
        ORDER BY puntaje DESC, aciertos DESC, respondidas DESC, estudiante ASC
        LIMIT ?;
        """,
        conn,
        params=(SESSION_CODE, limit),
    )
    conn.close()
    return df


def get_all_results():
    conn = get_conn()
    df = pd.read_sql_query(
        """
        SELECT
            s.name AS estudiante,
            s.identifier AS identificador,
            a.question_id AS pregunta,
            q.prompt AS texto_pregunta,
            a.selected AS respuesta,
            q.correct AS respuesta_correcta,
            a.is_correct AS correcta,
            ROUND(a.response_time_s, 2) AS tiempo_s,
            a.score AS puntaje,
            a.answered_at AS fecha_respuesta
        FROM answers a
        JOIN students s ON s.id = a.student_id
        JOIN questions q ON q.id = a.question_id
        WHERE a.session_code = ?
        ORDER BY a.question_id, a.answered_at;
        """,
        conn,
        params=(SESSION_CODE,),
    )
    conn.close()
    return df


def reset_answers():
    conn = get_conn()
    with conn:
        conn.execute("DELETE FROM answers WHERE session_code = ?;", (SESSION_CODE,))
        conn.execute("DELETE FROM students WHERE session_code = ?;", (SESSION_CODE,))
    conn.close()
    set_setting("status", "lobby")
    set_setting("current_question_id", "1")
    set_setting("question_started_at", "")
    set_setting("show_correct_answer", "0")


# -------------------------
# Utilidades de interfaz
# -------------------------
def option_text(question, label):
    mapping = {
        "A": question["option_a"],
        "B": question["option_b"],
        "C": question["option_c"],
        "D": question["option_d"],
    }
    return mapping[label]


def seconds_remaining(question):
    started_at_text = get_setting("question_started_at", "")
    if not started_at_text:
        return question["time_limit"]
    started_at = datetime.fromisoformat(started_at_text)
    elapsed = (datetime.now(timezone.utc) - started_at).total_seconds()
    return max(0, int(question["time_limit"] - elapsed))


def force_refresh_button(label="Actualizar"):
    if st.button(label):
        st.rerun()


# -------------------------
# Vista Profesor
# -------------------------
def teacher_view():
    st.header("Panel del profesor")

    pin = st.text_input("PIN del profesor", type="password")
    if pin != ADMIN_PIN:
        st.info("Introduce el PIN para controlar la sesión.")
        return

    questions = get_all_questions()
    current_id = int(get_setting("current_question_id", "1"))
    status = get_setting("status", "lobby")
    question = get_question(current_id)

    st.success(f"Código para estudiantes: {SESSION_CODE}")
    st.caption("Proyecta esta pantalla. Los estudiantes entran a la misma URL y eligen el modo Estudiante.")

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        if st.button("Sala de espera"):
            set_setting("status", "lobby")
            set_setting("question_started_at", "")
            set_setting("show_correct_answer", "0")
            st.rerun()
    with col2:
        if st.button("Iniciar pregunta"):
            set_setting("status", "question")
            set_setting("question_started_at", now_iso())
            set_setting("show_correct_answer", "0")
            st.rerun()
    with col3:
        if st.button("Cerrar pregunta"):
            set_setting("status", "closed")
            st.rerun()
    with col4:
        if st.button("Mostrar respuesta"):
            set_setting("show_correct_answer", "1")
            set_setting("status", "closed")
            st.rerun()

    col_prev, col_select, col_next = st.columns([1, 2, 1])
    with col_prev:
        if st.button("← Anterior", disabled=current_id <= 1):
            set_setting("current_question_id", current_id - 1)
            set_setting("status", "lobby")
            set_setting("question_started_at", "")
            set_setting("show_correct_answer", "0")
            st.rerun()
    with col_select:
        selected_q = st.selectbox(
            "Pregunta activa",
            options=[q["id"] for q in questions],
            index=current_id - 1,
            format_func=lambda qid: f"Pregunta {qid}",
        )
        if selected_q != current_id:
            set_setting("current_question_id", selected_q)
            set_setting("status", "lobby")
            set_setting("question_started_at", "")
            set_setting("show_correct_answer", "0")
            st.rerun()
    with col_next:
        if st.button("Siguiente →", disabled=current_id >= len(questions)):
            set_setting("current_question_id", current_id + 1)
            set_setting("status", "lobby")
            set_setting("question_started_at", "")
            set_setting("show_correct_answer", "0")
            st.rerun()

    question = get_question(int(get_setting("current_question_id", "1")))
    status = get_setting("status", "lobby")
    show_correct = get_setting("show_correct_answer", "0") == "1"

    st.divider()
    st.subheader(f"Pregunta {question['id']} de {len(questions)}")
    st.markdown(f"### {question['prompt']}")

    for label in OPTION_LABELS:
        line = f"**{label}.** {option_text(question, label)}"
        if show_correct and label == question["correct"]:
            st.success(line + "  ← correcta")
        else:
            st.write(line)

    remaining = seconds_remaining(question) if status == "question" else question["time_limit"]
    total_students = get_total_students()
    total_answers = get_total_answers_for_question(question["id"])

    m1, m2, m3 = st.columns(3)
    m1.metric("Estado", status)
    m2.metric("Tiempo restante", f"{remaining} s")
    m3.metric("Respuestas", f"{total_answers}/{total_students}")

    counts = get_answer_counts(question["id"])
    chart_df = pd.DataFrame(
        {"opcion": list(counts.keys()), "respuestas": list(counts.values())}
    )
    st.bar_chart(chart_df, x="opcion", y="respuestas")

    st.subheader("Ranking")
    ranking = get_ranking(limit=20)
    st.dataframe(ranking, use_container_width=True, hide_index=True)

    results = get_all_results()
    csv = results.to_csv(index=False).encode("utf-8")
    st.download_button(
        "Descargar resultados CSV",
        data=csv,
        file_name="resultados_kahoot_algebra.csv",
        mime="text/csv",
    )

    with st.expander("Zona de reinicio"):
        st.warning("Esto borra estudiantes y respuestas de la sesión actual.")
        if st.button("Reiniciar sesión completa"):
            reset_answers()
            st.rerun()

    force_refresh_button("Actualizar panel")


# -------------------------
# Vista Estudiante
# -------------------------
def student_view():
    st.header("Entrada de estudiante")

    with st.form("student_login"):
        session_code = st.text_input("Código de sesión", value=SESSION_CODE)
        name = st.text_input("Nombre")
        identifier = st.text_input("Matrícula, número de lista o alias único")
        submitted = st.form_submit_button("Entrar")

    if submitted:
        if session_code.strip() != SESSION_CODE:
            st.error("Código de sesión incorrecto.")
            return
        if not name.strip() or not identifier.strip():
            st.error("Escribe tu nombre y un identificador único.")
            return
        student = register_student(SESSION_CODE, name, identifier)
        st.session_state["student_id"] = student["id"]
        st.session_state["student_name"] = student["name"]
        st.session_state["student_identifier"] = student["identifier"]
        st.rerun()

    if "student_id" not in st.session_state:
        st.info("Entra con tu nombre y matrícula o alias para participar.")
        return

    student_id = st.session_state["student_id"]
    st.success(f"Participante: {st.session_state['student_name']}")

    status = get_setting("status", "lobby")
    current_id = int(get_setting("current_question_id", "1"))
    question = get_question(current_id)

    if status == "lobby":
        st.info("Espera a que el profesor inicie la pregunta.")
        force_refresh_button("Buscar pregunta activa")
        return

    if status in ["closed", "finished"]:
        st.warning("La pregunta está cerrada. Espera la siguiente indicación del profesor.")
        if get_setting("show_correct_answer", "0") == "1":
            st.success(f"Respuesta correcta: {question['correct']}. {option_text(question, question['correct'])}")
        st.subheader("Tu puntaje acumulado")
        ranking = get_ranking(limit=200)
        mine = ranking[ranking["identificador"] == st.session_state["student_identifier"]]
        if not mine.empty:
            st.dataframe(mine, use_container_width=True, hide_index=True)
        force_refresh_button("Actualizar")
        return

    remaining = seconds_remaining(question)
    if remaining <= 0:
        st.error("Tiempo agotado. Espera a que el profesor cierre la pregunta.")
        force_refresh_button("Actualizar")
        return

    existing_answer = has_answered(student_id, question["id"])
    if existing_answer:
        st.info("Respuesta registrada. Espera la siguiente pregunta.")
        st.write(f"Tu respuesta: **{existing_answer['selected']}**")
        force_refresh_button("Actualizar")
        return

    st.subheader(f"Pregunta {question['id']}")
    st.metric("Tiempo restante", f"{remaining} s")
    st.markdown(f"### {question['prompt']}")

    options_display = [f"{label}. {option_text(question, label)}" for label in OPTION_LABELS]
    selected_display = st.radio("Elige una respuesta", options_display, index=None)

    if st.button("Enviar respuesta", type="primary", disabled=selected_display is None):
        selected_label = selected_display.split(".")[0]
        ok, msg = save_answer(SESSION_CODE, student_id, question, selected_label)
        if ok:
            st.success(msg)
        else:
            st.warning(msg)
        st.rerun()

    force_refresh_button("Actualizar tiempo")


# -------------------------
# App principal
# -------------------------
def main():
    st.set_page_config(page_title="Kahoot Álgebra - Prototipo", page_icon="🧮", layout="wide")
    init_db()

    st.title("Kahoot de Álgebra - Prototipo Streamlit")
    st.caption("Versión de prueba para hasta aproximadamente 100 estudiantes en una red razonable.")

    role = st.sidebar.radio("Modo", ["Profesor", "Estudiante"])
    st.sidebar.info(f"Código de sesión: {SESSION_CODE}")

    if role == "Profesor":
        teacher_view()
    else:
        student_view()


if __name__ == "__main__":
    main()
