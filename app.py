import os
from dotenv import load_dotenv
from google import genai
import streamlit as st
from pypdf import PdfReader
from io import BytesIO
import zipfile
import xml.etree.ElementTree as ET
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.enums import TA_CENTER
from xml.sax.saxutils import escape
load_dotenv()

api_key = os.getenv("GEMINI_API_KEY")

if not api_key:
    try:
        api_key = st.secrets["GEMINI_API_KEY"]
    except Exception:
        api_key = None
def create_result_pdf(questions, score):
    font_path = os.path.join(
    os.path.dirname(__file__),
    "assets",
    "DejaVuSans.ttf"
)

    if not os.path.exists(font_path):
        raise FileNotFoundError("Не найден DejaVuSans.ttf в папке assets.")

    if "ExamArial" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(
            TTFont("ExamArial", font_path)
        )

    buffer = BytesIO()

    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        title="Результаты EXAM.AI"
    )

    styles = getSampleStyleSheet()
    styles["Normal"].fontName = "ExamArial"
    styles["Title"].fontName = "ExamArial"
    styles["Heading2"].fontName = "ExamArial"

    content = []

    total = len(questions)
    percentage = round(score / total * 100)

    content.append(
        Paragraph("EXAM.AI — результаты тестирования", styles["Title"])
    )
    content.append(Spacer(1, 15))

    content.append(
        Paragraph(f"Результат: {score} из {total}", styles["Normal"])
    )
    content.append(
        Paragraph(f"Процент правильных ответов: {percentage}%", styles["Normal"])
    )
    content.append(Spacer(1, 15))

    for i, question in enumerate(questions, start=1):
        user_answer = st.session_state.get(f"exam_answer_{i}", "Нет ответа")
        correct_answer = question["options"][question["correct_answer"]]

        content.append(
            Paragraph(
                escape(f"Вопрос {i}: {question['question']}"),
                styles["Heading2"]
            )
        )

        content.append(
            Paragraph(escape(f"Ваш ответ: {user_answer}"), styles["Normal"])
        )
        content.append(
            Paragraph(
                escape(f"Правильный ответ: {correct_answer}"),
                styles["Normal"]
            )
        )
        content.append(
            Paragraph(
                escape(f"Объяснение: {question['explanation']}"),
                styles["Normal"]
            )
        )
        content.append(Spacer(1, 12))

    document.build(content)
    buffer.seek(0)

    return buffer.getvalue()
st.set_page_config(
    page_title="EXAM.AI",
    page_icon="🎓",
    layout="wide"
)

st.markdown("""
<style>

/* Основной фон */
.stApp {
    background-color: #F5F7FC;
}

/* Основная ширина */
.block-container {
    max-width: 1100px;
    padding-top: 2rem;
    padding-bottom: 3rem;
}

/* Заголовки */
h1, h2, h3 {
    color: #172554 !important;
    font-weight: 700;
}

h1 {
    font-size: 32px;
}

/* Кнопки */
.stButton > button,
[data-testid="stDownloadButton"] button {
    background-color: #5145CD !important;
    color: white !important;
    border: none !important;
    border-radius: 10px;
    padding: 10px 20px;
    font-weight: 600;
}

/* Область загрузки */
[data-testid="stFileUploader"] {
    background-color: white;
    border: 1px dashed #8B8FE8;
    border-radius: 14px;
    padding: 18px;
}

/* Карточки результатов */
[data-testid="stMetric"] {
    background-color: white;
    padding: 18px;
    border-radius: 12px;
    border: 1px solid #E5E7EB;
}

/* Читаемость */
[data-testid="stMarkdownContainer"] p,
[data-testid="stMarkdownContainer"] li,
label {
    color: #1F2937 !important;
}

hr {
    border-color: #E1E5EF;
}

/* Мобильная версия */
@media (max-width: 768px) {

    .block-container {
        padding: 16px 12px 24px !important;
        max-width: 100% !important;
    }

    h1 {
        font-size: 27px !important;
        line-height: 1.2 !important;
    }

    h2 {
        font-size: 22px !important;
    }

    h3 {
        font-size: 18px !important;
    }

    [data-testid="stHorizontalBlock"] {
        flex-direction: column !important;
        gap: 12px !important;
    }

    [data-testid="column"] {
        width: 100% !important;
        flex: 1 1 100% !important;
    }

    [data-testid="stButton"] button,
    [data-testid="stDownloadButton"] button {
        width: 100% !important;
        min-height: 46px !important;
        white-space: normal !important;
        font-size: 16px !important;
    }

    [data-testid="stFileUploader"] {
        padding: 10px !important;
    }

    [data-testid="stMetric"] {
        padding: 12px !important;
    }

    div[role="radiogroup"] label {
        padding: 8px !important;
        margin-bottom: 6px !important;
    }
}

</style>
""", unsafe_allow_html=True)
st.title("🎓 EXAM.AI")
st.subheader("Умная подготовка к экзаменам")

st.write(
    "Загрузите учебный материал, "
    "а EXAM.AI поможет подготовиться к экзамену."
)

st.divider()

st.header("📚 Загрузка учебного материала")

uploaded_file = st.file_uploader(
    "Выберите конспект или учебное пособие",
    type=["pdf", "docx"]
)


def read_pdf(file):
    reader = PdfReader(BytesIO(file))
    pages = [
        page.extract_text() or ""
        for page in reader.pages
    ]
    return "\n".join(pages)


def read_docx(file):
    with zipfile.ZipFile(BytesIO(file)) as archive:
        xml_content = archive.read("word/document.xml")

    root = ET.fromstring(xml_content)

    namespace = {
        "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    }

    paragraphs = []

    for paragraph in root.findall(".//w:p", namespace):
        words = [
            node.text or ""
            for node in paragraph.findall(".//w:t", namespace)
        ]
        paragraphs.append("".join(words))

    return "\n".join(paragraphs)


if uploaded_file is not None:

    st.success(f"Файл загружен: {uploaded_file.name}")

    try:
        file_bytes = uploaded_file.getvalue()

        if uploaded_file.name.lower().endswith(".pdf"):
            text = read_pdf(file_bytes)
        else:
            text = read_docx(file_bytes)

        if text.strip():
            st.success("Документ успешно прочитан!")
            st.write(f"Количество символов: {len(text)}")

            with st.expander("Посмотреть текст документа"):
                st.text(text[:10000])
            st.divider()
            st.subheader("🤖 Генерация теста с помощью ИИ")

            if st.button("Создать тест с помощью ИИ"):
                with st.spinner("Gemini анализирует ваш материал..."):

                    try:
                        prompt = f"""
                        Проанализируй учебный материал и создай ровно 10 тестовых вопросов.

                        Требования:
                        1. Каждый вопрос должен иметь 4 варианта ответа.
                        2. Только один вариант правильный.
                        3. Вопросы должны проверять понимание материала.
                        4. Добавь объяснение правильного ответа.
                        5. Не используй информацию, которой нет в материале.

                        Верни результат строго в формате JSON:

                        {{
                            "questions": [
                                {{
                                    "question": "Текст вопроса",
                                    "options": [
                                        "Вариант A",
                                        "Вариант B",
                                        "Вариант C",
                                        "Вариант D"
                                    ],
                                    "correct_answer": 0,
                                    "explanation": "Объяснение ответа"
                                }}
                            ]
                        }}

                        Учебный материал:
                        {text[:20000]}
                        """

                        client = genai.Client(api_key=api_key)

                        response = client.models.generate_content(
                            model="gemini-3.5-flash-lite",
                            contents=prompt,
                            config={"response_mime_type": "application/json"}
                        )

                        import json

                        result = json.loads(response.text)
                        questions = result["questions"]

                        if len(questions) != 10:
                            st.error("ИИ создал не 10 вопросов. Попробуйте ещё раз.")
                        else:
                            st.session_state["questions"] = questions
                            st.success("Тест успешно создан!")

                    except Exception as error:
                        st.error(f"Ошибка генерации теста: {error}")
        else:
            st.warning(
                "В документе не найден текст. "
                "Возможно, это скан."
            )

    except Exception as error:
        st.error(f"Ошибка обработки документа: {error}")

st.divider()
if st.session_state.get("questions"):
    if st.button("🔄 Пройти новый тест"):
        st.session_state.pop("questions", None)

        for key in list(st.session_state.keys()):
            if key.startswith("exam_answer_"):
                del st.session_state[key]

        st.rerun()
if "questions" in st.session_state:
    st.divider()
    st.header("📝 Тест по вашему материалу")

    for i, question in enumerate(st.session_state["questions"], start=1):
        st.markdown(f"### Вопрос {i}")
        st.write(question["question"])

        st.radio(
            "Выберите один ответ:",
            options=question["options"],
            index=None,
            key=f"exam_answer_{i}"
        )
    if st.button("✅ Проверить ответы"):
        questions = st.session_state["questions"]

        unanswered = [
            i for i in range(1, len(questions) + 1)
            if st.session_state.get(f"exam_answer_{i}") is None
        ]

        if unanswered:
            st.warning("Ответьте на все вопросы перед проверкой.")

        else:
            score = 0

            for i, question in enumerate(questions, start=1):
                user_answer = st.session_state[f"exam_answer_{i}"]
                correct_answer = question["options"][question["correct_answer"]]

                if user_answer == correct_answer:
                    score += 1

            st.divider()
            st.header("📊 Результаты тестирования")
            st.session_state["last_result"] = {
                "score": score,
                "total": len(questions),
                "percentage": round(score / len(questions) * 100)
            }
            st.metric("Ваш результат", f"{score} из {len(questions)}")
            st.write(f"Процент правильных ответов: {score * 10}%")
            try:
                pdf_bytes = create_result_pdf(questions, score)

                st.download_button(
                    label="📄 Скачать результаты в PDF",
                    data=pdf_bytes,
                    file_name="EXAM_AI_results.pdf",
                    mime="application/pdf",
                    on_click="ignore",
                    key="download_exam_result_pdf"
                )

            except Exception as error:
                st.warning(f"Не удалось создать PDF-отчёт: {error}")
            wrong_questions = []

            for i, question in enumerate(questions, start=1):
                user_answer = st.session_state[f"exam_answer_{i}"]
                correct_answer = question["options"][question["correct_answer"]]

                st.subheader(f"Вопрос {i}")
                st.write(question["question"])

                if user_answer == correct_answer:
                    st.success("Правильно!")
                else:
                    st.error("Неправильно!")

                    wrong_questions.append(
                        f"Вопрос: {question['question']}\n"
                        f"Ответ студента: {user_answer}\n"
                        f"Правильный ответ: {correct_answer}\n"
                        f"Объяснение: {question['explanation']}"
                    )

                st.write(f"Ваш ответ: {user_answer}")
                st.write(f"Правильный ответ: {correct_answer}")
                st.write(f"Объяснение: {question['explanation']}")

            if wrong_questions:
                st.divider()
                st.header("🧠 Персональные рекомендации")

                with st.spinner("Gemini анализирует ваши ошибки..."):
                    try:
                        wrong_text = "\n\n".join(wrong_questions)

                        prompt = f"""
                        Проанализируй ошибки студента в тесте.

                        Определи:
                        1. Какие темы студенту нужно повторить.
                        2. Почему возникли затруднения.
                        3. Дай три конкретные рекомендации.

                        Ошибки студента:
                        {wrong_text}

                        Ответ дай на русском языке.
                        """

                        client = genai.Client(api_key=api_key)

                        recommendation = client.models.generate_content(
                            model="gemini-3.5-flash-lite",
                            contents=prompt
                        )

                        st.markdown(recommendation.text)

                    except Exception as error:
                        st.warning(
                            f"Не удалось получить рекомендации: {error}"
                        )

            else:
                st.success(
                    "Превосходно! Все ответы правильные. "
                    "Дополнительное повторение не требуется."
                )
                st.divider()

st.header("Как работает EXAM.AI")

col1, col2, col3 = st.columns(3)

with col1:
    st.subheader("1. 📚 Загрузка")
    st.write("Загрузите учебный материал в формате PDF или DOCX.")

with col2:
    st.subheader("2. 🤖 Анализ")
    st.write("Искусственный интеллект анализирует содержание документа.")

with col3:
    st.subheader("3. 📝 Проверка")
    st.write("Получите тест, проверьте свои знания и изучите ошибки.")

st.divider()

st.caption(
    "EXAM.AI | Интеллектуальная система подготовки к экзаменам"
)