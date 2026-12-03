import json
import os
import zipfile
import xml.etree.ElementTree as ET
from io import BytesIO
from xml.sax.saxutils import escape

import streamlit as st
from dotenv import load_dotenv
from google import genai
from pypdf import PdfReader
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer


# Streamlit page configuration must be the first Streamlit command.
st.set_page_config(
    page_title="EXAM.AI — Умная подготовка к экзаменам",
    page_icon="🎓",
    layout="wide",
)


# Load the API key locally from .env or in Streamlit Community Cloud from Secrets.
load_dotenv()
api_key = os.getenv("GEMINI_API_KEY")
if not api_key:
    try:
        api_key = st.secrets.get("GEMINI_API_KEY")
    except Exception:
        api_key = None


# -----------------------------------------------------------------------------
# PDF report generation
# -----------------------------------------------------------------------------
def create_result_pdf(questions, score):
    font_path = os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        "assets",
        "DejaVuSans.ttf",
    )

    if not os.path.isfile(font_path):
        raise FileNotFoundError(
            "Не найден шрифт assets/DejaVuSans.ttf. "
            "Проверьте, что папка assets загружена вместе с app.py."
        )

    font_name = "ExamDejaVuSans"
    if font_name not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont(font_name, font_path))

    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=48,
        leftMargin=48,
        topMargin=48,
        bottomMargin=48,
        title="Результаты EXAM.AI",
        author="EXAM.AI",
    )

    sample_styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ExamTitle",
        parent=sample_styles["Title"],
        fontName=font_name,
        fontSize=19,
        leading=25,
        textColor=colors.HexColor("#30205F"),
        alignment=TA_CENTER,
        spaceAfter=16,
    )
    heading_style = ParagraphStyle(
        "ExamQuestion",
        parent=sample_styles["Heading2"],
        fontName=font_name,
        fontSize=11,
        leading=16,
        textColor=colors.HexColor("#30205F"),
        spaceBefore=9,
        spaceAfter=5,
    )
    body_style = ParagraphStyle(
        "ExamBody",
        parent=sample_styles["BodyText"],
        fontName=font_name,
        fontSize=9.5,
        leading=14,
        textColor=colors.HexColor("#20263A"),
        spaceAfter=4,
    )

    total = len(questions)
    percentage = round(score / total * 100) if total else 0

    content = [
        Paragraph("EXAM.AI — результаты тестирования", title_style),
        Paragraph(f"Результат: {score} из {total}", body_style),
        Paragraph(f"Процент правильных ответов: {percentage}%", body_style),
        Spacer(1, 12),
    ]

    for index, question in enumerate(questions, start=1):
        user_answer = st.session_state.get(
            f"exam_answer_{index}", "Нет ответа"
        )
        options = question.get("options", [])
        correct_index = question.get("correct_answer", 0)
        correct_answer = (
            options[correct_index]
            if isinstance(correct_index, int) and 0 <= correct_index < len(options)
            else "Не определён"
        )
        question_text = escape(str(question.get("question", ""))).replace(
            "\n", "<br/>"
        )
        explanation = escape(str(question.get("explanation", ""))).replace(
            "\n", "<br/>"
        )

        content.append(Paragraph(f"Вопрос {index}: {question_text}", heading_style))
        content.append(Paragraph(f"Ваш ответ: {escape(str(user_answer))}", body_style))
        content.append(
            Paragraph(f"Правильный ответ: {escape(str(correct_answer))}", body_style)
        )
        content.append(Paragraph(f"Объяснение: {explanation}", body_style))
        content.append(Spacer(1, 8))

    document.build(content)
    buffer.seek(0)
    return buffer.getvalue()


# -----------------------------------------------------------------------------
# Visual design — dark premium SaaS / EdTech style
# -----------------------------------------------------------------------------
st.markdown(
    """
    <style>
    .stApp {
        background:
            radial-gradient(ellipse at 12% 0%, rgba(118, 83, 226, 0.20), transparent 36%),
            radial-gradient(ellipse at 92% 12%, rgba(71, 55, 145, 0.13), transparent 30%),
            #0D1223 !important;
        color: #F3F4F8;
    }

    [data-testid="stAppViewContainer"] { background: transparent !important; }
    header[data-testid="stHeader"] { background: rgba(13, 18, 35, 0.88); }

    .block-container {
        max-width: 1180px;
        padding: 2.2rem 2rem 3.5rem;
    }

    h1, h2, h3 {
        color: #F7F5FF !important;
        font-weight: 750 !important;
    }
    h1 { letter-spacing: -1px; }
    h2 { font-size: 1.65rem !important; }
    h3 { font-size: 1.12rem !important; }

    [data-testid="stMarkdownContainer"] p,
    [data-testid="stMarkdownContainer"] li,
    [data-testid="stCaptionContainer"],
    [data-testid="stWidgetLabel"],
    label {
        color: #D5D9E7 !important;
        line-height: 1.6;
    }

    .hero-card {
        position: relative;
        overflow: hidden;
        padding: 46px 42px;
        margin: 8px 0 28px;
        border-radius: 26px;
        border: 1px solid rgba(167, 139, 250, 0.28);
        background:
            radial-gradient(circle at 86% 12%, rgba(139, 92, 246, 0.30), transparent 34%),
            linear-gradient(135deg, #1B2540 0%, #11182B 72%);
        box-shadow: 0 18px 55px rgba(0, 0, 0, 0.20);
    }

    .hero-label {
        display: inline-block;
        padding: 8px 13px;
        border: 1px solid rgba(167, 139, 250, 0.25);
        border-radius: 30px;
        background: rgba(139, 92, 246, 0.16);
        color: #D2C4FF;
        font-size: 11px;
        font-weight: 750;
        letter-spacing: 1.3px;
    }

    .hero-title {
        margin: 22px 0 14px;
        color: #FFFFFF;
        font-size: clamp(34px, 5vw, 54px);
        font-weight: 850;
        line-height: 1.10;
        letter-spacing: -1.7px;
    }

    .hero-title span {
        background: linear-gradient(90deg, #B49AFF, #E5A9FF);
        -webkit-background-clip: text;
        background-clip: text;
        color: transparent;
    }

    .hero-description {
        max-width: 690px;
        color: #C5CEE0;
        font-size: 16px;
        line-height: 1.75;
    }

    .hero-tags {
        display: flex;
        flex-wrap: wrap;
        gap: 9px;
        margin-top: 23px;
    }

    .hero-tag {
        padding: 8px 12px;
        border: 1px solid rgba(203, 213, 225, 0.10);
        border-radius: 10px;
        background: rgba(255, 255, 255, 0.06);
        color: #E1D9FF;
        font-size: 12px;
        font-weight: 600;
    }

    .stButton > button,
    [data-testid="stDownloadButton"] button {
        min-height: 46px;
        padding: 0.62rem 1.15rem;
        border: 1px solid rgba(177, 151, 255, 0.30) !important;
        border-radius: 12px !important;
        background: linear-gradient(135deg, #8257F5, #6539D8) !important;
        color: #FFFFFF !important;
        font-weight: 700 !important;
        transition: transform .18s ease, box-shadow .18s ease;
    }

    .stButton > button:hover,
    [data-testid="stDownloadButton"] button:hover {
        border-color: #B6A0FF !important;
        box-shadow: 0 6px 22px rgba(126, 87, 245, 0.25);
        transform: translateY(-1px);
    }

    [data-testid="stFileUploader"] {
        padding: 14px !important;
        border: 1px dashed #8064D9 !important;
        border-radius: 18px !important;
        background: #19223A !important;
    }
    [data-testid="stFileUploaderDropzone"] {
        border: 1px dashed #8B72E8 !important;
        border-radius: 13px !important;
        background: #202B43 !important;
    }

    [data-testid="stMetric"] {
        padding: 18px !important;
        border: 1px solid #303B59 !important;
        border-radius: 16px !important;
        background: #19223A !important;
    }
    [data-testid="stMetricLabel"] { color: #C5CEE0 !important; }
    [data-testid="stMetricValue"] { color: #FFFFFF !important; }

    div[role="radiogroup"] label {
        margin: 0 0 8px;
        padding: 11px !important;
        border: 1px solid #35415F;
        border-radius: 11px;
        background: #19223A;
        color: #F7F7FB !important;
    }
    div[role="radiogroup"] label:hover {
        border-color: #8B72E8;
        background: #222E49;
    }

    [data-testid="stExpander"] {
        border: 1px solid #303B59 !important;
        border-radius: 14px !important;
        background: #19223A !important;
    }
    [data-testid="stAlert"] { border-radius: 12px !important; }
    hr { border-color: #303B59 !important; }

    @media (max-width: 768px) {
        .block-container { padding: 1.15rem 0.8rem 2rem !important; }
        .hero-card { padding: 28px 20px; border-radius: 20px; }
        .hero-title { font-size: 35px; letter-spacing: -1px; }
        .hero-description { font-size: 14px; }
        h2 { font-size: 1.4rem !important; }
        h3 { font-size: 1.05rem !important; }
        [data-testid="stHorizontalBlock"] {
            flex-direction: column !important;
            gap: 12px !important;
        }
        [data-testid="column"] {
            width: 100% !important;
            flex: 1 1 100% !important;
        }
        .stButton > button,
        [data-testid="stDownloadButton"] button {
            width: 100% !important;
            min-height: 48px !important;
        }
        [data-testid="stMetric"] { padding: 13px !important; }
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# -----------------------------------------------------------------------------
# Main landing section
# -----------------------------------------------------------------------------
st.markdown(
    """
    <section class="hero-card">
        <div class="hero-label">✦ AI POWERED LEARNING</div>
        <div class="hero-title">
            Учись умнее.<br><span>Сдавай увереннее.</span>
        </div>
        <div class="hero-description">
            Твоя персональная AI-платформа для подготовки к экзаменам.
            Загружай учебные материалы, создавай тесты и анализируй свои
            знания с помощью искусственного интеллекта.
        </div>
        <div class="hero-tags">
            <span class="hero-tag">✦ Gemini AI</span>
            <span class="hero-tag">📚 PDF и DOCX</span>
            <span class="hero-tag">📊 Анализ результатов</span>
        </div>
    </section>
    """,
    unsafe_allow_html=True,
)


# -----------------------------------------------------------------------------
# Document readers
# -----------------------------------------------------------------------------
def read_pdf(file_bytes):
    reader = PdfReader(BytesIO(file_bytes))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def read_docx(file_bytes):
    with zipfile.ZipFile(BytesIO(file_bytes)) as archive:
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


def validate_questions(raw_questions):
    """Validate Gemini output before putting it into Streamlit session state."""
    if not isinstance(raw_questions, list) or len(raw_questions) != 10:
        raise ValueError("ИИ должен вернуть ровно 10 вопросов.")

    validated = []
    for number, question in enumerate(raw_questions, start=1):
        if not isinstance(question, dict):
            raise ValueError(f"Вопрос {number} имеет неверный формат.")
        text = question.get("question")
        options = question.get("options")
        correct = question.get("correct_answer")
        explanation = question.get("explanation")

        if not isinstance(text, str) or not text.strip():
            raise ValueError(f"У вопроса {number} отсутствует текст.")
        if not isinstance(options, list) or len(options) != 4:
            raise ValueError(f"У вопроса {number} должно быть 4 варианта ответа.")
        if not all(isinstance(option, str) and option.strip() for option in options):
            raise ValueError(f"Варианты ответа вопроса {number} заполнены неверно.")
        if isinstance(correct, bool) or not isinstance(correct, int) or not 0 <= correct < 4:
            raise ValueError(f"У вопроса {number} неверно указан правильный ответ.")
        if not isinstance(explanation, str):
            explanation = "Объяснение не предоставлено."

        validated.append(
            {
                "question": text.strip(),
                "options": options,
                "correct_answer": correct,
                "explanation": explanation.strip(),
            }
        )
    return validated


# -----------------------------------------------------------------------------
# Upload and generate a quiz
# -----------------------------------------------------------------------------
st.divider()
st.header("📚 Загрузка учебного материала")
st.caption("Загрузите конспект или учебное пособие в формате PDF или DOCX.")

uploaded_file = st.file_uploader(
    "Выберите учебный материал",
    type=["pdf", "docx"],
    help="Поддерживаются файлы PDF и DOCX.",
)

if not api_key:
    st.warning(
        "Не найден GEMINI_API_KEY. Добавьте ключ в локальный файл .env "
        "или в Secrets опубликованного приложения Streamlit."
    )

if uploaded_file is not None:
    st.success(f"Файл загружен: {uploaded_file.name}")
    try:
        file_bytes = uploaded_file.getvalue()
        if uploaded_file.name.lower().endswith(".pdf"):
            material_text = read_pdf(file_bytes)
        else:
            material_text = read_docx(file_bytes)

        if material_text.strip():
            st.success("Документ успешно прочитан!")
            st.write(f"Количество символов: {len(material_text):,}".replace(",", " "))

            with st.expander("Посмотреть текст документа"):
                st.text(material_text[:10000])

            st.subheader("🤖 Генерация теста с помощью ИИ")
            generate_clicked = st.button(
                "Создать тест с помощью ИИ",
                disabled=not bool(api_key),
                use_container_width=True,
            )

            if generate_clicked:
                with st.spinner("Gemini анализирует ваш материал и создаёт вопросы..."):
                    try:
                        prompt = f"""
Проанализируй учебный материал и создай ровно 10 тестовых вопросов.

Требования:
1. Каждый вопрос должен иметь 4 варианта ответа.
2. Только один вариант правильный.
3. Вопросы должны проверять понимание материала.
4. Добавь краткое объяснение правильного ответа.
5. Не используй информацию, которой нет в учебном материале.
6. Поле correct_answer должно содержать индекс правильного варианта: 0, 1, 2 или 3.

Верни только JSON следующей структуры:
{{
  "questions": [
    {{
      "question": "Текст вопроса",
      "options": ["Вариант A", "Вариант B", "Вариант C", "Вариант D"],
      "correct_answer": 0,
      "explanation": "Объяснение правильного ответа"
    }}
  ]
}}

Учебный материал:
{material_text[:20000]}
"""
                        client = genai.Client(api_key=api_key)
                        response = client.models.generate_content(
                            model="gemini-3.5-flash-lite",
                            contents=prompt,
                            config={"response_mime_type": "application/json"},
                        )
                        if not response.text:
                            raise ValueError("Gemini вернул пустой ответ.")

                        result = json.loads(response.text)
                        questions = validate_questions(result.get("questions"))

                        # Clear answers from the previous quiz before replacing it.
                        for state_key in list(st.session_state.keys()):
                            if state_key.startswith("exam_answer_"):
                                del st.session_state[state_key]

                        st.session_state["questions"] = questions
                        st.session_state["show_results"] = False
                        st.session_state.pop("result_data", None)
                        st.success("Тест успешно создан!")
                        st.rerun()
                    except Exception as error:
                        st.error(f"Ошибка генерации теста: {error}")
        else:
            st.warning(
                "В документе не найден извлекаемый текст. "
                "Возможно, PDF является сканом. Попробуйте текстовый PDF или DOCX."
            )
    except Exception as error:
        st.error(f"Ошибка обработки документа: {error}")


# -----------------------------------------------------------------------------
# Quiz reset and display
# -----------------------------------------------------------------------------
if st.session_state.get("questions"):
    reset_col, _ = st.columns([1, 2])
    with reset_col:
        if st.button("↻ Пройти новый тест", use_container_width=True):
            st.session_state.pop("questions", None)
            st.session_state.pop("result_data", None)
            st.session_state["show_results"] = False
            for state_key in list(st.session_state.keys()):
                if state_key.startswith("exam_answer_"):
                    del st.session_state[state_key]
            st.rerun()

if st.session_state.get("questions"):
    questions = st.session_state["questions"]
    st.divider()
    st.header("📝 Тест по вашему материалу")
    st.caption(f"10 вопросов · Выберите один ответ в каждом вопросе.")

    for index, question in enumerate(questions, start=1):
        with st.container(border=True):
            st.markdown(f"**Вопрос {index} из {len(questions)}**")
            st.write(question["question"])
            st.radio(
                "Выберите один ответ:",
                options=question["options"],
                index=None,
                key=f"exam_answer_{index}",
                label_visibility="visible",
            )

    if st.button("✅ Проверить ответы", use_container_width=True):
        unanswered = [
            index
            for index in range(1, len(questions) + 1)
            if st.session_state.get(f"exam_answer_{index}") is None
        ]

        if unanswered:
            st.warning(
                "Ответьте на все вопросы перед проверкой. "
                f"Осталось ответить: {len(unanswered)}."
            )
        else:
            score = 0
            answer_details = []
            wrong_questions = []

            for index, question in enumerate(questions, start=1):
                user_answer = st.session_state[f"exam_answer_{index}"]
                correct_answer = question["options"][question["correct_answer"]]
                is_correct = user_answer == correct_answer
                if is_correct:
                    score += 1
                else:
                    wrong_questions.append(
                        "Вопрос: " + question["question"] + "\n"
                        + "Ответ студента: " + user_answer + "\n"
                        + "Правильный ответ: " + correct_answer + "\n"
                        + "Объяснение: " + question["explanation"]
                    )
                answer_details.append(
                    {
                        "question": question["question"],
                        "user_answer": user_answer,
                        "correct_answer": correct_answer,
                        "explanation": question["explanation"],
                        "is_correct": is_correct,
                    }
                )

            recommendation = None
            recommendation_error = None
            if wrong_questions and api_key:
                with st.spinner("Gemini анализирует ваши ошибки..."):
                    try:
                        recommendation_prompt = f"""
Проанализируй ошибки студента в тесте.

Определи:
1. Какие темы студенту нужно повторить.
2. Какие пробелы в понимании видны по ответам.
3. Дай три конкретные рекомендации для подготовки.

Не придумывай факты, которых нет в вопросах и объяснениях.
Ответ дай на русском языке, структурированно и доброжелательно.

Ошибки студента:
{chr(10).join(wrong_questions)}
"""
                        client = genai.Client(api_key=api_key)
                        recommendation_response = client.models.generate_content(
                            model="gemini-3.5-flash-lite",
                            contents=recommendation_prompt,
                        )
                        recommendation = recommendation_response.text or "Не удалось получить текст рекомендаций."
                    except Exception as error:
                        recommendation_error = str(error)
            elif wrong_questions and not api_key:
                recommendation_error = "Не настроен ключ Gemini API."

            st.session_state["result_data"] = {
                "score": score,
                "total": len(questions),
                "percentage": round(score / len(questions) * 100),
                "answers": answer_details,
                "recommendation": recommendation,
                "recommendation_error": recommendation_error,
                "all_correct": not wrong_questions,
            }
            st.session_state["show_results"] = True
            st.rerun()


# -----------------------------------------------------------------------------
# Persistent results display and PDF download
# -----------------------------------------------------------------------------
if st.session_state.get("show_results") and st.session_state.get("result_data"):
    result_data = st.session_state["result_data"]
    questions = st.session_state.get("questions", [])

    st.divider()
    st.header("📊 Результаты тестирования")
    metric_col1, metric_col2 = st.columns(2)
    with metric_col1:
        st.metric("Ваш результат", f"{result_data['score']} из {result_data['total']}")
    with metric_col2:
        st.metric("Правильные ответы", f"{result_data['percentage']}%")

    st.progress(result_data["percentage"] / 100)

    st.subheader("Разбор ответов")
    for index, answer in enumerate(result_data["answers"], start=1):
        with st.expander(
            f"{'✅' if answer['is_correct'] else '❌'} Вопрос {index}: "
            + ("Правильно" if answer["is_correct"] else "Есть ошибка")
        ):
            st.write(answer["question"])
            st.write(f"Ваш ответ: {answer['user_answer']}")
            st.write(f"Правильный ответ: {answer['correct_answer']}")
            st.write(f"Объяснение: {answer['explanation']}")

    if result_data["all_correct"]:
        st.success("Превосходно! Все ответы правильные. Дополнительное повторение не требуется.")
    elif result_data.get("recommendation"):
        st.subheader("🧠 Персональные рекомендации")
        st.markdown(result_data["recommendation"])
    elif result_data.get("recommendation_error"):
        st.warning(
            "Не удалось получить персональные рекомендации: "
            + result_data["recommendation_error"]
        )

    try:
        pdf_bytes = create_result_pdf(questions, result_data["score"])
        st.download_button(
            label="📄 Скачать результаты в PDF",
            data=pdf_bytes,
            file_name="EXAM_AI_results.pdf",
            mime="application/pdf",
            on_click="ignore",
            key="download_exam_result_pdf",
            use_container_width=True,
        )
    except Exception as error:
        st.warning(f"Не удалось создать PDF-отчёт: {error}")


# -----------------------------------------------------------------------------
# How it works — displayed once at the bottom
# -----------------------------------------------------------------------------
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
st.caption("EXAM.AI | Интеллектуальная система подготовки к экзаменам")
