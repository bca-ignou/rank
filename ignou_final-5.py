import requests
from bs4 import BeautifulSoup
import re
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
import time
from datetime import datetime

BASE_URL = 'https://gradecard.ignou.ac.in/gradecard/'
HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
    'Referer': BASE_URL
}

# ══════════════════════════════════════════════════════════════
# CONFIGURATION — EDIT THIS SECTION ONLY
# ══════════════════════════════════════════════════════════════

# '1' = BCA/MCA/PGDCA/MP/MPB/MBF  '2' = BDP/BA/BCOM/BSC
# '4' = CBCS Programmes            '3' = Other Programmes
CATEGORY = '1'

ALL_PROGRAMMES = {
    '1': ['BCA','BCAOL','BCA_NEW','BCA_NEWOL','MCA','MCAOL','MCA_NEW','MCA_NEWOL',
          'MP','MPB','MBF','PGDCA','PGDCA_NEW','PGDHRM','PGDFM','PGDOM','PGDMM','PGDFMP'],
    '2': ['BDP','BA','BCOM','BSC','ASSO'],
    '4': ['BCOMG','BAG','BSCG','BSWG','BLIS'],
    '3': ['MARD','MPS','MSO','MEC','MEG','MHD','MPA','PGDT','PGDRD','PGDIS'],
}

# ── Load Course Credits from credits.txt ─────────────────────
# credits.txt format (one course per line):
#   BCS011 = 4
#   BCSL013 = 2
#   MCS011 = 4
# Lines starting with # are treated as comments and ignored.
def load_credits(filepath='credits.txt'):
    credits = {}
    try:
        with open(filepath, 'r') as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith('#'):
                    continue
                if '=' in line:
                    parts = line.split('=', 1)
                    course = parts[0].strip().upper()
                    try:
                        credit = int(parts[1].strip())
                        credits[course] = credit
                    except ValueError:
                        print(f"  ⚠ Skipping invalid line in credits.txt: {line}")
        print(f"✅ Loaded {len(credits)} course credits from '{filepath}'")
    except FileNotFoundError:
        print(f"❌ ERROR: '{filepath}' not found!")
        print("   Please create credits.txt with format:  COURSE_CODE = CREDITS")
        print("   Example:")
        print("     BCS011 = 4")
        print("     BCSL013 = 2")
        raise SystemExit(1)
    return credits

COURSE_CREDITS = load_credits('credits.txt')

# ── Load Enrollment Numbers ───────────────────────────────────
with open('enrollments.txt', 'r') as f:
    ENROLLMENT_NUMBERS = [line.strip() for line in f if line.strip()]
print(f"✅ Loaded {len(ENROLLMENT_NUMBERS)} enrollment numbers")

# ─────────────────────────────────────────────────────────────

OUTPUT_FILE = 'IGNOU_Results.xlsx'
DELAY_BETWEEN_STUDENTS = 1.5
DELAY_BETWEEN_PROGRAMMES = 0.5

# ══════════════════════════════════════════════════════════════

# ── Grading helpers ───────────────────────────────────────────
def get_grade(final_marks):
    if final_marks is None: return 'Ab', 0
    if final_marks >= 85: return 'O',  10
    if final_marks >= 75: return 'A+', 9
    if final_marks >= 65: return 'A',  8
    if final_marks >= 55: return 'B+', 7
    if final_marks >= 50: return 'B',  6
    if final_marks >= 40: return 'C',  5
    if final_marks >= 35: return 'D',  4
    return 'F', 0

def safe_float(val):
    try: return float(val)
    except: return None

def get_gender(full_name):
    try:
        first_name = full_name.strip().split()[0].lower()
        resp = requests.get(f'https://api.genderize.io/?name={first_name}', timeout=5)
        data = resp.json()
        gender = data.get('gender')
        if gender == 'male':   return 'Male'
        if gender == 'female': return 'Female'
        return 'Unknown'
    except Exception:
        return 'Unknown'

def calc_final(asgn, theory, practical):
    a  = safe_float(asgn)
    t  = safe_float(theory)
    pr = safe_float(practical)
    term_end = t if t is not None else pr
    if a is None and term_end is None: return None
    a        = a        or 0
    term_end = term_end or 0
    return round(a * 0.30 + term_end * 0.70, 2)

def get_credit_for_course(course_code):
    """Look up credit from loaded credits.txt. Warn if missing."""
    code = course_code.strip().upper()
    if code in COURSE_CREDITS:
        return COURSE_CREDITS[code], False   # (credit, is_missing)
    else:
        print(f"\n  ⚠ WARNING: '{course_code}' not found in credits.txt — credit set to '?' ")
        return None, True                    # missing flag

# ── ASP.NET form helpers ──────────────────────────────────────
def get_tokens(session):
    resp = session.get(BASE_URL, headers=HEADERS)
    soup = BeautifulSoup(resp.text, 'html.parser')
    return {
        '__VIEWSTATE':          soup.find('input', {'id': '__VIEWSTATE'})['value'],
        '__VIEWSTATEGENERATOR': soup.find('input', {'id': '__VIEWSTATEGENERATOR'})['value'],
        '__EVENTVALIDATION':    soup.find('input', {'id': '__EVENTVALIDATION'})['value'],
    }

def trigger_category(session, tokens, category):
    data = {
        '__EVENTTARGET': 'ddlGradecardfor',
        '__EVENTARGUMENT': '', '__LASTFOCUS': '',
        '__VIEWSTATE':          tokens['__VIEWSTATE'],
        '__VIEWSTATEGENERATOR': tokens['__VIEWSTATEGENERATOR'],
        '__EVENTVALIDATION':    tokens['__EVENTVALIDATION'],
        'ddlGradecardfor': category, 'ddlProgram': '', 'txtEnrno': '',
        'ScriptManager1': 'UpdatePanel1|ddlGradecardfor', '__ASYNCPOST': 'true',
    }
    ajax_headers = {**HEADERS,
                    'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8',
                    'X-Requested-With': 'XMLHttpRequest', 'X-MicrosoftAjax': 'Delta=true'}
    resp = session.post(BASE_URL, data=data, headers=ajax_headers)
    vs = re.search(r'__VIEWSTATE\|([^|]+)\|', resp.text)
    ev = re.search(r'__EVENTVALIDATION\|([^|]+)\|', resp.text)
    if vs: tokens['__VIEWSTATE']       = vs.group(1)
    if ev: tokens['__EVENTVALIDATION'] = ev.group(1)
    return tokens

def fetch_gradecard(session, tokens, category, programme, enrollment):
    data = {
        '__EVENTTARGET': '', '__EVENTARGUMENT': '', '__LASTFOCUS': '',
        '__VIEWSTATE':          tokens['__VIEWSTATE'],
        '__VIEWSTATEGENERATOR': tokens['__VIEWSTATEGENERATOR'],
        '__EVENTVALIDATION':    tokens['__EVENTVALIDATION'],
        'ddlGradecardfor': category, 'ddlProgram': programme,
        'txtEnrno': enrollment, 'btnlogin': 'Search',
    }
    resp = session.post(BASE_URL, data=data,
                        headers={**HEADERS, 'Content-Type': 'application/x-www-form-urlencoded'})
    return resp.text

def fetch_with_auto_detect(session, enrollment, category):
    for prog in ALL_PROGRAMMES.get(category, []):
        try:
            tokens = get_tokens(session)
            tokens = trigger_category(session, tokens, category)
            html   = fetch_gradecard(session, tokens, category, prog, enrollment)
            if 'COURSE' in html and 'Asgn1' in html:
                return html, prog
            time.sleep(DELAY_BETWEEN_PROGRAMMES)
        except Exception:
            time.sleep(DELAY_BETWEEN_PROGRAMMES)
    return None, None

# ── Parser ────────────────────────────────────────────────────
def parse_result(html, enrollment, programme):
    soup = BeautifulSoup(html, 'html.parser')
    student_name, prog_code = '', programme

    for row in soup.find_all('tr'):
        cells = [td.get_text(strip=True) for td in row.find_all(['td','th'])]
        for j, cell in enumerate(cells):
            if cell == 'Name:'             and j+1 < len(cells): student_name = cells[j+1]
            if cell == 'Programme Code:'   and j+1 < len(cells): prog_code    = cells[j+1]

    marks_table = None
    for table in soup.find_all('table'):
        rows = table.find_all('tr')
        if not rows: continue
        headers = [th.get_text(strip=True) for th in rows[0].find_all(['th','td'])]
        if 'COURSE' in headers and 'Asgn1' in headers:
            marks_table = table; break

    if not marks_table: return [], 'No Data'

    rows    = marks_table.find_all('tr')
    headers = [th.get_text(strip=True) for th in rows[0].find_all(['th','td'])]
    colidx  = {h: i for i, h in enumerate(headers)}
    records = []

    for row in rows[1:]:
        cells = [td.get_text(strip=True) for td in row.find_all(['td','th'])]
        if not cells or all(c == '' for c in cells): continue

        def get(key, _cells=cells, _col=colidx):
            i = _col.get(key)
            return _cells[i] if i is not None and i < len(_cells) else ''

        course    = get('COURSE')
        asgn1     = get('Asgn1')
        theory    = get('TERM END THEORY')
        status    = get('STATUS')
        practical = get('TERM END PRACTICAL')

        final        = calc_final(asgn1, theory, practical)
        letter, gp   = get_grade(final)
        credits, missing = get_credit_for_course(course)

        # If credit is missing, still record the row but mark it clearly
        credit_val  = credits if credits is not None else 'MISSING'
        cxgp        = round(credits * gp, 2) if credits is not None else 'MISSING'

        records.append({
            'Enrollment No':      enrollment,
            'Student Name':       student_name,
            'Programme':          prog_code,
            'Course Code':        course,
            'Credits':            credit_val,
            'Asgn1':              asgn1,
            'LAB1':               get('LAB1'),
            'LAB2':               get('LAB2'),
            'LAB3':               get('LAB3'),
            'LAB4':               get('LAB4'),
            'Term End Theory':    theory,
            'Term End Practical': practical,
            'Final Marks':        final if final is not None else '',
            'Letter Grade':       letter,
            'Grade Point':        gp,
            'Credit x GP':        cxgp,
            'Status':             status,
        })

    return records, ('OK' if records else 'No Data')

# ── Excel writer ──────────────────────────────────────────────
def save_to_excel(all_records, not_found_list):
    wb       = openpyxl.Workbook()
    thin     = Side(style='thin', color='CCCCCC')
    border   = Border(left=thin, right=thin, top=thin, bottom=thin)
    ca       = Alignment(horizontal='center', vertical='center')
    ca_wrap  = Alignment(horizontal='center', vertical='center', wrap_text=True)
    hdr_font = Font(name='Calibri', bold=True, color='FFFFFF', size=11)
    hdr_fill = PatternFill('solid', fgColor='0F5092')
    alt_fill = PatternFill('solid', fgColor='EBF3FB')
    warn_fill= PatternFill('solid', fgColor='FFF2CC')   # yellow for MISSING credits

    # ── Sheet 1 : Detailed Results ────────────────────────
    ws = wb.active
    ws.title = 'Grade Card Results'
    columns    = ['Enrollment No','Student Name','Programme','Course Code','Credits',
                  'Asgn1','LAB1','LAB2','LAB3','LAB4','Term End Theory',
                  'Term End Practical','Final Marks','Letter Grade','Grade Point',
                  'Credit x GP','Status']
    col_widths = [15,28,12,13,8,8,8,8,8,8,16,18,13,13,12,12,15]
    last_col   = get_column_letter(len(columns))

    ws.merge_cells(f'A1:{last_col}1')
    ws['A1'] = 'IGNOU Grade Card Results'
    ws['A1'].font      = Font(name='Calibri', bold=True, size=14, color='0F5092')
    ws['A1'].alignment = Alignment(horizontal='center', vertical='center')
    ws.row_dimensions[1].height = 30

    ws.merge_cells(f'A2:{last_col}2')
    ws['A2'] = (f"Generated: {datetime.now().strftime('%d-%b-%Y %I:%M %p')} | "
                f"Category: {CATEGORY} | Total Records: {len(all_records)} | "
                f"Credits loaded from: credits.txt ({len(COURSE_CREDITS)} courses)")
    ws['A2'].font      = Font(name='Calibri', size=10, color='666666')
    ws['A2'].alignment = Alignment(horizontal='center')
    ws.row_dimensions[2].height = 16

    for ci, col in enumerate(columns, 1):
        c = ws.cell(row=3, column=ci, value=col)
        c.font = hdr_font; c.fill = hdr_fill; c.alignment = ca_wrap; c.border = border
    ws.row_dimensions[3].height = 35

    for ri, rec in enumerate(all_records, 4):
        is_missing_credit = rec.get('Credits') == 'MISSING'
        row_fill = warn_fill if is_missing_credit else (alt_fill if ri % 2 == 0 else None)
        for ci, col in enumerate(columns, 1):
            val = rec.get(col, '')
            c   = ws.cell(row=ri, column=ci, value=val)
            c.alignment = ca; c.border = border
            if row_fill: c.fill = row_fill
            if col == 'Credits' and val == 'MISSING':
                c.font = Font(name='Calibri', bold=True, color='CC0000')
            elif col == 'Credit x GP' and val == 'MISSING':
                c.font = Font(name='Calibri', bold=True, color='CC0000')
            elif col == 'Status':
                c.font = Font(name='Calibri', bold=True,
                              color='1E7B1E' if val == 'COMPLETED' else 'CC0000')
            elif col == 'Letter Grade':
                color_map = {'O':'1E7B1E','A+':'2E75B6','A':'2E75B6',
                             'B+':'7030A0','B':'7030A0','C':'FF8C00',
                             'D':'FF8C00','F':'CC0000','Ab':'999999'}
                c.font = Font(name='Calibri', bold=True,
                              color=color_map.get(str(val), '000000'))
            elif col == 'Final Marks' and val != '':
                try:
                    c.number_format = '0.00'
                    c.value = float(val)
                except: pass

    for ci, w in enumerate(col_widths, 1):
        ws.column_dimensions[get_column_letter(ci)].width = w
    ws.freeze_panes = 'A4'

    # ── Sheet 2 : Student Summary (CGPA) ──────────────────
    ws2 = wb.create_sheet('Student Summary')
    ws2.merge_cells('A1:J1')
    ws2['A1'] = 'IGNOU Student CGPA Summary'
    ws2['A1'].font      = Font(name='Calibri', bold=True, size=14, color='0F5092')
    ws2['A1'].alignment = Alignment(horizontal='center', vertical='center')
    ws2.row_dimensions[1].height = 30

    sum_cols   = ['Enrollment No','Student Name','Gender','Programme',
                  'Total Courses','Completed','Not Completed',
                  'Total Credits','Credits Earned','CGPA','Performance']
    sum_widths = [15, 28, 10, 12, 14, 11, 14, 13, 14, 10, 16]

    for ci, col in enumerate(sum_cols, 1):
        c = ws2.cell(row=2, column=ci, value=col)
        c.font = hdr_font; c.fill = hdr_fill; c.alignment = ca_wrap; c.border = border
    ws2.row_dimensions[2].height = 35

    from collections import defaultdict
    groups = defaultdict(list)
    for rec in all_records:
        groups[rec['Enrollment No']].append(rec)

    def perf_label(cgpa):
        if cgpa >= 9: return 'Outstanding'
        if cgpa >= 7: return 'Excellent'
        if cgpa >= 5: return 'Average'
        return 'Needs Improvement'

    for ri, (enr, recs) in enumerate(groups.items(), 3):
        total_courses = len(recs)
        completed     = sum(1 for r in recs if r['Status'] == 'COMPLETED')
        not_completed = total_courses - completed

        # Only include rows where credits are numeric (skip MISSING)
        valid_recs    = [r for r in recs if isinstance(r['Credits'], int)]
        total_credits = sum(r['Credits'] for r in valid_recs)
        earned_credits= sum(r['Credits'] for r in valid_recs if r['Status'] == 'COMPLETED')
        sum_cxgp      = sum(r['Credit x GP'] for r in valid_recs
                            if isinstance(r['Credit x GP'], (int, float)))
        cgpa          = round(sum_cxgp / total_credits, 2) if total_credits > 0 else 0

        missing_count = len(recs) - len(valid_recs)
        perf          = perf_label(cgpa) if not missing_count else f'{perf_label(cgpa)} ({missing_count} credits missing)'
        gender        = get_gender(recs[0]['Student Name'])

        row_data = [enr, recs[0]['Student Name'], gender, recs[0]['Programme'],
                    total_courses, completed, not_completed,
                    total_credits, earned_credits, cgpa, perf]
        fill = alt_fill if ri % 2 == 0 else None

        for ci, val in enumerate(row_data, 1):
            c = ws2.cell(row=ri, column=ci, value=val)
            c.alignment = ca; c.border = border
            if fill: c.fill = fill
            if ci == 3:
                c.font = Font(name='Calibri', bold=True,
                              color='2E75B6' if val == 'Male' else
                                    ('C0427A' if val == 'Female' else '999999'))
            if ci == 10:
                c.number_format = '0.00'
                c.font = Font(name='Calibri', bold=True, size=12,
                              color='1E7B1E' if cgpa >= 7 else
                                    ('FF8C00' if cgpa >= 5 else 'CC0000'))
            if ci == 11:
                c.font = Font(name='Calibri', bold=True,
                              color='1E7B1E' if cgpa >= 7 else
                                    ('FF8C00' if cgpa >= 5 else 'CC0000'))

    for ci, w in enumerate(sum_widths, 1):
        ws2.column_dimensions[get_column_letter(ci)].width = w
    ws2.freeze_panes = 'A3'

    # ── Sheet 3 : Grade Scale Reference ───────────────────
    ws3 = wb.create_sheet('Grade Scale')
    ws3.merge_cells('A1:D1')
    ws3['A1'] = 'IGNOU Grading Scale'
    ws3['A1'].font      = Font(name='Calibri', bold=True, size=13, color='0F5092')
    ws3['A1'].alignment = Alignment(horizontal='center')
    ws3.row_dimensions[1].height = 25

    for ci, h in enumerate(['Letter Grade','Description','Grade Point','Marks Range'], 1):
        c = ws3.cell(row=2, column=ci, value=h)
        c.font = hdr_font; c.fill = hdr_fill; c.alignment = ca; c.border = border

    grade_data = [
        ('O',  'Outstanding',   10, '>= 85'),
        ('A+', 'Excellent',      9, '>= 75 to < 85'),
        ('A',  'Very Good',      8, '>= 65 to < 75'),
        ('B+', 'Good',           7, '>= 55 to < 65'),
        ('B',  'Above Average',  6, '>= 50 to < 55'),
        ('C',  'Average',        5, '>= 40 to < 50'),
        ('D',  'Pass',           4, '>= 35 to < 40'),
        ('F',  'Fail',           0, '< 35'),
        ('Ab', 'Absent',         0, 'Absent'),
    ]
    color_map2 = {'O':'1E7B1E','A+':'2E75B6','A':'2E75B6','B+':'7030A0',
                  'B':'7030A0','C':'FF8C00','D':'FF8C00','F':'CC0000','Ab':'999999'}
    for ri, (lg, desc, gp, rng) in enumerate(grade_data, 3):
        for ci, val in enumerate([lg, desc, gp, rng], 1):
            c = ws3.cell(row=ri, column=ci, value=val)
            c.alignment = ca; c.border = border
            if ci == 1:
                c.font = Font(name='Calibri', bold=True, color=color_map2.get(lg, '000000'))

    ws3.column_dimensions['A'].width = 14
    ws3.column_dimensions['B'].width = 18
    ws3.column_dimensions['C'].width = 13
    ws3.column_dimensions['D'].width = 18

    ws3.merge_cells('A13:D13')
    ws3['A13'] = 'Formula: Final Marks = (Asgn1 x 0.30) + (Theory x 0.70)'
    ws3['A13'].font      = Font(name='Calibri', italic=True, size=10, color='444444')
    ws3['A13'].alignment = Alignment(horizontal='left')

    ws3.merge_cells('A14:D14')
    ws3['A14'] = 'CGPA = Sum(Credits x Grade Point) / Sum(Credits)  [Credits loaded from credits.txt]'
    ws3['A14'].font      = Font(name='Calibri', italic=True, size=10, color='444444')
    ws3['A14'].alignment = Alignment(horizontal='left')

    ws3.merge_cells('A15:D15')
    ws3['A15'] = '⚠ Rows highlighted in yellow = credit not found in credits.txt (excluded from CGPA)'
    ws3['A15'].font      = Font(name='Calibri', italic=True, size=10, color='CC0000')
    ws3['A15'].alignment = Alignment(horizontal='left')

    # ── Sheet 4 : Not Found ───────────────────────────────
    if not_found_list:
        ws4 = wb.create_sheet('Not Found')
        for ci, h in enumerate(['Enrollment No', 'Status'], 1):
            c = ws4.cell(row=1, column=ci, value=h)
            c.font = hdr_font; c.fill = hdr_fill; c.alignment = ca
        for i, enr in enumerate(not_found_list, 2):
            ws4.cell(row=i, column=1, value=enr)
            ws4.cell(row=i, column=2, value='Not Found in any Programme')
        ws4.column_dimensions['A'].width = 18
        ws4.column_dimensions['B'].width = 30

    wb.save(OUTPUT_FILE)
    print(f'\n✅ Saved → {OUTPUT_FILE}')
    print(f'   Sheet 1 : {len(all_records)} detailed course records')
    print(f'   Sheet 2 : {len(groups)} student CGPA summaries')
    print(f'   Sheet 3 : Grade Scale Reference')
    if not_found_list:
        print(f'   Sheet 4 : {len(not_found_list)} not found')

# ── Main ──────────────────────────────────────────────────────
def main():
    all_records, not_found = [], []
    session = requests.Session()
    print('=' * 60)
    print('  IGNOU Grade Card Bulk Fetcher with CGPA Calculator')
    print(f'  Total enrollment numbers : {len(ENROLLMENT_NUMBERS)}')
    print(f'  Category                 : {CATEGORY}')
    print(f'  Credits source           : credits.txt ({len(COURSE_CREDITS)} courses loaded)')
    print('=' * 60)

    for i, enr in enumerate(ENROLLMENT_NUMBERS):
        print(f'[{i+1}/{len(ENROLLMENT_NUMBERS)}] {enr} ... ', end='', flush=True)
        try:
            html, prog = fetch_with_auto_detect(session, enr, CATEGORY)
            if html and prog:
                records, status = parse_result(html, enr, prog)
                if status == 'OK':
                    all_records.extend(records)
                    valid   = [r for r in records if isinstance(r['Credits'], int)]
                    total_cr= sum(r['Credits'] for r in valid)
                    cxgp_sum= sum(r['Credit x GP'] for r in valid
                                  if isinstance(r['Credit x GP'], (int, float)))
                    cgpa    = round(cxgp_sum / total_cr, 2) if total_cr else 0
                    missing = len(records) - len(valid)
                    warn    = f' | ⚠ {missing} missing credits' if missing else ''
                    print(f'✓ {prog} → {len(records)} courses | CGPA: {cgpa}{warn}')
                else:
                    print(f'✗ Found under {prog} but no table data')
                    not_found.append(enr)
            else:
                print('✗ Not found in any programme')
                not_found.append(enr)
        except Exception as e:
            print(f'✗ Error: {e}')
            not_found.append(enr)
        time.sleep(DELAY_BETWEEN_STUDENTS)

    save_to_excel(all_records, not_found)

if __name__ == '__main__':
    main()
