from datetime import datetime, timezone
from io import BytesIO
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


PRIMARY_COLOR = colors.HexColor("#4F46E5")  # Indigo 600
DARK_SLATE = colors.HexColor("#0F172A")
MUTED_SLATE = colors.HexColor("#475569")
LIGHT_BG = colors.HexColor("#F8FAFC")
BORDER_GRAY = colors.HexColor("#E2E8F0")


def _draw_header_footer(canvas, doc, lecture_title: str, doc_kind: str):
    canvas.saveState()
    width, height = A4

    # Top branded header bar
    canvas.setFillColor(PRIMARY_COLOR)
    canvas.rect(18 * mm, height - 18 * mm, 7 * mm, 7 * mm, fill=1, stroke=0)
    canvas.setFillColor(colors.white)
    canvas.setFont("Helvetica-Bold", 8)
    canvas.drawCentredString(21.5 * mm, height - 15.8 * mm, "AI")

    canvas.setFillColor(DARK_SLATE)
    canvas.setFont("Helvetica-Bold", 9.5)
    canvas.drawString(27 * mm, height - 15.2 * mm, "AI Lecture Intelligence")

    canvas.setFillColor(MUTED_SLATE)
    canvas.setFont("Helvetica", 8)
    canvas.drawRightString(width - 18 * mm, height - 15.2 * mm, doc_kind[:45])

    canvas.setStrokeColor(BORDER_GRAY)
    canvas.setLineWidth(0.6)
    canvas.line(18 * mm, height - 21 * mm, width - 18 * mm, height - 21 * mm)

    # Footer with page number
    canvas.line(18 * mm, 16 * mm, width - 18 * mm, 16 * mm)
    canvas.setFillColor(MUTED_SLATE)
    canvas.setFont("Helvetica", 8)
    canvas.drawString(18 * mm, 11 * mm, lecture_title[:65])
    canvas.drawRightString(width - 18 * mm, 11 * mm, f"Page {doc.page}")
    canvas.restoreState()


def _styles():
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "TitleCustom",
            parent=base["Heading1"],
            fontName="Helvetica-Bold",
            fontSize=18,
            leading=23,
            textColor=DARK_SLATE,
            spaceAfter=6,
        ),
        "meta": ParagraphStyle(
            "MetaCustom",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9,
            leading=13,
            textColor=MUTED_SLATE,
            spaceAfter=14,
        ),
        "h2": ParagraphStyle(
            "H2Custom",
            parent=base["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=12.5,
            leading=17,
            textColor=PRIMARY_COLOR,
            spaceBefore=12,
            spaceAfter=5,
        ),
        "h3": ParagraphStyle(
            "H3Custom",
            parent=base["Heading3"],
            fontName="Helvetica-Bold",
            fontSize=10.5,
            leading=14,
            textColor=DARK_SLATE,
            spaceBefore=7,
            spaceAfter=3,
        ),
        "body": ParagraphStyle(
            "BodyCustom",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9.8,
            leading=14.5,
            textColor=DARK_SLATE,
            spaceAfter=5,
        ),
        "bullet": ParagraphStyle(
            "BulletCustom",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9.6,
            leading=14,
            leftIndent=14,
            textColor=DARK_SLATE,
            spaceAfter=3,
        ),
    }


def _build_pdf(story: list[Any], lecture_title: str, doc_kind: str) -> bytes:
    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=26 * mm,
        bottomMargin=22 * mm,
        title=f"{lecture_title} - {doc_kind}",
    )
    doc.build(
        story,
        onFirstPage=lambda c, d: _draw_header_footer(c, d, lecture_title, doc_kind),
        onLaterPages=lambda c, d: _draw_header_footer(c, d, lecture_title, doc_kind),
    )
    return buf.getvalue()


def export_summary_pdf(lecture_title: str, summary_type: str, content: dict[str, Any], provider_used: str, model_used: str) -> bytes:
    st = _styles()
    date_str = datetime.now(timezone.utc).strftime("%B %d, %Y")
    story: list[Any] = [
        Paragraph(escape(content.get("lecture_title") or lecture_title), st["title"]),
        Paragraph(
            escape(f"Summary Type: {summary_type.replace('_', ' ').title()}  |  Generated: {date_str}  |  AI: {provider_used} ({model_used})"),
            st["meta"],
        ),
    ]

    if content.get("introduction"):
        story.append(Paragraph("1. Introduction", st["h2"]))
        story.append(Paragraph(escape(content["introduction"]), st["body"]))

    if content.get("main_topics"):
        story.append(Paragraph("2. Main Topics & Chapters", st["h2"]))
        for idx, topic in enumerate(content["main_topics"], 1):
            if isinstance(topic, dict):
                ts = f" ({topic.get('timestamp_range')})" if topic.get("timestamp_range") else ""
                story.append(Paragraph(escape(f"{idx}. {topic.get('title', 'Topic')}{ts}"), st["h3"]))
                if topic.get("summary"):
                    story.append(Paragraph(escape(topic["summary"]), st["body"]))
                for sub in topic.get("subtopics") or []:
                    story.append(Paragraph(f"• {escape(str(sub))}", st["bullet"]))
            else:
                story.append(Paragraph(f"• {escape(str(topic))}", st["bullet"]))

    if content.get("important_definitions"):
        story.append(Paragraph("3. Important Definitions", st["h2"]))
        for item in content["important_definitions"]:
            if isinstance(item, dict):
                story.append(
                    Paragraph(f"<b>{escape(str(item.get('term', '')))}:</b> {escape(str(item.get('definition', '')))}", st["bullet"])
                )

    if content.get("key_concepts"):
        story.append(Paragraph("4. Key Concepts", st["h2"]))
        for item in content["key_concepts"]:
            if isinstance(item, dict):
                story.append(
                    Paragraph(f"<b>{escape(str(item.get('concept', '')))}:</b> {escape(str(item.get('explanation', '')))}", st["bullet"])
                )

    if content.get("important_explanations"):
        story.append(Paragraph("5. Detailed Explanations", st["h2"]))
        for item in content["important_explanations"]:
            if isinstance(item, dict):
                story.append(Paragraph(escape(str(item.get("topic", "Explanation"))), st["h3"]))
                story.append(Paragraph(escape(str(item.get("explanation", ""))), st["body"]))
            else:
                story.append(Paragraph(f"• {escape(str(item))}", st["bullet"]))

    if content.get("examples_mentioned"):
        story.append(Paragraph("6. Examples Mentioned", st["h2"]))
        for item in content["examples_mentioned"]:
            if isinstance(item, dict):
                story.append(
                    Paragraph(f"<b>{escape(str(item.get('example', '')))}:</b> {escape(str(item.get('context', '')))}", st["bullet"])
                )

    if content.get("important_formulas"):
        story.append(Paragraph("7. Important Formulas", st["h2"]))
        for item in content["important_formulas"]:
            if isinstance(item, dict):
                story.append(
                    Paragraph(
                        f"<b>{escape(str(item.get('name', '')))}</b>: <font face='Courier'>{escape(str(item.get('formula', '')))}</font> — {escape(str(item.get('meaning', '')))}",
                        st["bullet"],
                    )
                )

    if content.get("key_takeaways"):
        story.append(Paragraph("8. Key Takeaways", st["h2"]))
        for tk in content["key_takeaways"]:
            story.append(Paragraph(f"• {escape(str(tk))}", st["bullet"]))

    if content.get("final_conclusion"):
        story.append(Paragraph("9. Final Conclusion", st["h2"]))
        story.append(Paragraph(escape(str(content["final_conclusion"])), st["body"]))

    return _build_pdf(story, lecture_title, "Lecture Summary")


def export_study_material_pdf(lecture_title: str, material_type: str, title: str, content: dict[str, Any]) -> bytes:
    st = _styles()
    date_str = datetime.now(timezone.utc).strftime("%B %d, %Y")
    story: list[Any] = [
        Paragraph(escape(title), st["title"]),
        Paragraph(escape(f"Type: {material_type.replace('_', ' ').title()}  |  Generated: {date_str}"), st["meta"]),
    ]

    def _render_dict_or_list(obj: Any, level: int = 0) -> None:
        if isinstance(obj, dict):
            for k, v in obj.items():
                heading = str(k).replace("_", " ").title()
                story.append(Paragraph(escape(heading), st["h2"] if level == 0 else st["h3"]))
                _render_dict_or_list(v, level + 1)
        elif isinstance(obj, list):
            for idx, item in enumerate(obj, 1):
                if isinstance(item, dict):
                    parts = [f"<b>{escape(str(k).replace('_', ' ').title())}:</b> {escape(str(v))}" for k, v in item.items() if v]
                    story.append(Paragraph(f"{idx}. " + " | ".join(parts), st["bullet"]))
                    story.append(Spacer(1, 3))
                else:
                    story.append(Paragraph(f"• {escape(str(item))}", st["bullet"]))
        else:
            story.append(Paragraph(escape(str(obj)), st["body"]))

    _render_dict_or_list(content)
    return _build_pdf(story, lecture_title, "Study Material")


def export_quiz_pdf(
    lecture_title: str,
    quiz_title: str,
    questions: list[Any],
    include_answers: bool = False,
) -> bytes:
    st = _styles()
    date_str = datetime.now(timezone.utc).strftime("%B %d, %Y")
    kind = "Quiz Answer Key" if include_answers else "Quiz Questions"
    story: list[Any] = [
        Paragraph(escape(quiz_title), st["title"]),
        Paragraph(escape(f"{kind}  |  Total Questions: {len(questions)}  |  Date: {date_str}"), st["meta"]),
    ]

    letters = ["A", "B", "C", "D"]
    for idx, q in enumerate(questions, 1):
        meta_tag = f"[{q.difficulty.upper()} | {q.topic}" + (f" | {q.timestamp_ref}" if q.timestamp_ref else "") + "]"
        story.append(Paragraph(f"<b>Q{idx}.</b> {escape(q.question_text)} <font size='8' color='#64748B'>{escape(meta_tag)}</font>", st["h3"]))
        if q.options_json:
            for opt_i, opt in enumerate(q.options_json):
                prefix = letters[opt_i] if opt_i < len(letters) else str(opt_i + 1)
                story.append(Paragraph(f"{prefix}. {escape(str(opt))}", st["bullet"]))
        if include_answers:
            story.append(Paragraph(f"<b>Answer:</b> <font color='#059669'>{escape(str(q.correct_answer))}</font>", st["bullet"]))
            story.append(Paragraph(f"<b>Explanation:</b> {escape(str(q.explanation))}", st["bullet"]))
        story.append(Spacer(1, 5))

    return _build_pdf(story, lecture_title, kind)


def export_quiz_report_pdf(lecture_title: str, quiz_title: str, attempt: Any, questions: list[Any]) -> bytes:
    st = _styles()
    date_str = datetime.now(timezone.utc).strftime("%B %d, %Y")
    story: list[Any] = [
        Paragraph(escape(f"Performance Report: {quiz_title}"), st["title"]),
        Paragraph(escape(f"Date: {date_str}  |  Score: {attempt.score_percent}% ({attempt.correct_count}/{attempt.total_questions})"), st["meta"]),
    ]

    summary_table = Table(
        [
            ["Total Questions", "Correct", "Incorrect", "Unanswered", "Score"],
            [
                str(attempt.total_questions),
                str(attempt.correct_count),
                str(attempt.incorrect_count),
                str(attempt.unanswered_count),
                f"{attempt.score_percent}%",
            ],
        ],
        colWidths=[34 * mm, 30 * mm, 30 * mm, 34 * mm, 30 * mm],
    )
    summary_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), PRIMARY_COLOR),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("GRID", (0, 0), (-1, -1), 0.5, BORDER_GRAY),
                ("BACKGROUND", (0, 1), (-1, 1), LIGHT_BG),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(summary_table)
    story.append(Spacer(1, 10))

    if attempt.topic_breakdown_json:
        story.append(Paragraph("Topic-wise Performance", st["h2"]))
        rows = [["Topic", "Correct", "Total", "Accuracy"]]
        for item in attempt.topic_breakdown_json:
            rows.append([str(item["topic"])[:45], str(item["correct"]), str(item["total"]), f"{item['accuracy_percent']}%"])
        tbl = Table(rows, colWidths=[80 * mm, 26 * mm, 26 * mm, 28 * mm])
        tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), DARK_SLATE),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                    ("GRID", (0, 0), (-1, -1), 0.5, BORDER_GRAY),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        story.append(tbl)

    if attempt.weak_areas_json:
        story.append(Paragraph("Areas Requiring Improvement", st["h2"]))
        for area in attempt.weak_areas_json:
            story.append(Paragraph(f"• {escape(str(area))}", st["bullet"]))

    ans_map = {a.question_id: a for a in attempt.answers}
    story.append(Paragraph("Question Review", st["h2"]))
    for idx, q in enumerate(questions, 1):
        ans = ans_map.get(q.id)
        user_val = ans.user_answer if ans and ans.user_answer else "Unanswered"
        badge = "CORRECT" if (ans and ans.is_correct) else "INCORRECT"
        story.append(Paragraph(f"<b>Q{idx}.</b> {escape(q.question_text)} <b>[{badge}]</b>", st["h3"]))
        story.append(Paragraph(f"Your Answer: {escape(str(user_val))} | Correct Answer: {escape(str(q.correct_answer))}", st["bullet"]))
        story.append(Paragraph(f"Explanation: {escape(str(q.explanation))}", st["bullet"]))

    return _build_pdf(story, lecture_title, "Quiz Performance Report")
