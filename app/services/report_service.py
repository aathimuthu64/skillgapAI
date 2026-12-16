import os
from datetime import datetime
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def generate_user_pdf_report(
    output_path: str,
    user,
    latest_resume_data: dict,
    private_matches: list[dict],
    gov_results: list[dict],
    skill_gap_summary: dict,
    recommendations: dict,
) -> str:
    """Generate a structured PDF report using ReportLab and return output_path."""
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    doc = SimpleDocTemplate(
        output_path,
        pagesize=A4,
        rightMargin=0.6 * inch,
        leftMargin=0.6 * inch,
        topMargin=0.6 * inch,
        bottomMargin=0.6 * inch,
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ReportTitle",
        parent=styles["Heading1"],
        fontSize=16,
        textColor=colors.HexColor("#0d47a1"),
        spaceAfter=6,
    )
    h2_style = ParagraphStyle(
        "SectionHeader",
        parent=styles["Heading2"],
        fontSize=12,
        textColor=colors.HexColor("#1565c0"),
        spaceBefore=12,
        spaceAfter=6,
    )
    body_style = styles["BodyText"]
    body_style.fontSize = 9.5
    body_style.leading = 13

    story = []
    profile = user.profile

    # Title & Timestamp
    story.append(Paragraph("AI-Based Skill Gap Analyzer & Job Eligibility Report", title_style))
    story.append(
        Paragraph(
            f"Generated On: {datetime.now().strftime('%d %b %Y, %I:%M %p')} | Candidate: <b>{user.full_name}</b> ({user.email})",
            body_style,
        )
    )
    story.append(Spacer(1, 10))

    # 1. Profile Summary
    story.append(Paragraph("1. Verified Candidate Profile Summary", h2_style))
    skills_list = user.get_verified_skill_names()
    profile_rows = [
        ["Highest Qualification", (profile.highest_qualification if profile else None) or "Not specified"],
        ["College / University", (profile.college_university if profile else None) or "Not specified"],
        ["Graduation Year", str(profile.graduation_year) if profile and profile.graduation_year else "Not specified"],
        ["Experience", f"{profile.total_experience_years if profile else 0.0} year(s)"],
        ["Reservation Category", (profile.category if profile else None) or "Not specified"],
        ["Location", (profile.location if profile else None) or "Not specified"],
        ["Verified Skills", ", ".join(skills_list) if skills_list else "None added yet"],
    ]
    tbl = Table(profile_rows, colWidths=[1.9 * inch, 4.9 * inch])
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#e3f2fd")),
                ("TEXTCOLOR", (0, 0), (-1, -1), colors.black),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#bbdefb")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(tbl)

    # 2. Extracted Resume Snapshot
    story.append(Paragraph("2. Latest Resume Extraction Summary", h2_style))
    if latest_resume_data:
        story.append(
            Paragraph(
                f"Extracted Languages: {', '.join(latest_resume_data.get('programming_languages', [])) or 'None'}<br/>"
                f"Extracted Frameworks/DB/Tech: {', '.join(latest_resume_data.get('frameworks', []) + latest_resume_data.get('database_skills', []) + latest_resume_data.get('technical_skills', [])) or 'None'}<br/>"
                f"Projects Found: {len(latest_resume_data.get('projects', []))} | Certifications Found: {len(latest_resume_data.get('certifications', []))}",
                body_style,
            )
        )
    else:
        story.append(Paragraph("No resume uploaded yet. Report uses manually entered profile data.", body_style))

    # 3. Private Job Match Scores
    story.append(Paragraph("3. Top Private-Sector Job Recommendations (Prototype Matching)", h2_style))
    if private_matches:
        p_rows = [["Job Title", "Company", "Score", "Category", "Missing Skills"]]
        for m in private_matches[:8]:
            p_rows.append([
                Paragraph(m["title"][:45], body_style),
                Paragraph(m["company"][:30], body_style),
                f"{m['match_score']}%",
                m["match_category"],
                Paragraph(", ".join(m["missing_skills"][:4]) or "None", body_style),
            ])
        ptbl = Table(p_rows, colWidths=[1.8 * inch, 1.3 * inch, 0.7 * inch, 1.1 * inch, 1.9 * inch])
        ptbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0d47a1")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cfd8dc")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("PADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(ptbl)
    else:
        story.append(Paragraph("No private job matches evaluated yet.", body_style))

    # 4. Government Eligibility Results
    story.append(Paragraph("4. Government Job Preliminary Eligibility Results", h2_style))
    if gov_results:
        g_rows = [["Post / Recruitment", "Notification / Source", "Status"]]
        for g in gov_results[:8]:
            g_rows.append([
                Paragraph(f"{g['post_name']} ({g['department']})"[:65], body_style),
                Paragraph(f"{g['notification_number']} | {g['source']}"[:55], body_style),
                g["status"],
            ])
        gtbl = Table(g_rows, colWidths=[2.5 * inch, 2.5 * inch, 1.8 * inch])
        gtbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1565c0")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cfd8dc")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("PADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(gtbl)
        story.append(Spacer(1, 4))
        story.append(
            Paragraph(
                "<i>Note: Government eligibility checks are deterministic rule-based assessments on stored notification parameters. "
                "Final eligibility and selection belong solely to the recruiting authority.</i>",
                body_style,
            )
        )
    else:
        story.append(Paragraph("No government recruitments evaluated yet.", body_style))

    # 5. Skill Gap Summary
    story.append(Paragraph("5. Skill Gap Analysis Overview", h2_style))
    if skill_gap_summary:
        story.append(
            Paragraph(
                f"Target Role: <b>{skill_gap_summary.get('job_title', 'Selected Role')}</b> "
                f"(Skill Match: {skill_gap_summary.get('skill_match_percentage', 0)}%)<br/>"
                f"<b>Matched Skills:</b> {', '.join(skill_gap_summary.get('matched_skills', [])) or 'None'}<br/>"
                f"<b>Missing Skills:</b> {', '.join(skill_gap_summary.get('missing_skills', [])) or 'None'}",
                body_style,
            )
        )

    # 6. Career Recommendations
    story.append(Paragraph("6. Personalized Career Improvement Recommendations", h2_style))
    story.append(Paragraph(recommendations.get("summary", ""), body_style))
    story.append(Spacer(1, 4))
    langs = ", ".join(recommendations.get("languages_to_learn", [])) or "Maintain core languages"
    techs = ", ".join(recommendations.get("technical_skills_to_improve", [])) or "Deepen project stack"
    story.append(Paragraph(f"<b>Languages to Focus:</b> {langs}<br/><b>Technical Skills to Improve:</b> {techs}", body_style))
    for phase in recommendations.get("roadmap", []):
        story.append(Paragraph(f"• <b>{phase['phase']}:</b> {phase['action']}", body_style))

    doc.build(story)
    return output_path
