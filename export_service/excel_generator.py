"""
Excel Generator Service for IntelliHire AI.
Uses openpyxl to compile stylized spreadsheet reports.
"""
from io import BytesIO
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from datetime import datetime

# ---------------------------------------------------------------------------
# Visual Styles
# ---------------------------------------------------------------------------
FONT_FAMILY = "Segoe UI"
COLOR_HEADER_BG = "4F46E5"      # Indigo Primary
COLOR_HEADER_TEXT = "FFFFFF"
COLOR_ZEBRA_BG = "F8FAFc"       # Very light slate/grey
COLOR_BORDER = "E2E8F0"

font_title = Font(name=FONT_FAMILY, size=16, bold=True, color="1E293B")
font_subtitle = Font(name=FONT_FAMILY, size=10, italic=True, color="64748B")
font_header = Font(name=FONT_FAMILY, size=11, bold=True, color=COLOR_HEADER_TEXT)
font_bold_data = Font(name=FONT_FAMILY, size=10, bold=True, color="0F172A")
font_normal_data = Font(name=FONT_FAMILY, size=10, color="334155")
font_kpi_value = Font(name=FONT_FAMILY, size=14, bold=True, color="4F46E5")

fill_header = PatternFill(start_color=COLOR_HEADER_BG, end_color=COLOR_HEADER_BG, fill_type="solid")
fill_zebra = PatternFill(start_color=COLOR_ZEBRA_BG, end_color=COLOR_ZEBRA_BG, fill_type="solid")
fill_success = PatternFill(start_color="DCFCE7", end_color="DCFCE7", fill_type="solid") # Soft green
fill_danger = PatternFill(start_color="FEE2E2", end_color="FEE2E2", fill_type="solid")  # Soft red
fill_warning = PatternFill(start_color="FEF3C7", end_color="FEF3C7", fill_type="solid") # Soft amber

border_thin = Border(
    left=Side(style='thin', color=COLOR_BORDER),
    right=Side(style='thin', color=COLOR_BORDER),
    top=Side(style='thin', color=COLOR_BORDER),
    bottom=Side(style='thin', color=COLOR_BORDER)
)

align_left = Alignment(horizontal='left', vertical='center')
align_right = Alignment(horizontal='right', vertical='center')
align_center = Alignment(horizontal='center', vertical='center')
align_header = Alignment(horizontal='center', vertical='center', wrap_text=True)

# ---------------------------------------------------------------------------
# Formatting Helpers
# ---------------------------------------------------------------------------
def _style_worksheet(ws):
    """Enable grid lines and configure basic tab view setup."""
    ws.views.sheetView[0].showGridLines = True

def _autofit_columns(ws, max_width_padding=3, min_width=10):
    """Dynamically adjust all column widths to prevent data truncation."""
    for col in ws.columns:
        max_len = 0
        col_letter = get_column_letter(col[0].column)
        for cell in col:
            # Check cell value representation len
            if cell.value:
                val_str = str(cell.value)
                # Handle cell formula or multiline text line count safely
                lines = val_str.split("\n")
                for line in lines:
                    if len(line) > max_len:
                        max_len = len(line)
        ws.column_dimensions[col_letter].width = max(max_len + max_width_padding, min_width)


# ---------------------------------------------------------------------------
# Excel Generation Functions
# ---------------------------------------------------------------------------
def generate_candidates_excel(candidates_data) -> bytes:
    """
    Generate an Excel sheet containing candidate listings, keeping filters.
    """
    wb = Workbook()
    ws = wb.active
    ws.title = "Candidates Database"
    _style_worksheet(ws)
    
    # Title Block
    ws.append([])
    ws.cell(row=2, column=2, value="INTELLIHIRE AI — CANDIDATE RECORD EXPORT").font = font_title
    ws.cell(row=3, column=2, value=f"Generated on {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}").font = font_subtitle
    ws.append([])
    ws.append([])
    
    # Headers
    headers = [
        "Candidate ID", "Name", "Email", "Phone", "Experience (Yrs)", 
        "Education Level", "ATS Score", "ML Score", "Hiring Probability", 
        "Predicted Role", "Verdict", "Shortlisted", "Skills"
    ]
    
    start_row = 6
    ws.row_dimensions[start_row].height = 28
    for col_idx, h in enumerate(headers, start=2):
        cell = ws.cell(row=start_row, column=col_idx, value=h)
        cell.font = font_header
        cell.fill = fill_header
        cell.alignment = align_header
        cell.border = border_thin
        
    # Data Rows
    current_row = start_row + 1
    for idx, c in enumerate(candidates_data):
        ws.row_dimensions[current_row].height = 20
        row_data = [
            c.get("id"),
            c.get("name"),
            c.get("email"),
            c.get("phone"),
            c.get("experience"),
            c.get("education"),
            c.get("ats_score"),
            c.get("ml_score"),
            c.get("hiring_prob"),
            c.get("predicted_role"),
            c.get("verdict"),
            "Yes" if c.get("is_shortlisted") else "No",
            ", ".join(c.get("skills", []))
        ]
        
        # Zebra striping background
        row_fill = fill_zebra if idx % 2 == 1 else PatternFill(fill_type=None)
        
        for col_idx, val in enumerate(row_data, start=2):
            cell = ws.cell(row=current_row, column=col_idx, value=val)
            cell.font = font_normal_data
            cell.border = border_thin
            if row_fill.fill_type:
                cell.fill = row_fill
                
            # Formatting alignments
            if col_idx in [2, 6, 8, 9, 10]:  # Numeric cells (ID, Exp, Scores, Prob)
                cell.alignment = align_center
                if col_idx in [8, 9, 10] and val is not None:
                    cell.number_format = "0"
            elif col_idx in [12, 13]:         # Verdict, Shortlisted
                cell.alignment = align_center
                # Soft color cell depending on verdict
                if col_idx == 12: # Verdict
                    v_lower = str(val).lower()
                    if "strong" in v_lower:
                        cell.fill = fill_success
                    elif "reject" in v_lower:
                        cell.fill = fill_danger
                    elif "possible" in v_lower:
                        cell.fill = fill_warning
                elif col_idx == 13 and val == "Yes":
                    cell.fill = fill_success
            else:
                cell.alignment = align_left
                
        current_row += 1

    _autofit_columns(ws)
    
    # Save to buffer
    buffer = BytesIO()
    wb.save(buffer)
    excel_bytes = buffer.getvalue()
    buffer.close()
    return excel_bytes


def generate_analytics_excel(kpi, experience, verdicts, jobs_list, email_logs_data) -> bytes:
    """
    Generate a 3-sheet Excel report of platforms metrics, job status, and logs.
    """
    wb = Workbook()
    
    # ── Sheet 1: Overview & Metrics ─────────────────────────────────────────
    ws1 = wb.active
    ws1.title = "Platform Summary"
    _style_worksheet(ws1)
    
    ws1.cell(row=2, column=2, value="INTELLIHIRE AI — PLATFORM METRICS SUMMARY").font = font_title
    ws1.cell(row=3, column=2, value=f"Generated on {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}").font = font_subtitle
    
    # Key KPI cards (Side-by-side style)
    kpis = [
        ("Total Uploads", kpi.get("total_resumes", 0)),
        ("Job Openings", kpi.get("total_jobs", 0)),
        ("Shortlisted", kpi.get("shortlisted", 0)),
        ("Avg ATS Score", f"{kpi.get('avg_ats', 0)}%")
    ]
    
    ws1.row_dimensions[5].height = 18
    ws1.row_dimensions[6].height = 24
    for idx, (label, val) in enumerate(kpis, start=2):
        # Header cell
        lbl_cell = ws1.cell(row=5, column=idx, value=label)
        lbl_cell.font = font_bold_data
        lbl_cell.alignment = align_center
        lbl_cell.fill = PatternFill(start_color="F1F5F9", end_color="F1F5F9", fill_type="solid")
        lbl_cell.border = border_thin
        
        # Value cell
        val_cell = ws1.cell(row=6, column=idx, value=val)
        val_cell.font = font_kpi_value
        val_cell.alignment = align_center
        val_cell.border = border_thin
        
    # Experience Summary table
    ws1.cell(row=9, column=2, value="CANDIDATE EXPERIENCE SPLIT").font = font_bold_data
    ws1.cell(row=10, column=2, value="Experience").font = font_header
    ws1.cell(row=10, column=2).fill = fill_header
    ws1.cell(row=10, column=3, value="Count").font = font_header
    ws1.cell(row=10, column=3).fill = fill_header
    ws1.cell(row=10, column=2).alignment = align_center
    ws1.cell(row=10, column=3).alignment = align_center
    
    r = 11
    for k, v in zip(experience.get("labels", []), experience.get("values", [])):
        c1 = ws1.cell(row=r, column=2, value=k)
        c2 = ws1.cell(row=r, column=3, value=v)
        c1.border = border_thin
        c2.border = border_thin
        c1.alignment = align_left
        c2.alignment = align_center
        r += 1
        
    # Verdicts Summary table
    ws1.cell(row=9, column=5, value="CANDIDATE HIRING VERDICTS").font = font_bold_data
    ws1.cell(row=10, column=5, value="Verdict").font = font_header
    ws1.cell(row=10, column=5).fill = fill_header
    ws1.cell(row=10, column=6, value="Count").font = font_header
    ws1.cell(row=10, column=6).fill = fill_header
    ws1.cell(row=10, column=5).alignment = align_center
    ws1.cell(row=10, column=6).alignment = align_center
    
    r_v = 11
    for k, v in zip(verdicts.get("labels", []), verdicts.get("values", [])):
        c1 = ws1.cell(row=r_v, column=5, value=k)
        c2 = ws1.cell(row=r_v, column=6, value=v)
        c1.border = border_thin
        c2.border = border_thin
        c1.alignment = align_left
        c2.alignment = align_center
        
        # Color match verdicts
        if "strong" in str(k).lower():
            c1.fill = fill_success
        elif "reject" in str(k).lower():
            c1.fill = fill_danger
        elif "possible" in str(k).lower():
            c1.fill = fill_warning
            
        r_v += 1
        
    _autofit_columns(ws1)
    
    # ── Sheet 2: Job Openings Status ────────────────────────────────────────
    ws2 = wb.create_sheet(title="Job Postings")
    _style_worksheet(ws2)
    
    ws2.cell(row=2, column=2, value="INTELLIHIRE AI — JOB OPENINGS PIPELINE").font = font_title
    
    j_headers = ["Job ID", "Job Title", "Required Skills", "Applicants Count", "Shortlisted Count"]
    ws2.row_dimensions[4].height = 26
    for idx, jh in enumerate(j_headers, start=2):
        cell = ws2.cell(row=4, column=idx, value=jh)
        cell.font = font_header
        cell.fill = fill_header
        cell.alignment = align_header
        cell.border = border_thin
        
    r_j = 5
    for idx, job_stat in enumerate(jobs_list):
        job = job_stat["job"]
        ws2.row_dimensions[r_j].height = 20
        row_fill = fill_zebra if idx % 2 == 1 else PatternFill(fill_type=None)
        
        vals = [job.id, job.title, job.required_skills, job_stat["applicants"], job_stat["shortlisted"]]
        for col_idx, val in enumerate(vals, start=2):
            cell = ws2.cell(row=r_j, column=col_idx, value=val)
            cell.font = font_normal_data
            cell.border = border_thin
            if row_fill.fill_type:
                cell.fill = row_fill
                
            if col_idx in [2, 5, 6]:
                cell.alignment = align_center
            else:
                cell.alignment = align_left
        r_j += 1
        
    _autofit_columns(ws2)
    
    # ── Sheet 3: Recent Activity (Email log audits) ─────────────────────────
    ws3 = wb.create_sheet(title="Email Dispatch Audit")
    _style_worksheet(ws3)
    
    ws3.cell(row=2, column=2, value="INTELLIHIRE AI — SYSTEM COMMUNICATION AUDIT").font = font_title
    
    el_headers = ["Log ID", "Recipient Email", "Communication Type", "Subject", "Status", "Error details", "Sent Time"]
    ws3.row_dimensions[4].height = 26
    for idx, elh in enumerate(el_headers, start=2):
        cell = ws3.cell(row=4, column=idx, value=elh)
        cell.font = font_header
        cell.fill = fill_header
        cell.alignment = align_header
        cell.border = border_thin
        
    r_el = 5
    for idx, log in enumerate(email_logs_data):
        ws3.row_dimensions[r_el].height = 20
        row_fill = fill_zebra if idx % 2 == 1 else PatternFill(fill_type=None)
        
        vals = [
            log.id,
            log.recipient,
            log.email_type,
            log.subject,
            log.status,
            log.error_message or "",
            log.sent_at.strftime("%Y-%m-%d %H:%M:%S") if log.sent_at else ""
        ]
        
        for col_idx, val in enumerate(vals, start=2):
            cell = ws3.cell(row=r_el, column=col_idx, value=val)
            cell.font = font_normal_data
            cell.border = border_thin
            if row_fill.fill_type:
                cell.fill = row_fill
                
            if col_idx in [2, 4, 6, 8]:
                cell.alignment = align_center
            else:
                cell.alignment = align_left
                
            if col_idx == 6: # Status
                if str(val).lower() == "sent":
                    cell.fill = fill_success
                else:
                    cell.fill = fill_danger
        r_el += 1
        
    _autofit_columns(ws3)

    # Save to buffer
    buffer = BytesIO()
    wb.save(buffer)
    excel_bytes = buffer.getvalue()
    buffer.close()
    return excel_bytes
