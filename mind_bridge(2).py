

from flask import Flask, send_file, request, make_response
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.units import cm
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer,
    Table, TableStyle, HRFlowable
)
import io, datetime, traceback, os

app = Flask(__name__)

# ── Allow all origins (fixes CORS issues) ──────────────
@app.after_request
def add_cors(response):
    response.headers["Access-Control-Allow-Origin"]  = "*"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    return response

@app.route("/generate_pdf", methods=["OPTIONS"])
def pdf_options():
    return "", 200

# ─────────────────────────────────────────────
# SERVE FRONTEND
# ─────────────────────────────────────────────
@app.route("/")
def index():
    html_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "MindBridge.html")
    if not os.path.exists(html_path):
        return ("<h2 style='color:red'>MindBridge.html not found!</h2>"
                "<p>Make sure MindBridge.html is in the <b>same folder</b> as app.py</p>"
                "<p>Current folder: " + os.path.dirname(os.path.abspath(__file__)) + "</p>"), 404
    return send_file(html_path)


# ─────────────────────────────────────────────
# PDF ENDPOINT  ← THE MAIN FIX IS HERE
# ─────────────────────────────────────────────
@app.route("/generate_pdf", methods=["POST"])
def generate_pdf():
    try:
        # Parse incoming JSON
        data = request.get_json(force=True, silent=True)
        if not data:
            return make_response("No data received", 400)

        # Build PDF → get raw bytes
        pdf_bytes = build_pdf(data)

        # Safety check
        if not pdf_bytes or len(pdf_bytes) < 200:
            return make_response("PDF generation returned empty file", 500)

        # Build safe filename
        raw_name = str(data.get("name", "Patient")).strip()
        safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in raw_name)
        filename  = f"MindBridge_{safe_name}_Report.pdf"

        # Build response with ALL required headers
        resp = make_response(pdf_bytes)
        resp.status_code = 200
        resp.headers["Content-Type"]        = "application/pdf"
        resp.headers["Content-Disposition"] = f'attachment; filename="{filename}"'
        resp.headers["Content-Length"]      = str(len(pdf_bytes))
        resp.headers["Cache-Control"]       = "no-store, no-cache, must-revalidate"
        resp.headers["Pragma"]              = "no-cache"
        resp.headers["X-Content-Type-Options"] = "nosniff"
        return resp

    except Exception:
        err = traceback.format_exc()
        print("\n=== PDF GENERATION ERROR ===")
        print(err)
        print("===========================\n")
        return make_response("PDF Error:\n" + err, 500, {"Content-Type": "text/plain"})


# ─────────────────────────────────────────────
# PDF BUILDER
# ─────────────────────────────────────────────
_style_counter = [0]   # unique name counter → avoids ReportLab style conflicts

def build_pdf(d):
    buf = io.BytesIO()

    # Give every ParagraphStyle a unique name to avoid caching conflicts
    _style_counter[0] += 1
    pfx = f"mb{_style_counter[0]}_"

    # ── Colours ──────────────────────────────
    NAVY   = colors.HexColor("#0D1B2A")
    TEAL   = colors.HexColor("#0A9396")
    TEALDK = colors.HexColor("#005F73")
    MINT   = colors.HexColor("#94D2BD")
    ACCENT = colors.HexColor("#EE9B00")
    RED    = colors.HexColor("#AE2012")
    CREAM  = colors.HexColor("#F8F5F0")
    WHITE  = colors.white
    MUTED  = colors.HexColor("#6B7F8E")
    GREEN  = colors.HexColor("#16A34A")
    AMBER  = colors.HexColor("#D97706")
    ORANGE = colors.HexColor("#EA580C")

    # ── Paragraph Styles (unique names) ──────
    def PS(tag, **kw):
        return ParagraphStyle(pfx + tag, **kw)

    N   = PS("N",  fontName="Helvetica",        fontSize=10, textColor=NAVY,  leading=14)
    B   = PS("B",  fontName="Helvetica-Bold",   fontSize=10, textColor=NAVY,  leading=14)
    SM  = PS("SM", fontName="Helvetica",        fontSize=8,  textColor=MUTED, leading=12)
    IT  = PS("IT", fontName="Helvetica-Oblique",fontSize=9,  textColor=MUTED, leading=13)
    WHC = PS("WH", fontName="Helvetica-Bold",   fontSize=9,  textColor=WHITE, alignment=TA_CENTER)
    WN  = PS("WN", fontName="Helvetica",        fontSize=9,  textColor=WHITE, leading=13)

    def SEC(title):
        return [
            Spacer(1, 5),
            Paragraph(title.upper(), PS("ST"+title[:4],
                      fontName="Helvetica-Bold", fontSize=9,
                      textColor=TEALDK, spaceAfter=3)),
            HRFlowable(width="100%", thickness=1, color=MINT,
                       spaceAfter=5, spaceBefore=3),
        ]

    def flagP(good, bad):
        if bad:  return Paragraph("Warning",PS("fd"+str(id(bad)),fontName="Helvetica-Bold",fontSize=9,textColor=RED))
        if good: return Paragraph("Normal", PS("fg"+str(id(good)),fontName="Helvetica-Bold",fontSize=9,textColor=GREEN))
        return         Paragraph("Monitor",PS("fm"+str(id(good)+1),fontName="Helvetica-Bold",fontSize=9,textColor=AMBER))

    def info_tbl(rows):
        data = []
        for lbl, val, gd, bd in rows:
            data.append([
                Paragraph(str(lbl), SM),
                Paragraph("<b>"+str(val)+"</b>", N),
                flagP(gd, bd)
            ])
        t = Table(data, colWidths=[5*cm, 8*cm, 3*cm])
        t.setStyle(TableStyle([
            ("ROWBACKGROUNDS",(0,0),(-1,-1),[WHITE,CREAM]),
            ("TOPPADDING",(0,0),(-1,-1),5),
            ("BOTTOMPADDING",(0,0),(-1,-1),5),
            ("LEFTPADDING",(0,0),(-1,-1),8),
            ("GRID",(0,0),(-1,-1),0.3,MINT),
            ("VALIGN",(0,0),(-1,-1),"MIDDLE"),
        ]))
        return t

    # ── Cover page ───────────────────────────
    def draw_cover(canvas, doc):
        canvas.saveState()
        w, h = A4

        # Background
        canvas.setFillColor(NAVY);   canvas.rect(0, 0, w, h, fill=1, stroke=0)
        canvas.setFillColor(TEAL);   canvas.rect(0, h-14, w, 14, fill=1, stroke=0)
        canvas.setFillColor(TEAL);   canvas.rect(0, 0, w, 10, fill=1, stroke=0)
        canvas.setFillColor(TEALDK); canvas.rect(0, 0, 8, h, fill=1, stroke=0)
        canvas.setFillColor(colors.HexColor("#0A3A4A"))
        canvas.circle(w-60, h-80, 130, fill=1, stroke=0)
        canvas.setFillColor(colors.HexColor("#0A2A38"))
        canvas.circle(60, 80, 90, fill=1, stroke=0)

        # Title
        canvas.setFont("Helvetica-Bold", 50)
        canvas.setFillColor(WHITE)
        canvas.drawCentredString(w/2, h-182, "MIND")
        canvas.setFillColor(TEAL)
        canvas.drawCentredString(w/2, h-240, "BRIDGE")
        canvas.setStrokeColor(ACCENT); canvas.setLineWidth(3)
        canvas.line(w/2-110, h-262, w/2+110, h-262)
        canvas.setFont("Helvetica", 13); canvas.setFillColor(MINT)
        canvas.drawCentredString(w/2, h-285, "Cognitive Health Assessment Report")

        # Patient info box
        bx, by, bw, bh = 55, h-505, w-110, 190
        canvas.setFillColor(colors.HexColor("#0A2238"))
        canvas.roundRect(bx, by, bw, bh, 8, fill=1, stroke=0)
        canvas.setStrokeColor(TEAL); canvas.setLineWidth(1.5)
        canvas.roundRect(bx, by, bw, bh, 8, fill=0, stroke=1)
        canvas.setFont("Helvetica-Bold", 9); canvas.setFillColor(MINT)
        canvas.drawString(bx+18, by+bh-22, "PATIENT INFORMATION")
        canvas.setStrokeColor(TEAL); canvas.setLineWidth(0.5)
        canvas.line(bx+18, by+bh-28, bx+bw-18, by+bh-28)

        info_rows = [
            ("Patient Name",  str(d.get("name","—"))),
            ("Age",           str(d.get("age","—")) + " years"),
            ("Gender",        str(d.get("gender","—"))),
            ("Occupation",    str(d.get("occupation","—") or "—")),
            ("Date",          str(d.get("date", str(datetime.date.today())))),
            ("Report ID",     str(d.get("reportId","MB-000000"))),
            ("Medications",   str(d.get("tablets","None") or "None")),
        ]
        for i, (lbl, val) in enumerate(info_rows):
            iy = by + bh - 50 - i*21
            canvas.setFont("Helvetica", 8); canvas.setFillColor(MUTED)
            canvas.drawString(bx+18, iy, lbl+":")
            canvas.setFont("Helvetica-Bold", 8); canvas.setFillColor(WHITE)
            canvas.drawString(bx+155, iy, val[:55])

        # Score box (left)
        fs   = int(d.get("finalScore", 0))
        risk = str(d.get("riskLevel", "—"))
        rc   = GREEN if fs>=80 else AMBER if fs>=60 else ORANGE if fs>=40 else RED
        sw2  = (w - 110) / 2 - 8
        sx, sy, sh2 = 55, h-622, 88

        canvas.setFillColor(colors.HexColor("#0A2238"))
        canvas.roundRect(sx, sy, sw2, sh2, 8, fill=1, stroke=0)
        canvas.setStrokeColor(TEAL); canvas.setLineWidth(1)
        canvas.roundRect(sx, sy, sw2, sh2, 8, fill=0, stroke=1)
        canvas.setFont("Helvetica-Bold", 32); canvas.setFillColor(WHITE)
        canvas.drawCentredString(sx+sw2/2, sy+sh2-48, str(fs))
        canvas.setFont("Helvetica", 8); canvas.setFillColor(MINT)
        canvas.drawCentredString(sx+sw2/2, sy+sh2-60, "out of 100")
        canvas.setFillColor(rc)
        canvas.roundRect(sx+10, sy+7, sw2-20, 20, 4, fill=1, stroke=0)
        canvas.setFont("Helvetica-Bold", 8); canvas.setFillColor(WHITE)
        canvas.drawCentredString(sx+sw2/2, sy+12, risk.upper()[:28])

        # Stage box (right)
        sx2 = sx + sw2 + 16
        canvas.setFillColor(colors.HexColor("#0A2238"))
        canvas.roundRect(sx2, sy, sw2, sh2, 8, fill=1, stroke=0)
        canvas.setStrokeColor(TEAL); canvas.setLineWidth(1)
        canvas.roundRect(sx2, sy, sw2, sh2, 8, fill=0, stroke=1)
        canvas.setFont("Helvetica-Bold", 24); canvas.setFillColor(WHITE)
        canvas.drawCentredString(sx2+sw2/2, sy+sh2-44, "Stage " + str(d.get("stage",1)))
        canvas.setFont("Helvetica", 9); canvas.setFillColor(MINT)
        canvas.drawCentredString(sx2+sw2/2, sy+sh2-58, "Dementia Stage")

        subs = [("Profile", str(d.get("bioScore",0))),
                ("Typing",  str(d.get("typingScore",0))),
                ("Voice",   str(d.get("voiceScore",0)))]
        sw3 = int((sw2 - 24) // 3)
        for j, (sl, sv) in enumerate(subs):
            bx3 = int(sx2 + 12 + j * sw3)
            canvas.setFillColor(TEALDK)
            canvas.roundRect(bx3, sy+7, sw3-4, 18, 3, fill=1, stroke=0)
            canvas.setFont("Helvetica-Bold", 8); canvas.setFillColor(WHITE)
            canvas.drawCentredString(bx3 + sw3//2 - 2, sy+13, sv)
            canvas.setFont("Helvetica", 6); canvas.setFillColor(MINT)
            canvas.drawCentredString(bx3 + sw3//2 - 2, sy+8, sl)

        canvas.setFont("Helvetica", 7); canvas.setFillColor(MUTED)
        canvas.drawCentredString(w/2, 18,
            "MindBridge v1.0  —  Cognitive Screening System  "
            "•  NOT a clinical diagnosis  •  Consult a qualified neurologist")
        canvas.restoreState()

    def draw_hf(canvas, doc):
        canvas.saveState()
        w, h = A4
        canvas.setFillColor(NAVY); canvas.rect(0, h-28, w, 28, fill=1, stroke=0)
        canvas.setFont("Helvetica-Bold", 9); canvas.setFillColor(WHITE)
        canvas.drawString(18, h-18, "MindBridge — Cognitive Health Assessment")
        canvas.setFont("Helvetica", 8); canvas.setFillColor(MINT)
        canvas.drawRightString(w-18, h-18,
            str(d.get("name","")) + "  |  " + str(d.get("date","")))
        canvas.setFillColor(TEAL); canvas.rect(0, 0, w, 14, fill=1, stroke=0)
        canvas.setFont("Helvetica", 7); canvas.setFillColor(WHITE)
        canvas.drawCentredString(w/2, 4,
            "Screening tool only — NOT a substitute for clinical diagnosis")
        canvas.drawRightString(w-18, 4, "Page " + str(doc.page))
        canvas.restoreState()

    def on_page(canvas, doc):
        if doc.page == 1: draw_cover(canvas, doc)
        else:             draw_hf(canvas, doc)

    # ── Pull data values ──────────────────────
    final  = int(d.get("finalScore", 0))
    bio    = int(d.get("bioScore",   0))
    typing = int(d.get("typingScore",0))
    voice  = int(d.get("voiceScore", 0))
    stage  = int(d.get("stage",      1))
    risk   = str(d.get("riskLevel",  "—"))
    age    = int(d.get("age",        50))
    wpm    = int(d.get("wpm",        0))
    acc    = int(d.get("accuracy",   0))
    sh     = int(d.get("sleepHours", 6))
    sq     = str(d.get("sleepQ",     "—"))
    nw     = str(d.get("nightWake",  "—"))
    bp_v   = str(d.get("bp",         "—"))
    db_v   = str(d.get("diabetes",   "—"))
    mem_v  = str(d.get("memory",     "—"))
    fam_v  = str(d.get("family",     "—"))

    # ── Story ────────────────────────────────
    story = [Spacer(1, 26*cm)]  # cover page

    # SCORE SUMMARY
    story += SEC("Assessment Score Summary")
    rc_color = GREEN if final>=80 else AMBER if final>=70 else ORANGE if final>=55 else RED
    score_rows = [
        [Paragraph("<b>Component</b>", WHC), Paragraph("<b>Score</b>", WHC),
         Paragraph("<b>Weight</b>",    WHC), Paragraph("<b>Weighted</b>", WHC)],
        [Paragraph("Bio Profile",  N), Paragraph(str(bio),    B),
         Paragraph("30%", N), Paragraph(str(round(bio*0.3,  1)), N)],
        [Paragraph("Typing Test",  N), Paragraph(str(typing), B),
         Paragraph("35%", N), Paragraph(str(round(typing*0.35,1)), N)],
        [Paragraph("Voice Test",   N), Paragraph(str(voice),  B),
         Paragraph("35%", N), Paragraph(str(round(voice*0.35, 1)), N)],
        [Paragraph("<b>FINAL SCORE</b>",
                   PS("FB",fontName="Helvetica-Bold",fontSize=11,textColor=NAVY)),
         Paragraph(f"<b>{final}/100</b>",
                   PS("FS",fontName="Helvetica-Bold",fontSize=14,textColor=TEALDK)),
         Paragraph("—", N),
         Paragraph(f"<b>{risk.upper()}</b>",
                   PS("RK",fontName="Helvetica-Bold",fontSize=10,textColor=rc_color))],
    ]
    st = Table(score_rows, colWidths=[5.5*cm, 3*cm, 3*cm, 4.5*cm])
    st.setStyle(TableStyle([
        ("BACKGROUND",    (0,0),(-1,0),  TEALDK),
        ("BACKGROUND",    (0,4),(-1,4),  CREAM),
        ("ROWBACKGROUNDS",(0,1),(-1,3),  [WHITE, colors.HexColor("#F5FAFA")]),
        ("ALIGN",         (0,0),(-1,-1), "CENTER"),
        ("VALIGN",        (0,0),(-1,-1), "MIDDLE"),
        ("TOPPADDING",    (0,0),(-1,-1), 7),
        ("BOTTOMPADDING", (0,0),(-1,-1), 7),
        ("GRID",          (0,0),(-1,-1), 0.4, MINT),
    ]))
    story.append(st)
    story.append(Spacer(1, 10))

    # DEMENTIA STAGE
    story += SEC("Dementia Stage Assessment")
    stage_descs = {
        1: "No significant impairment detected. Brain function appears normal.",
        2: "Very mild changes. Occasional forgetfulness. Lifestyle adjustments recommended.",
        3: "Mild cognitive decline. Difficulty with complex tasks. Doctor consultation advised.",
        4: "Moderate decline with noticeable memory gaps. Neurologist visit strongly recommended.",
        5: "Moderately severe decline. Daily assistance may be required. Immediate evaluation necessary.",
        6: "Severe cognitive decline. Full medical care and caregiver support required.",
        7: "Very severe decline. Full-time nursing care required. Immediate hospital admission advised.",
    }
    st2 = Table(
        [[Paragraph(f"<b>Stage {stage}</b>", WHC),
          Paragraph(stage_descs.get(stage, "—"), WN)]],
        colWidths=[3.5*cm, 12.5*cm]
    )
    st2.setStyle(TableStyle([
        ("BACKGROUND", (0,0),(0,0), NAVY),
        ("BACKGROUND", (1,0),(1,0), colors.HexColor("#EEF7F7")),
        ("VALIGN",     (0,0),(-1,-1), "MIDDLE"),
        ("TOPPADDING", (0,0),(-1,-1), 10),
        ("BOTTOMPADDING",(0,0),(-1,-1), 10),
        ("LEFTPADDING",(0,0),(-1,-1), 10),
        ("BOX",        (0,0),(-1,-1), 1, TEAL),
    ]))
    story.append(st2)
    story.append(Spacer(1, 12))

    # HEALTH PROFILE
    story += SEC("Patient Health Profile")
    story.append(Paragraph("<b>Personal Information</b>", B))
    story.append(Spacer(1, 4))
    story.append(info_tbl([
        ("Full Name",   d.get("name","—"),              True,  False),
        ("Age",         str(age)+" years",              age<60, age>=70),
        ("Gender",      d.get("gender","—"),            True,  False),
        ("Occupation",  d.get("occupation","—") or "—", True, False),
        ("Conditions",  d.get("conditions","None") or "None", True, False),
        ("Medications", d.get("tablets","None") or "None",    True, False),
    ]))
    story.append(Spacer(1, 8))

    story.append(Paragraph("<b>Sleep Pattern</b>", B))
    story.append(Spacer(1, 4))
    story.append(info_tbl([
        ("Hours of Sleep", str(sh)+" hrs", sh>=7,      sh<=4),
        ("Sleep Quality",  sq,             sq=="Good", sq=="Poor"),
        ("Night Waking",   nw,             nw=="No",   nw=="Yes"),
    ]))
    story.append(Spacer(1, 8))

    story.append(Paragraph("<b>Medical History</b>", B))
    story.append(Spacer(1, 4))
    story.append(info_tbl([
        ("Blood Pressure", bp_v,  bp_v=="Normal",  bp_v=="High"),
        ("Diabetes",       db_v,  db_v=="No",      db_v=="Yes"),
        ("Memory Issues",  mem_v, mem_v=="No",     mem_v=="Yes"),
        ("Family History", fam_v, fam_v=="No",     fam_v=="Yes"),
    ]))
    story.append(Spacer(1, 14))

    # TYPING TEST
    story += SEC("Typing Test Analysis")
    exp = 25 if age>=70 else 32 if age>=60 else 42 if age>=45 else 55
    story.append(info_tbl([
        ("Words Per Minute",   str(wpm)+" WPM",  wpm>=exp,    wpm<20),
        ("Accuracy Rate",      str(acc)+"%",     acc>=85,     acc<70),
        ("Expected WPM (Age)", str(exp)+"+",     True,        False),
        ("vs Age Baseline",    "Within Range" if wpm>=exp else "Below Average",
                                                 wpm>=exp,    wpm<exp),
        ("Typing Score",       str(typing)+"/100", typing>=70, typing<50),
    ]))
    story.append(Spacer(1, 5))
    story.append(Paragraph(
        '<i>Passage: "The morning sun rises slowly over the quiet hills..."</i>', IT))
    story.append(Spacer(1, 14))

    # VOICE INTERVIEW
    story += SEC("Voice Interview Analysis")
    questions  = d.get("questions",  [])
    answers    = d.get("voiceAnswers",[])
    resp_times = d.get("voiceRespTimes",[])

    qa_rows = [[
        Paragraph("<b>Q#</b>",       WHC),
        Paragraph("<b>Question</b>", WHC),
        Paragraph("<b>Answer</b>",   WHC),
        Paragraph("<b>Time</b>",     WHC),
    ]]
    for i, (q, a, rt) in enumerate(zip(questions, answers, resp_times)):
        rt_f = float(rt) if rt else 0
        qa_rows.append([
            Paragraph("Q"+str(i+1), N),
            Paragraph(str(q), IT),
            Paragraph(str(a) if a else "(No answer)", N),
            Paragraph(str(rt_f)+"s",
                      PS("RT"+str(i), fontName="Helvetica-Bold", fontSize=9,
                         textColor=RED if rt_f>6 else TEALDK)),
        ])
    qa_t = Table(qa_rows, colWidths=[1*cm, 4.5*cm, 8*cm, 2.5*cm])
    qa_t.setStyle(TableStyle([
        ("BACKGROUND",    (0,0),(-1,0),  TEALDK),
        ("ROWBACKGROUNDS",(0,1),(-1,-1), [WHITE, CREAM]),
        ("ALIGN",         (0,0),(0,-1),  "CENTER"),
        ("VALIGN",        (0,0),(-1,-1), "TOP"),
        ("TOPPADDING",    (0,0),(-1,-1), 5),
        ("BOTTOMPADDING", (0,0),(-1,-1), 5),
        ("LEFTPADDING",   (0,0),(-1,-1), 6),
        ("GRID",          (0,0),(-1,-1), 0.3, MINT),
    ]))
    story.append(qa_t)
    story.append(Spacer(1, 5))
    story.append(Paragraph(
        f"<b>Voice Score: {voice}/100</b>",
        PS("VS", fontName="Helvetica-Bold", fontSize=11, textColor=TEALDK)))
    story.append(Spacer(1, 14))

    # PRESCRIPTION
    story += SEC("Rx — Detected Issues & Prescription")
    for i, iss in enumerate(get_issues(d)):
        h_tbl = Table(
            [[Paragraph(f"{i+1}.  {iss['title']}", WHC)]],
            colWidths=[16*cm]
        )
        h_tbl.setStyle(TableStyle([
            ("BACKGROUND",    (0,0),(-1,-1), NAVY),
            ("TOPPADDING",    (0,0),(-1,-1), 7),
            ("BOTTOMPADDING", (0,0),(-1,-1), 7),
            ("LEFTPADDING",   (0,0),(-1,-1), 10),
        ]))
        story.append(h_tbl)
        b_tbl = Table([
            [Paragraph("Cause:",     SM), Paragraph(iss["cause"], N)],
            [Paragraph("Treatment:", SM), Paragraph(iss["tx"],    N)],
            [Paragraph("Consult:",   SM), Paragraph(
                "<b>" + iss["consult"] + "</b>",
                PS("CS"+str(i), fontName="Helvetica-Bold", fontSize=9, textColor=TEALDK))],
        ], colWidths=[3*cm, 13*cm])
        b_tbl.setStyle(TableStyle([
            ("ROWBACKGROUNDS",(0,0),(-1,-1),[WHITE,CREAM]),
            ("TOPPADDING",   (0,0),(-1,-1), 5),
            ("BOTTOMPADDING",(0,0),(-1,-1), 5),
            ("LEFTPADDING",  (0,0),(-1,-1), 8),
            ("GRID",         (0,0),(-1,-1), 0.3, MINT),
            ("VALIGN",       (0,0),(-1,-1), "TOP"),
        ]))
        story.append(b_tbl)
        story.append(Spacer(1, 7))
    story.append(Spacer(1, 8))

    # REFERRAL
    story += SEC("Specialist Referral")
    doc_rows = [[
        Paragraph("<b>Priority</b>",  WHC),
        Paragraph("<b>Specialist</b>",WHC),
        Paragraph("<b>Reason</b>",    WHC),
    ]]
    for doc in get_doctors(d):
        doc_rows.append([
            Paragraph(doc["p"], N),
            Paragraph("<b>"+doc["n"]+"</b>", B),
            Paragraph(doc["r"], N),
        ])
    d_tbl = Table(doc_rows, colWidths=[2.5*cm, 5.5*cm, 8*cm])
    d_tbl.setStyle(TableStyle([
        ("BACKGROUND",    (0,0),(-1,0),  TEALDK),
        ("ROWBACKGROUNDS",(0,1),(-1,-1), [WHITE, CREAM]),
        ("ALIGN",         (0,0),(0,-1),  "CENTER"),
        ("VALIGN",        (0,0),(-1,-1), "TOP"),
        ("TOPPADDING",    (0,0),(-1,-1), 6),
        ("BOTTOMPADDING", (0,0),(-1,-1), 6),
        ("LEFTPADDING",   (0,0),(-1,-1), 7),
        ("GRID",          (0,0),(-1,-1), 0.3, MINT),
    ]))
    story.append(d_tbl)
    story.append(Spacer(1, 14))

    # RECOMMENDATION
    story += SEC("Doctor's Final Recommendation")
    rec_t = Table(
        [[Paragraph(get_recommendation(final, stage),
                    PS("RC", fontName="Helvetica", fontSize=10,
                       textColor=WHITE, leading=16))]],
        colWidths=[16*cm]
    )
    rec_t.setStyle(TableStyle([
        ("BACKGROUND",    (0,0),(-1,-1), NAVY),
        ("TOPPADDING",    (0,0),(-1,-1), 14),
        ("BOTTOMPADDING", (0,0),(-1,-1), 14),
        ("LEFTPADDING",   (0,0),(-1,-1), 14),
        ("RIGHTPADDING",  (0,0),(-1,-1), 14),
    ]))
    story.append(rec_t)
    story.append(Spacer(1, 10))

    # DISCLAIMER
    disc = Table(
        [[Paragraph(
            "DISCLAIMER: This report is generated by MindBridge, a digital cognitive screening "
            "tool. It is for preliminary screening purposes ONLY and does NOT constitute a "
            "clinical medical diagnosis. Always consult a qualified neurologist or physician "
            "for professional evaluation and treatment.",
            PS("DC", fontName="Helvetica", fontSize=8,
               textColor=colors.HexColor("#92400E"), leading=13))]],
        colWidths=[16*cm]
    )
    disc.setStyle(TableStyle([
        ("BACKGROUND",    (0,0),(-1,-1), colors.HexColor("#FFF3CD")),
        ("TOPPADDING",    (0,0),(-1,-1), 10),
        ("BOTTOMPADDING", (0,0),(-1,-1), 10),
        ("LEFTPADDING",   (0,0),(-1,-1), 12),
        ("BOX",           (0,0),(-1,-1), 1, colors.HexColor("#F59E0B")),
    ]))
    story.append(disc)

    # ── Build PDF ────────────────────────────
    doc_obj = SimpleDocTemplate(
        buf, pagesize=A4,
        leftMargin=1.8*cm, rightMargin=1.8*cm,
        topMargin=1.6*cm,  bottomMargin=1.4*cm
    )
    doc_obj.build(story, onFirstPage=on_page, onLaterPages=on_page)
    return buf.getvalue()


# ─────────────────────────────────────────────
# SCORING HELPERS
# ─────────────────────────────────────────────
def get_issues(d):
    arr = []
    wpm   = int(d.get("wpm",   0))
    acc   = int(d.get("accuracy", 0))
    voice = int(d.get("voiceScore", 0))
    sq    = str(d.get("sleepQ",   ""))
    sh    = int(d.get("sleepHours", 8))
    bp    = str(d.get("bp",       ""))
    diab  = str(d.get("diabetes", ""))
    mem   = str(d.get("memory",   ""))
    fam   = str(d.get("family",   ""))

    if wpm < 30:
        arr.append({
            "title":   f"Low Typing Speed ({wpm} WPM)",
            "cause":   "Motor cortex slowdown or fine motor skill decline",
            "tx":      "Daily finger exercises; pen & paper writing 15 min/day; occupational therapy",
            "consult": "Occupational Therapist"})
    if acc < 80:
        arr.append({
            "title":   f"High Typing Error Rate ({acc}% accuracy)",
            "cause":   "Attention deficit or visual-processing difficulty",
            "tx":      "Attention training daily; reading aloud practice; mindfulness 10 min/day",
            "consult": "Neuropsychologist"})
    if voice < 60:
        arr.append({
            "title":   "Low Voice Response Score",
            "cause":   "Memory retrieval slowdown or language centre decline",
            "tx":      "Daily conversation practice; morning memory recall exercises; social interaction",
            "consult": "Neurologist + Speech-Language Pathologist"})
    if sq == "Poor" or sh <= 4:
        arr.append({
            "title":   "Poor Sleep Pattern",
            "cause":   "Brain cannot clear amyloid toxins overnight — accelerates cognitive decline",
            "tx":      "Fixed sleep schedule 10PM-6AM; no screens 1hr before bed; chamomile tea",
            "consult": "Sleep Specialist (Somnologist)"})
    if bp == "High":
        arr.append({
            "title":   "High Blood Pressure",
            "cause":   "Reduced cerebral blood flow — elevated vascular dementia risk",
            "tx":      "Low-salt diet; 30-min walk daily; regular BP monitoring",
            "consult": "Cardiologist + Neurologist"})
    if fam == "Yes":
        arr.append({
            "title":   "Family History of Dementia",
            "cause":   "Genetic risk factor (APOE gene) — elevated lifetime risk",
            "tx":      "Cognitive screening every 6 months; Mediterranean diet; no alcohol/smoking",
            "consult": "Genetic Counselor + Neurologist"})
    if mem == "Yes":
        arr.append({
            "title":   "Prior Memory Issues Reported",
            "cause":   "Existing cognitive concerns requiring clinical follow-up",
            "tx":      "Brain training apps; crossword puzzles; daily journaling",
            "consult": "Neurologist + Psychiatrist"})
    if diab == "Yes":
        arr.append({
            "title":   "Diabetes Present",
            "cause":   "Uncontrolled blood glucose damages brain vasculature over time",
            "tx":      "Strict sugar monitoring; low-sugar high-fibre diet; medication adherence",
            "consult": "Endocrinologist + Neurologist"})
    if not arr:
        arr.append({
            "title":   "No Major Issues Detected",
            "cause":   "All parameters within normal acceptable range",
            "tx":      "Maintain healthy lifestyle; annual cognitive screening; regular exercise",
            "consult": "General Physician (routine annual checkup)"})
    return arr


def get_doctors(d):
    final = int(d.get("finalScore", 100))
    voice = int(d.get("voiceScore", 100))
    sq    = str(d.get("sleepQ",   ""))
    bp    = str(d.get("bp",       ""))
    fam   = str(d.get("family",   ""))
    arr   = []
    if final < 80: arr.append({"p":"Primary",   "n":"Neurologist",
        "r":"Brain function assessment, MRI scan, MMSE cognitive testing"})
    if voice < 65: arr.append({"p":"Supporting","n":"Speech-Language Pathologist",
        "r":"Language decline and speech clarity rehabilitation"})
    if sq == "Poor": arr.append({"p":"Supporting","n":"Sleep Specialist",
        "r":"Sleep disorder diagnosis and treatment plan"})
    if bp == "High": arr.append({"p":"Supporting","n":"Cardiologist",
        "r":"BP management and cerebral blood flow optimisation"})
    if final < 60: arr.append({"p":"Supporting","n":"Geriatrician",
        "r":"Elderly care and age-related cognitive decline management"})
    if fam == "Yes": arr.append({"p":"Supporting","n":"Genetic Counselor",
        "r":"Hereditary dementia risk assessment and prevention planning"})
    if not arr: arr.append({"p":"Routine","n":"General Physician",
        "r":"Annual health checkup and preventive cognitive care"})
    return arr


def get_recommendation(final, stage):
    if final >= 85:
        return ("NORMAL: No significant signs of dementia detected. Continue healthy lifestyle — "
                "regular exercise, balanced diet, good sleep, and daily mental stimulation. "
                "Annual cognitive screening recommended as a precaution.")
    elif final >= 70:
        return ("MILD CHANGES: Schedule an appointment with a neurologist for clinical evaluation. "
                "Implement lifestyle changes and brain-training exercises as prescribed. "
                "Follow-up assessment in 3 months.")
    elif final >= 55:
        return ("MODERATE DECLINE: Consult a neurologist as soon as possible. MRI brain scan and "
                "MMSE testing are strongly advised. Begin prescribed treatments immediately. "
                "Inform family members of the findings.")
    else:
        return ("SIGNIFICANT DECLINE: Immediate neurological attention required. A comprehensive "
                "brain evaluation — MRI, blood work (B12, thyroid), and full cognitive testing — "
                "is urgently needed. Arrange caregiver support without delay.")


# ─────────────────────────────────────────────
# START SERVER
# ─────────────────────────────────────────────
if __name__ == "__main__":
    folder = os.path.dirname(os.path.abspath(__file__))
    html   = os.path.join(folder, "MindBridge.html")

    print("\n" + "="*56)
    print("  MindBridge Backend — Starting")
    print("  Folder :", folder)
    print("  HTML   :", "FOUND ✓" if os.path.exists(html) else "MISSING ✗ — put MindBridge.html here!")
    print("  URL    : http://localhost:5000")
    print("="*56 + "\n")

    app.run(debug=False, host="0.0.0.0", port=5000, threaded=True)
