from pathlib import Path
import json
from PIL import Image

# Run from any directory; the project root is the parent of this script's folder.
work = Path(__file__).resolve().parents[1]
shots = work / "paper" / "ui_screenshots"
summary = json.loads((work / "outputs" / "tables" / "analysis_summary.json").read_text(encoding="utf-8"))
cleaning = json.loads((work / "outputs" / "tables" / "cleaning_summary.json").read_text(encoding="utf-8"))
validation = json.loads((work / "outputs" / "tables" / "power_validation.json").read_text(encoding="utf-8"))

from docx import Document
from docx.shared import Inches, Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.section import WD_SECTION
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.text import WD_BREAK
import json, pathlib, os, textwrap

paper_dir=work/'paper'
# Prepare two compact interface figures from template previews.
img_login=Image.open(shots/'login_preview_cropped.png').convert('RGB')
img_signout=Image.open(shots/'signed_out_preview_cropped.png').convert('RGB')
# Normalize and place side-by-side
auth_w=1600; auth_h=350
auth_comp=Image.new('RGB',(auth_w,auth_h),'white')
for im, x in [(img_login,0),(img_signout,800)]:
    resized=im.resize((800, int(im.height*800/im.width)))
    y=max(0,(auth_h-resized.height)//2)
    auth_comp.paste(resized,(x,y))
auth_path=shots/'authentication_template_previews.png'
auth_comp.save(auth_path)
# Dashboard top section, crop the rendered template to the top content and key metrics.
dash_img=Image.open(shots/'dashboard_preview.png').convert('RGB')
dash_crop=dash_img.crop((0,0,1080,1000))
dash_path=shots/'dashboard_template_preview.png'
dash_crop.save(dash_path)

# Current research outputs
summary=json.loads((work/'outputs/tables/analysis_summary.json').read_text())
cleaning=json.loads((work/'outputs/tables/cleaning_summary.json').read_text())
validation=json.loads((work/'outputs/tables/power_validation.json').read_text())

def set_cell_shading(cell, fill):
    tcPr=cell._tc.get_or_add_tcPr()
    shd=OxmlElement('w:shd')
    shd.set(qn('w:fill'),fill)
    tcPr.append(shd)

def set_cell_text(cell, text, bold=False, size=7.2, color='111111', align=WD_ALIGN_PARAGRAPH.LEFT):
    cell.text=''
    p=cell.paragraphs[0]
    p.alignment=align
    p.paragraph_format.space_after=Pt(0)
    p.paragraph_format.space_before=Pt(0)
    p.paragraph_format.line_spacing=1.0
    r=p.add_run(str(text))
    r.bold=bold
    r.font.name='Times New Roman'
    r.font.size=Pt(size)
    r.font.color.rgb=__import__('docx').shared.RGBColor.from_string(color)
    r._element.rPr.rFonts.set(qn('w:eastAsia'),'Times New Roman')
    cell.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER

def add_table(doc, headers, rows, widths=None, size=7.1):
    table=doc.add_table(rows=1, cols=len(headers))
    table.alignment=WD_TABLE_ALIGNMENT.CENTER
    table.style='Table Grid'
    table.autofit=False
    if widths:
        for col,wid in zip(table.columns,widths):
            col.width=Inches(wid)
    for i,h in enumerate(headers):
        set_cell_text(table.rows[0].cells[i],h,bold=True,size=size,align=WD_ALIGN_PARAGRAPH.CENTER)
        set_cell_shading(table.rows[0].cells[i],'E8EEF2')
    trPr=table.rows[0]._tr.get_or_add_trPr()
    tblHeader=OxmlElement('w:tblHeader')
    tblHeader.set(qn('w:val'),'true')
    trPr.append(tblHeader)
    for row in rows:
        cells=table.add_row().cells
        for i,val in enumerate(row):
            set_cell_text(cells[i],val,size=size)
        trPr=table.rows[-1]._tr.get_or_add_trPr()
        trPr.append(OxmlElement('w:cantSplit'))
    doc.add_paragraph().paragraph_format.space_after=Pt(0)
    return table

def add_caption(doc, text):
    p=doc.add_paragraph()
    p.alignment=WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before=Pt(1)
    p.paragraph_format.space_after=Pt(4)
    p.paragraph_format.keep_with_next=True
    r=p.add_run(text)
    r.font.name='Times New Roman'; r.font.size=Pt(8.0)
    r.italic=True
    body=doc._body._body
    # A section-properties element is kept at the end of the Word body. Table captions
    # are inserted before the preceding table; figure captions remain below image paragraphs.
    if (len(body) >= 4 and body[-3].tag == qn('w:p')
            and not ''.join(body[-3].itertext()).strip()
            and body[-4].tag == qn('w:tbl')):
        body.remove(body[-3])              # remove the spacer inserted after the table
        body[-3].addprevious(p._p)         # move caption before the table
        doc.add_paragraph().paragraph_format.space_after=Pt(0)
    return p

def add_figure(doc, path, width=3.22, caption=None):
    p=doc.add_paragraph()
    p.alignment=WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before=Pt(2)
    p.paragraph_format.space_after=Pt(0)
    p.add_run().add_picture(str(path),width=Inches(width))
    if caption:
        add_caption(doc,caption)
    return p

def add_body(doc,text):
    p=doc.add_paragraph()
    p.alignment=WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.space_after=Pt(3)
    p.paragraph_format.space_before=Pt(0)
    p.paragraph_format.line_spacing=1.0
    p.paragraph_format.widow_control=True
    r=p.add_run(text)
    r.font.name='Times New Roman'; r.font.size=Pt(10.0)
    r._element.rPr.rFonts.set(qn('w:eastAsia'),'Times New Roman')
    return p

def add_heading(doc,text,level=1):
    p=doc.add_paragraph()
    p.alignment=WD_ALIGN_PARAGRAPH.CENTER if level==1 else WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.space_before=Pt(6 if level==1 else 4)
    p.paragraph_format.space_after=Pt(3)
    p.paragraph_format.keep_with_next=True
    r=p.add_run(text)
    r.bold=True
    r.italic=(level==2)
    r.font.name='Times New Roman'
    r.font.size=Pt(10 if level==1 else 9)
    r._element.rPr.rFonts.set(qn('w:eastAsia'),'Times New Roman')
    return p

def add_equation(doc,text):
    p=doc.add_paragraph()
    p.alignment=WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before=Pt(1)
    p.paragraph_format.space_after=Pt(3)
    r=p.add_run(text)
    r.font.name='Cambria Math'; r.font.size=Pt(9)
    return p

def add_reference(doc,text):
    p=doc.add_paragraph()
    p.alignment=WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.left_indent=Inches(.12)
    p.paragraph_format.first_line_indent=Inches(-.12)
    p.paragraph_format.space_after=Pt(2)
    p.paragraph_format.line_spacing=1.0
    r=p.add_run(text)
    r.font.name='Times New Roman'; r.font.size=Pt(8.2)
    return p

doc=Document()
sec1=doc.sections[0]
# A4 conference-paper page geometry, with two-column body below the full-width title block.
sec1.page_width=Inches(8.27); sec1.page_height=Inches(11.69)
sec1.top_margin=Inches(.75); sec1.bottom_margin=Inches(1.0)
sec1.left_margin=Inches(.625); sec1.right_margin=Inches(.625)
sec1.header_distance=Inches(.3); sec1.footer_distance=Inches(.3)

# Base styles
styles=doc.styles
normal=styles['Normal']
normal.font.name='Times New Roman'; normal.font.size=Pt(10.0)
normal._element.rPr.rFonts.set(qn('w:eastAsia'),'Times New Roman')
normal.paragraph_format.space_after=Pt(4)
normal.paragraph_format.line_spacing=1.0

# Title block, full width.
p=doc.add_paragraph()
p.alignment=WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_before=Pt(0); p.paragraph_format.space_after=Pt(4)
r=p.add_run('Battery Discharge and Residential Peak Demand:\nA Telemetry Analysis of Household H4')
r.bold=True; r.font.name='Times New Roman'; r.font.size=Pt(20)
r._element.rPr.rFonts.set(qn('w:eastAsia'),'Times New Roman')

p=doc.add_paragraph()
p.alignment=WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_after=Pt(4)
r=p.add_run('John Paolo Suatin\nDepartment of Electronics Engineering, College of Engineering\nTechnological University of the Philippines — Manila\nComputer Programming 1 · TUPM-26-1180 · GRD-04')
r.font.name='Times New Roman'; r.font.size=Pt(9)
r._element.rPr.rFonts.set(qn('w:eastAsia'),'Times New Roman')

p=doc.add_paragraph()
p.alignment=WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_before=Pt(1); p.paragraph_format.space_after=Pt(2)
r=p.add_run('ABSTRACT')
r.bold=True; r.font.name='Times New Roman'; r.font.size=Pt(9)

abstract=("This study describes residential battery charging and discharging in relation to household demand using one-minute StoreNet measurements for household H4 in Ireland. A reproducible Python pipeline was developed to load, standardize, filter, clean, analyze, and visualize the measurements. The selected subset covers 20–26 April 2020 and contains 10,080 complete observations. Interval energy values were converted to average power, and records were grouped into charging, discharging, and idle modes. NumPy and Pandas were used to compute descriptive statistics, distribution measures, interquartile-range outlier flags, Pearson correlations, and group comparisons. The maximum estimated battery-free grid demand was 10.622 kW, while the maximum measured grid import was 7.422 kW at the same timestamp, giving a derived peak difference of 3.200 kW or 30.12%. This comparison is a counterfactual estimate based on unchanged household load and photovoltaic generation, not a controlled no-battery experiment. Household load was higher on average during discharging than charging, and load was positively correlated with battery discharge (r = 0.769). The findings describe one household and one week and should not be generalized beyond the observed sample.")
p=doc.add_paragraph()
p.alignment=WD_ALIGN_PARAGRAPH.JUSTIFY
p.paragraph_format.left_indent=Inches(.18); p.paragraph_format.right_indent=Inches(.18)
p.paragraph_format.space_after=Pt(3); p.paragraph_format.line_spacing=1.0
r=p.add_run(abstract); r.font.name='Times New Roman'; r.font.size=Pt(8.4)

p=doc.add_paragraph()
p.alignment=WD_ALIGN_PARAGRAPH.JUSTIFY
p.paragraph_format.left_indent=Inches(.18); p.paragraph_format.right_indent=Inches(.18)
p.paragraph_format.space_after=Pt(6)
r=p.add_run('Index Terms— battery energy storage, peak shaving, residential demand, smart grid telemetry, state of charge, Python data analytics, Flask dashboard.')
r.font.name='Times New Roman'; r.font.size=Pt(8.2)

# Continuous section break into IEEE-style two columns.
sec2=doc.add_section(WD_SECTION.CONTINUOUS)
sec2.page_width=Inches(8.27); sec2.page_height=Inches(11.69)
sec2.top_margin=Inches(.75); sec2.bottom_margin=Inches(1.0)
sec2.left_margin=Inches(.625); sec2.right_margin=Inches(.625)
cols=sec2._sectPr.xpath('./w:cols')
if not cols:
    cols_el=OxmlElement('w:cols')
    sec2._sectPr.append(cols_el)
    cols=[cols_el]
cols[0].set(qn('w:num'),'2')
cols[0].set(qn('w:space'),'240')
cols[0].set(qn('w:sep'),'0')

# Keep the manuscript free of running headers, footers, and page numbers.
# I. Introduction
add_heading(doc,'I. INTRODUCTION',1)
add_body(doc,'Residential battery energy storage systems (BESSs) can shift electricity use across time by charging when demand is lower or photovoltaic (PV) generation is available and discharging when household demand rises. Peak shaving is one application: stored energy is released during high-demand intervals to reduce the power imported from the grid. Its practical effect depends on load timing, battery power and energy limits, state of charge (SOC), PV output, and the dispatch strategy [2]–[6].')
add_body(doc,'This project examines measured battery operation rather than designing a new controller. The research objectives are to characterize household load, grid import, battery power, and SOC; compare charging, discharging, and idle intervals; identify unusual observations using a reproducible statistical rule; quantify linear associations; and estimate the difference between a defined battery-free baseline and observed grid import. The analysis is implemented in GridScope, a Flask application extended from the supplied Laboratory Activity 10 manual [12].')
add_body(doc,'The assigned research concept is GRD-04, Peak Shaving Discharge. The study is restricted to one StoreNet household and a seven-day interval. It therefore provides a descriptive case study, not a population-wide estimate or a controlled experiment.')

# II. Literature review
add_heading(doc,'II. LITERATURE REVIEW',1)
add_body(doc,'Residential battery storage has been studied for self-consumption, load shifting, and peak-demand reduction. Leadbetter and Swan modeled battery storage for residential peak shaving using realistic household electricity profiles [5]. Mair et al. examined domestic battery sizing for load smoothing and peak shaving from measured per-minute demand data [3]. Jankowiak et al. evaluated decentralized residential batteries in a test-house setting and reported that realized benefits depend on battery sizing and management strategy [4]. These studies motivate analysis of both the timing and magnitude of battery discharge.')
add_body(doc,'The StoreNet project provides field measurements from an Irish energy community. Its data descriptor reports household power and energy profiles, including consumption, PV generation, grid import and export, battery charging and discharging, and SOC at one-minute resolution [1]. The associated StoreNet control work describes a hierarchical approach that combines day-ahead scheduling with local real-time control for residential energy storage [2]. The dataset is therefore relevant to the GRD-04 concept because it contains measured demand and battery variables at a common temporal resolution.')
add_body(doc,'A recent review of battery optimization in the built environment identifies peak shaving, self-consumption, demand response, and battery degradation as distinct operating objectives with different constraints [6]. The present work does not optimize dispatch or estimate economic savings. Its contribution is a reproducible descriptive pipeline that links measured telemetry, transparent baseline assumptions, statistical summaries, and an authenticated web dashboard.')

# III. System architecture and mathematical framework
add_heading(doc,'III. SYSTEM ARCHITECTURE AND MATHEMATICAL FRAMEWORK',1)
add_body(doc,'GridScope separates data processing from Flask route handling. The pipeline reads the approved CSV files, standardizes timestamps and numeric fields, applies the H4 date filter, records cleaning decisions, derives engineering variables, computes statistics, creates visualizations, and exports tables. The Flask layer provides registration, sign-in, protected research views, output delivery, and sign-out. Activity 10 components retained include Flask, Jinja2 templates, Flask-WTF forms and CSRF protection, Flask-SQLAlchemy with SQLite, Flask-Login, password hashing, profile and student models, and protected-route patterns [12].')
add_figure(doc,paper_dir/'pipeline_architecture.png',3.15,'Fig. 1. GridScope processing pipeline and protected Flask presentation layer.')
add_body(doc,'For each one-minute interval, the primary file stores energy in watt-hours (Wh). Average power is obtained by dividing interval energy by one minute in hours and converting watts to kilowatts:')
add_equation(doc,'P(kW) = E(Wh) / (1/60 h) / 1000 = 0.06 × E(Wh).')
add_body(doc,'Battery net power is defined as discharge power minus charge power. Positive values indicate discharge and negative values indicate charging. The estimated battery-free grid-import baseline is defined as the nonnegative difference between household load and PV generation:')
add_equation(doc,'P_battery = P_discharge − P_charge')
add_equation(doc,'P_baseline = max(P_load − P_PV, 0).')
add_body(doc,'The peak-demand difference is the maximum estimated baseline minus the maximum measured grid import. Its percentage is divided by the estimated baseline peak. This is a counterfactual estimate under unchanged load and PV assumptions, not a directly measured no-battery condition or a causal effect:')
add_equation(doc,'ΔP_peak = max(P_baseline) − max(P_grid,observed)')
add_equation(doc,'R = [ΔP_peak / max(P_baseline)] × 100%.')
add_body(doc,'Descriptive statistics include count, mean, median, sample standard deviation, and sample variance. NumPy uses ddof = 1 for the sample standard deviation and variance. Pandas adjusted sample skewness describes distribution asymmetry. The interquartile range is Q3 − Q1; values below Q1 − 1.5IQR or above Q3 + 1.5IQR are flagged. Pearson correlation is used for linear association when both variables have nonzero variance. Correlation does not establish causation.')

# IV. Data processing pipeline
add_heading(doc,'IV. DATA PROCESSING PIPELINE',1)
add_heading(doc,'A. Dataset and variables',2)
add_body(doc,'The primary file is H4_Wh.csv from the StoreNet Figshare collection [1]. It contains one-minute household energy measurements for H4. H4_W.csv is retained as a supplementary power file for cross-file validation only; the two files are not merged into the primary analysis. The published data descriptor identifies 20 household power files and 20 household energy files, plus a weather file, for 2020 [1].')
vars_rows=[
    ['Dataset field','Meaning','Unit'],
    ['date','One-minute timestamp','date/time'],
    ['Consumption(Wh)','Household demand energy','Wh / interval'],
    ['Production(Wh)','PV generation energy','Wh / interval'],
    ['Charge / Discharge','Battery energy flows','Wh / interval'],
    ['From grid / Feed-in','Grid import / export energy','Wh / interval'],
    ['State of Charge(%)','Battery state of charge','%'],
]
add_table(doc,vars_rows[0],vars_rows[1:],[1.05,1.55,.62],7.0)
add_caption(doc,'TABLE I — PRIMARY DATASET VARIABLES')
add_heading(doc,'B. Unique filter and cleaning',2)
add_body(doc,'The analysis uses household H4 from 20 April 2020 at 00:00 through 26 April 2020 at 23:59, inclusive. The expected number of one-minute records is 7 × 24 × 60 = 10,080. The filtered primary file contains exactly 10,080 rows. No numeric cells are missing, no timestamps are duplicated, and no internal one-minute gaps occur within the selected period. No statistical outliers are removed; IQR flags are retained for interpretation.')
quality_rows=[
    ['Check','Full H4_Wh file','Selected week'],
    ['Rows loaded','526,979','10,080'],
    ['Expected minute slots','527,040','10,080'],
    ['Absent slots','61 at beginning','0'],
    ['Missing numeric cells','0','0'],
    ['Duplicate timestamps','0','0'],
    ['Internal time gaps','0','0'],
    ['Energy-balance flags','—','5'],
]
add_table(doc,quality_rows[0],quality_rows[1:],[1.12,1.1,1.0],7.0)
add_caption(doc,'TABLE II — DATA QUALITY AND CLEANING SUMMARY')
add_body(doc,'The full-year H4_Wh file begins at 01:01 on 1 January 2020, leaving 61 initial calendar-minute slots absent relative to the leap-year calendar. After the first recorded timestamp, the file is continuous. An energy-balance check uses grid import + PV generation + battery discharge = household consumption + battery charge + grid feed-in. Five selected-week records exceed a 0.02 Wh residual tolerance; the maximum absolute residual is 1.77 Wh. These records are flagged and retained rather than silently deleted.')
stage_rows=[
    ['Stage','Implementation','Recorded output'],
    ['Load / standardize','Read CSVs; validate columns; parse dates and numeric fields.','Full-year row count and conversion checks.'],
    ['Filter','Select H4, 20–26 April 2020, inclusive.','10,080 retained one-minute records.'],
    ['Clean','Check missing values, duplicates, gaps, invalid ranges, and balance residuals.','Cleaning summary; five balance flags retained.'],
    ['Analyze','NumPy statistics, Pandas skewness, IQR fences, Pearson r, and mode groups.','JSON and CSV statistical tables.'],
    ['Visualize','Matplotlib static plots and Plotly time-progressive animations.','Three PNGs and two self-contained HTML files.'],
    ['Present / export','Protected Flask routes serve the dashboard and outputs.','Authenticated dashboard and downloadable tables.'],
]
add_table(doc,stage_rows[0],stage_rows[1:],[.62,1.45,1.1],6.5)
add_caption(doc,'TABLE III — PIPELINE STAGES AND REPRODUCIBLE OUTPUTS')

add_heading(doc,'C. Supplementary power-file validation',2)
add_body(doc,'The H4_W file has eleven rows with missing measurement fields in the selected week. Its timestamps require an empirically determined one-hour forward alignment during the 2020 daylight-saving interval to match the H4_Wh timestamps. After alignment, 10,069 complete power pairs remain. More than 99.9% of matched discharge, charge, PV-production, and consumption values agree with energy-derived average power within 1 W, and SOC agrees exactly. Three energy-derived discharge values exceed the 3.3 kW nominal rating reported for StoreNet batteries [1]; the corresponding power-file records are missing or lower. These values are flagged for review.')
val_rows=[
    ['Power variable','Matched rows','Within 1 W','Mean abs. diff.'],
    ['Discharge','10,069','99.980%','0.516 W'],
    ['Charge','10,069','99.990%','0.160 W'],
    ['PV production','10,069','99.970%','0.211 W'],
    ['Consumption','10,069','99.911%','0.892 W'],
    ['SOC exact match','10,069','100.000%','—'],
]
add_table(doc,val_rows[0],val_rows[1:],[1.0,.75,.75,.75],6.8)
add_caption(doc,'TABLE IV — ALIGNED POWER-FILE CROSS-CHECK')
add_body(doc,'The three high discharge observations occur on 23 April at 09:56 (4.709 kW), 23 April at 09:57 (6.150 kW), and 24 April at 18:22 (3.414 kW). The first corresponding power record is missing; the other two aligned values are lower. The primary analysis remains based on H4_Wh because it directly includes grid import and export energy. The peak observation used in the main comparison is separately corroborated by the aligned power file.')

# V. Results
add_heading(doc,'V. RESULTS',1)
add_heading(doc,'A. Descriptive statistics and distributions',2)
stats_rows=[['Variable (unit)','n','Mean','Median','SD','Variance']]
for row in summary['descriptive_statistics']:
    stats_rows.append([f"{row['variable']} ({row['unit']})",f"{row['count']:,}",f"{row['mean']:.4f}",f"{row['median']:.4f}",f"{row['sample_std_ddof1']:.4f}",f"{row['sample_variance_ddof1']:.4f}"])
add_table(doc,stats_rows[0],stats_rows[1:],[.98,.45,.46,.46,.42,.56],6.5)
add_caption(doc,'TABLE V — DESCRIPTIVE STATISTICS (SAMPLE SD AND VARIANCE, ddof = 1)')
dist_rows=[['Variable','Skewness','Q1','Q3','IQR']]
for row in summary['descriptive_statistics']:
    dist_rows.append([row['variable'],f"{row['skewness_pandas_adjusted']:.3f}",f"{row['q1']:.3f}",f"{row['q3']:.3f}",f"{row['iqr']:.3f}"])
add_table(doc,dist_rows[0],dist_rows[1:],[1.15,.5,.45,.45,.45],6.8)
add_caption(doc,'TABLE VI — SKEWNESS AND INTERQUARTILE SPREAD')
add_body(doc,'Household consumption and grid import are strongly right-skewed (skewness 3.098 and 3.807). Their means exceed their medians, indicating that a smaller number of high-demand intervals raise the average. SOC is less skewed (−0.357), while battery net power has positive skewness (1.328). The IQR values show the central spread of each variable and complement the standard deviation, which is sensitive to extreme observations.')
add_heading(doc,'B. Operating-mode comparison',2)
group_rows=[['Mode','Count','Mean load (kW)','Mean grid (kW)','Mean SOC (%)']]
for row in summary['group_comparison']:
    group_rows.append([row['operating_mode'],f"{row['count']:,}",f"{row['mean_load_kw']:.3f}",f"{row['mean_grid_import_kw']:.3f}",f"{row['mean_soc_percent']:.2f}"])
add_table(doc,group_rows[0],group_rows[1:],[.68,.42,.72,.72,.62],6.7)
add_caption(doc,'TABLE VII — MEAN OPERATING VALUES BY BATTERY MODE')
add_body(doc,'The discharging group has a higher mean household load (0.996 kW) than the charging group (0.326 kW), while its mean grid import is lower (0.096 kW versus 0.512 kW). Idle observations have the lowest mean load (0.230 kW) and a mean SOC of 72.70%. The group sizes are 4,358 charging, 3,138 discharging, and 2,584 idle intervals. Because modes are defined from observed battery flows, these groups are not randomly assigned.')
add_body(doc,'Mode classification is performed independently for every one-minute interval using the measured charge and discharge energy fields. A record is classified as charging only when charge is positive and discharge is zero, and as discharging only when discharge is positive and charge is zero. Intervals with both flows equal to zero are idle; simultaneous positive flows are retained as a separate category rather than forced into either main group. No simultaneous-flow intervals occurred in the selected week. This rule makes the comparison reproducible and ties each group directly to the recorded battery operation.')
add_heading(doc,'C. Correlation and outlier assessment',2)
corr_rows=[['Variable pair','Pearson r']]
for row in summary['correlations']:
    if (row['variable_1'],row['variable_2']) in [
        ('Household consumption','Battery discharge'),
        ('Household consumption','Battery net power'),
        ('Household consumption','Grid import'),
        ('Household consumption','State of charge'),
    ]:
        corr_rows.append([f"{row['variable_1']} vs. {row['variable_2']}",f"{row['pearson_r']:.3f}"])
add_table(doc,corr_rows[0],corr_rows[1:],[2.25,.8],7.0)
add_caption(doc,'TABLE VIII — SELECTED PEARSON CORRELATIONS')
out_rows=[['Variable','Upper fence','Flagged','Share']]
for row in summary['outlier_assessment']:
    out_rows.append([row['variable'],f"{row['upper_fence']:.3f}",f"{row['flagged_total']:,}",f"{row['flagged_percent']:.2f}%"])
add_table(doc,out_rows[0],out_rows[1:],[1.2,.7,.6,.55],6.9)
add_caption(doc,'TABLE IX — IQR OUTLIER FLAGS; ALL FLAGGED ROWS RETAINED')
add_body(doc,'Household load and battery discharge have a positive Pearson correlation of 0.769. Load is also positively correlated with battery net power (r = 0.678) and grid import (r = 0.479), while its correlation with SOC is weakly negative (r = −0.141). The correlation summarizes linear co-movement in this sample and does not establish that load caused battery dispatch. The IQR rule flags 1,624 load observations (16.11%), 1,683 grid-import observations (16.70%), and 2,594 battery-net-power observations (25.73%). These flags may represent real operating events and are not automatically faults.')
add_body(doc,'The relatively high flagged shares should be interpreted in the context of the observed distributions. Household load and grid import contain many low-power intervals, which produce narrow interquartile ranges and comparatively low upper fences. Consequently, legitimate high-demand periods can be flagged by the 1.5IQR rule. Removing these intervals would risk deleting the very peak events relevant to GRD-04. The pipeline therefore reports counts and thresholds while retaining all observations; engineering review, rather than a statistical fence alone, is required before labeling a point as a sensor error or equipment fault.')
add_heading(doc,'D. Peak-demand comparison',2)
peak=summary['peak_shaving']
peak_rows=[
    ['Metric','Value'],
    ['Estimated battery-free peak',f"{peak['baseline_peak_kw']:.4f} kW"],
    ['Observed grid-import peak',f"{peak['observed_grid_import_peak_kw']:.4f} kW"],
    ['Estimated difference',f"{peak['estimated_peak_difference_kw']:.4f} kW"],
    ['Relative difference',f"{peak['estimated_peak_difference_percent']:.2f}%"],
    ['Coincident timestamp',peak['baseline_peak_timestamp']],
    ['Battery discharge at peak',f"{peak['at_baseline_peak']['battery_discharge_kw']:.4f} kW"],
    ['SOC at peak',f"{peak['at_baseline_peak']['state_of_charge_percent']:.0f}%"],
]
add_table(doc,peak_rows[0],peak_rows[1:],[1.75,1.1],7.0)
add_caption(doc,'TABLE X — COINCIDENT PEAK-DEMAND COMPARISON')
add_body(doc,'At 09:32 on 25 April 2020, household load was 10.622 kW, PV generation was zero, battery discharge was 3.200 kW, grid import was 7.422 kW, and SOC was 15%. The estimated battery-free peak and observed grid-import peak occur at this same timestamp. The derived difference is 3.200 kW or 30.12%. The 95th-, 99th-, and 99.9th-percentile differences are 45.79%, 29.45%, and 8.67%, respectively, showing that the result depends on the selected upper-tail threshold.')
daily_rows=[['Date','Estimated baseline peak (kW)','Measured grid peak (kW)']]
for row in summary['daily_peak_comparison']:
    daily_rows.append([row['date'],f"{row['estimated_no_battery_peak_kw']:.3f}",f"{row['measured_grid_import_peak_kw']:.3f}"])
add_table(doc,daily_rows[0],daily_rows[1:],[.72,1.1,1.1],6.8)
add_caption(doc,'TABLE XI — DAILY MAXIMUM GRID-IMPORT COMPARISON')
add_body(doc,'The daily comparison shows that the estimated baseline and observed grid peaks do not differ by a constant amount. On 21 and 22 April, observed grid peaks are much lower than the estimated baseline peaks. On 24 April, measured grid import (5.885 kW) exceeds the estimated baseline peak (5.436 kW), consistent with charging increasing import during an interval that is not the week’s maximum demand. This reinforces the need to evaluate both charging and discharging behavior.')

add_figure(doc,work/'outputs/static/demand_profile.png',3.15,'Fig. 2. Household load, observed grid import, and estimated battery-free grid import.')
add_figure(doc,work/'outputs/static/operating_mode_boxplot.png',3.15,'Fig. 3. Household load and grid import distributions by battery operating mode.')
add_figure(doc,work/'outputs/static/load_vs_discharge_scatter.png',3.15,'Fig. 4. Household load versus battery discharge power, grouped by operating mode.')
add_heading(doc,'E. Playable data-animation outputs',2)
add_body(doc,'Two self-contained Plotly HTML animations are generated from the same cleaned subset. Animation 1 reveals the hourly progression of household load, observed grid import, and the estimated battery-free baseline over 168 hourly frames. Animation 2 advances through seven daily frames and compares hourly load, grid import, and signed battery power. Both animations include Play, Pause, and a frame slider in the protected dashboard. The following static images are representative final frames; they do not replace the playable in-app animations.')
add_figure(doc,work/'outputs/static/animation_hourly_preview.png',3.15,'Fig. 5. Final frame of the chronological hourly demand animation.')
add_figure(doc,work/'outputs/static/animation_daily_preview.png',3.15,'Fig. 6. Daily operating profile used by the seven-frame battery animation.')

# VI. Technical discussion
add_heading(doc,'VI. TECHNICAL DISCUSSION',1)
add_body(doc,'The operating-mode comparison is consistent with a battery being dispatched during higher-demand intervals: mean load is higher during discharging, and mean grid import is lower than during charging. However, the mode labels are derived from the battery flow measurements, so the comparison is descriptive and affected by dispatch selection. The positive load–discharge correlation (r = 0.769) supports the observation that discharge tends to coincide with higher household load, but it is not a causal estimate.')
add_body(doc,'The estimated battery-free baseline provides a transparent comparison by subtracting PV generation from household load and setting negative values to zero. It assumes load and PV generation would be unchanged in the absence of battery storage. It does not reproduce a controlled no-battery experiment, account for battery losses or controller constraints, or estimate tariff savings. The 30.12% difference should therefore be described as an estimated peak difference for the selected sample, not as a proven causal reduction.')
add_body(doc,'Daily peaks show that battery operation does not reduce grid import at every interval. On 21 and 22 April, measured grid-import peaks are lower than the estimated baseline peaks. On 24 April, the measured grid-import peak is higher than the baseline peak, illustrating that charging can increase import when PV output is insufficient. The percentile comparison is also important: the estimated difference decreases from 45.79% at the 95th percentile to 8.67% at the 99.9th percentile. A broader study should evaluate billing-period peaks and multiple households.')
add_body(doc,'The percentile comparison helps distinguish a single extreme interval from broader upper-tail behavior. The 95th-percentile baseline exceeds measured grid import by 1.033 kW (45.79%), while the 99th-percentile difference is 1.137 kW (29.45%). At the 99.9th percentile, the difference narrows to 0.470 kW (8.67%). These percentile values are calculated separately from the two distributions and are not paired interval-by-interval treatment effects. They provide a descriptive sensitivity check, while the coincident maximum is the specific time-aligned comparison used for the 30.12% peak difference.')
add_body(doc,'The seven-day energy totals are 85.690 kWh household consumption, 50.274 kWh PV generation, 42.975 kWh battery charge, 38.618 kWh battery discharge, 50.923 kWh grid import, and 11.143 kWh grid feed-in. These interval-energy sums are not a battery round-trip efficiency estimate because SOC boundary conditions, conversion losses, and internal operating details are not fully characterized.')
energy_rows=[
    ['Energy quantity','Selected-week total'],
    ['Household consumption','85.690 kWh'],
    ['PV generation','50.274 kWh'],
    ['Battery charge','42.975 kWh'],
    ['Battery discharge','38.618 kWh'],
    ['Grid import','50.923 kWh'],
    ['Grid feed-in','11.143 kWh'],
]
add_table(doc,energy_rows[0],energy_rows[1:],[1.55,1.25],7.0)
add_caption(doc,'TABLE XII — ENERGY TOTALS FOR THE SELECTED WEEK')
add_body(doc,'The application extends the Activity 10 Flask foundation with animated sign-in, sign-up, and sign-out interfaces; hashed passwords; validated registration; CSRF protection; persistent SQLite accounts; protected dashboard and dataset routes; and authenticated output downloads. The dashboard displays the three static graphs, two Play/Pause Plotly animations, numerical tables, outlier flags, correlations, and the selected subset. Fig. 7 and Fig. 8 are static template previews rendered from the application Jinja templates; they illustrate the intended interface but do not substitute for local live-route verification.')
add_figure(doc,dash_path,3.15,'Fig. 7. GridScope protected research-dashboard template preview.')
add_figure(doc,auth_path,3.15,'Fig. 8. Sign-in and sign-out interface template previews.')
add_body(doc,'The data pipeline was executed three times in the build environment. End-to-end processing took 2.74–3.50 s, with a median of 3.05 s. The measured scope includes reading the full-year primary and supplementary CSV files, filtering and cleaning, cross-file validation, statistical calculations, graph and animation generation, and table exports; it excludes Flask startup and browser rendering. The environment used Python 3.13.5, NumPy 2.3.5, Pandas 2.2.3, Matplotlib 3.10.8, and Plotly 6.5.2.')
add_body(doc,'Six automated pipeline tests passed, covering the selected row count and peak metrics, exported graphs and animations, required-column validation, inclusive filtering and empty-subset handling, sample variance and IQR flags, and undefined correlation for a constant variable. Six Flask route tests are included but were skipped in the build environment because Flask and its extensions were not installed there. They must be run after installing requirements.txt. A fresh local setup and browser demonstration are still required before final LMS submission.')
test_rows=[
    ['Verification area','Result in this build'],
    ['Data pipeline unit tests','6 passed. Includes row counts, peak metrics, output exports, filters, cleaning, IQR, and correlation edge cases.'],
    ['Flask authentication / route tests','6 included but skipped because Flask dependencies were unavailable in the build environment. Run after installing requirements.txt.'],
    ['Browser demonstration','Pending local execution: account registration, login, protected routes, animation playback, logout, and error feedback.'],
]
add_table(doc,test_rows[0],test_rows[1:],[1.05,2.15],6.7)
add_caption(doc,'TABLE XIII — AUTOMATED VERIFICATION STATUS')
add_body(doc,'The application keeps its secret key and SQLite account database in the instance directory, which is excluded from source control. Passwords are stored as hashes, and state-changing forms use CSRF tokens. Research output files are delivered through authenticated routes rather than the public static directory. These controls support a reproducible local demonstration while keeping account records and secret values out of the submitted repository.')
add_body(doc,'The automated pipeline tests are designed to verify both expected outputs and edge cases, including missing required columns, empty date filters, constant-variable correlation, and preservation of IQR-flagged observations. The Flask integration tests cover registration, duplicate-account rejection, password hashing, invalid credentials, protected research routes, and logout behavior. Since the build environment did not contain Flask and its extensions, those route tests are included but not claimed as executed. A final local demonstration must run the integration suite and confirm the dashboard, authenticated graph and animation routes, output regeneration, and session termination in the student environment.')


add_heading(doc,'A. Limitations and future work',2)
add_body(doc,'The study covers one household and one week; it does not represent other homes, seasons, tariff structures, or battery control strategies. The estimated baseline is a derived counterfactual, not a parallel no-battery experiment. Three energy-derived discharge observations exceed the nominal 3.3 kW rating and are not fully corroborated by the aligned power file, while five records show small energy-balance residuals above tolerance. These records are retained and disclosed. Future work should examine additional households and periods, review flagged intervals against inverter logs, model SOC and power constraints, and evaluate a documented dispatch policy against a more complete baseline.')
add_body(doc,'The individual Figshare dataset-item license should be checked before publicly redistributing raw CSV files. The associated data-descriptor article is open access under CC BY 4.0 [1], but that article license is not assumed to establish the license of every repository file. The project README records this limitation and the source citation.')

# VII. Conclusion
add_heading(doc,'VII. CONCLUSION',1)
add_body(doc,'This project developed GridScope, a Flask-based engineering data analytics application for GRD-04 Peak Shaving Discharge. A reproducible Python pipeline analyzed 10,080 one-minute H4 energy observations from 20–26 April 2020. Household load was higher during discharging than charging, and the load–discharge Pearson correlation was 0.769. At the coincident peak timestamp, the estimated battery-free grid demand was 10.622 kW and observed grid import was 7.422 kW, producing a derived difference of 3.200 kW or 30.12%. This result is a counterfactual estimate under stated assumptions, not a controlled causal effect. The project integrates statistical summaries, data-quality checks, three static graphs, two playable animations, and a protected Flask dashboard while preserving the limitations of the measured dataset.')

# References
add_heading(doc,'REFERENCES',1)
refs=[
'[1] R. Trivedi, M. Bahloul, A. Saif, S. Patra, and S. Khadem, “Comprehensive Dataset on Electrical Load Profiles for Energy Community in Ireland,” Scientific Data, vol. 11, art. no. 621, 2024, doi: 10.1038/s41597-024-03454-2.',
'[2] M. Bahloul, L. Breathnach, and S. Khadem, “Design and Field Implementation of a Hierarchical Control Solution for Residential Energy Storage Systems,” IEEE Transactions on Smart Grid, vol. 14, no. 2, pp. 1083–1092, Mar. 2023, doi: 10.1109/TSG.2022.3198224.',
'[3] J. Mair, K. Suomalainen, D. M. Eyers, and M. W. Jack, “Sizing domestic batteries for load smoothing and peak shaving based on real-world demand data,” Energy and Buildings, vol. 250, art. no. 111109, 2021, doi: 10.1016/j.enbuild.2021.111109.',
'[4] C. Jankowiak, A. Zacharopoulos, C. Brandoni, P. Keatley, P. MacArtain, and N. Hewitt, “Assessing the benefits of decentralised residential batteries for load peak shaving,” Journal of Energy Storage, vol. 32, art. no. 101779, 2020, doi: 10.1016/j.est.2020.101779.',
'[5] J. Leadbetter and L. Swan, “Battery storage system for residential electricity peak demand shaving,” Energy and Buildings, vol. 55, pp. 685–692, 2012, doi: 10.1016/j.enbuild.2012.09.035.',
'[6] S. Coccato, K. Barhmi, I. Lampropoulos, S. Golroodbari, and W. van Sark, “A Review of Battery Energy Storage Optimization in the Built Environment,” Batteries, vol. 11, no. 5, art. no. 179, 2025, doi: 10.3390/batteries11050179.',
'[7] W. McKinney, “Data Structures for Statistical Computing in Python,” in Proc. 9th Python in Science Conf., 2010, pp. 51–56, doi: 10.25080/Majora-92bf1922-00a.',
'[8] C. R. Harris et al., “Array programming with NumPy,” Nature, vol. 585, pp. 357–362, 2020, doi: 10.1038/s41586-020-2649-2.',
'[9] J. D. Hunter, “Matplotlib: A 2D graphics environment,” Computing in Science & Engineering, vol. 9, no. 3, pp. 90–95, 2007, doi: 10.1109/MCSE.2007.55.',
'[10] Plotly Technologies Inc., “Plotly Python Graphing Library,” Plotly Documentation. [Online]. Available: https://plotly.com/python/. Accessed: Dec. 6, 2026.',
'[11] Pallets Projects, “Flask Documentation,” Flask Documentation. [Online]. Available: https://flask.palletsprojects.com/. Accessed: Dec. 6, 2026.',
'[12] G. A. M. Madrigal, “Building Web Applications with Flask,” Computer Programming 1, Activity 10 Laboratory Manual, Electronics Engineering Department, Technological University of the Philippines–Manila, 2026.',
]
for ref in refs: add_reference(doc,ref)

docx_path=paper_dir/'Suatin_TUPM-26-1180_IEEE_Paper.docx'
doc.save(docx_path)
print("saved",docx_path,docx_path.stat().st_size)
