from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
from pptx.enum.dml import MSO_THEME_COLOR
from pptx.enum.text import MSO_AUTO_SIZE

OUT = r"c:\Users\Administrator\Downloads\pakec\Pakistan_Ecommerce_Price_Intelligence_Presentation.pptx"

prs = Presentation()
prs.slide_width = Inches(13.333)
prs.slide_height = Inches(7.5)

NAVY = RGBColor(18, 42, 76)
BLUE = RGBColor(47, 111, 184)
LIGHT_BLUE = RGBColor(225, 236, 248)
PURPLE = RGBColor(112, 80, 173)
GREEN = RGBColor(47, 133, 99)
LIGHT_GREEN = RGBColor(229, 244, 237)
ORANGE = RGBColor(220, 139, 49)
RED = RGBColor(190, 64, 70)
LIGHT_GRAY = RGBColor(244, 246, 248)
MID_GRAY = RGBColor(101, 112, 125)
DARK = RGBColor(35, 43, 52)
WHITE = RGBColor(255, 255, 255)


def set_bg(slide, color=WHITE):
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = color


def add_text(slide, text, left, top, width, height, size=20, color=DARK,
             bold=False, align=PP_ALIGN.LEFT, font="Aptos", valign=MSO_ANCHOR.TOP):
    box = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = box.text_frame
    tf.clear()
    tf.margin_left = Inches(0.05)
    tf.margin_right = Inches(0.05)
    tf.margin_top = Inches(0.03)
    tf.margin_bottom = Inches(0.03)
    tf.vertical_anchor = valign
    p = tf.paragraphs[0]
    p.text = text
    p.alignment = align
    p.font.name = font
    p.font.size = Pt(size)
    p.font.bold = bold
    p.font.color.rgb = color
    return box


def add_title(slide, title, subtitle=None, section=None):
    add_text(slide, title, 0.65, 0.38, 12.0, 0.55, 28, NAVY, True)
    slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.65), Inches(1.02), Inches(12.03), Inches(0.035)).fill.solid()
    line = slide.shapes[-1]
    line.fill.fore_color.rgb = BLUE
    line.line.fill.background()
    if subtitle:
        add_text(slide, subtitle, 0.68, 1.12, 11.8, 0.4, 12, MID_GRAY)
    if section:
        add_text(slide, section.upper(), 11.45, 0.08, 1.2, 0.25, 9, BLUE, True, PP_ALIGN.RIGHT)


def add_footer(slide, number):
    add_text(slide, "PK Price Intelligence • Academic data-engineering project", 0.65, 7.14, 8.5, 0.22, 8, MID_GRAY)
    add_text(slide, str(number), 12.1, 7.12, 0.55, 0.22, 9, MID_GRAY, True, PP_ALIGN.RIGHT)


def card(slide, x, y, w, h, title, body=None, accent=BLUE, fill=LIGHT_GRAY):
    shape = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    shape.fill.solid(); shape.fill.fore_color.rgb = fill
    shape.line.color.rgb = RGBColor(220, 225, 232)
    strip = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(0.10), Inches(h))
    strip.fill.solid(); strip.fill.fore_color.rgb = accent; strip.line.fill.background()
    add_text(slide, title, x+0.22, y+0.16, w-0.38, 0.36, 16, NAVY, True)
    if body:
        add_text(slide, body, x+0.22, y+0.58, w-0.38, h-0.72, 12, DARK)


def bullet_box(slide, x, y, w, h, items, size=15, accent=BLUE):
    shape = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    shape.fill.solid(); shape.fill.fore_color.rgb = LIGHT_GRAY
    shape.line.color.rgb = RGBColor(220, 225, 232)
    tf = shape.text_frame
    tf.clear(); tf.margin_left = Inches(0.25); tf.margin_right = Inches(0.18)
    tf.margin_top = Inches(0.16); tf.margin_bottom = Inches(0.12)
    for i, item in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.text = item
        p.level = 0
        p.font.name = "Aptos"; p.font.size = Pt(size); p.font.color.rgb = DARK
        p.space_after = Pt(9)
        p.text = "• " + p.text
    return shape


def arrow(slide, x1, y1, x2, y2, color=BLUE):
    ln = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    ln.line.color.rgb = color
    ln.line.width = Pt(2)
    ln.line.end_arrowhead = True


# 1. Title
slide = prs.slides.add_slide(prs.slide_layouts[6]); set_bg(slide, NAVY)
add_text(slide, "Pakistan E-Commerce", 0.75, 1.35, 11.8, 0.7, 38, WHITE, True)
add_text(slide, "Price Intelligence Platform", 0.75, 2.05, 11.8, 0.7, 38, RGBColor(140, 190, 255), True)
add_text(slide, "Daraz vs Telex (Telemart) • Daily price comparison and verified discount analysis", 0.78, 3.05, 11.5, 0.55, 18, RGBColor(220, 232, 245))
add_text(slide, "[Student Name]  |  [Supervisor Name]", 0.78, 5.15, 7.5, 0.35, 14, WHITE)
add_text(slide, "[University] • [Course] • December 2026", 0.78, 5.55, 7.5, 0.35, 13, RGBColor(220, 232, 245))
shape = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(10.2), Inches(4.65), Inches(2.35), Inches(1.25))
shape.fill.solid(); shape.fill.fore_color.rgb = PURPLE; shape.line.fill.background()
add_text(slide, "ACADEMIC\nDATA ENGINEERING", 10.42, 4.92, 1.9, 0.78, 15, WHITE, True, PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)

# 2. Problem
slide = prs.slides.add_slide(prs.slide_layouts[6]); set_bg(slide)
add_title(slide, "The problem: prices are fragmented and time-sensitive", "A shopper needs repeatable evidence, not a one-time manual comparison", "Problem")
card(slide, 0.75, 1.65, 3.85, 3.2, "Prices change quickly", "The same product may have different prices and availability on different days.", BLUE)
card(slide, 4.75, 1.65, 3.85, 3.2, "Listings look different", "Names, specifications, variants and duplicate listings make manual comparison difficult.", PURPLE)
card(slide, 8.75, 1.65, 3.85, 3.2, "Discount claims are hard to verify", "An advertised original price may not prove that today's price is genuinely lower.", ORANGE)
add_text(slide, "Goal: automatically collect, clean, match, store and explain Pakistani e-commerce prices", 1.25, 5.35, 10.8, 0.55, 21, NAVY, True, PP_ALIGN.CENTER)
add_footer(slide, 2)

# 3. Objectives and scope
slide = prs.slides.add_slide(prs.slide_layouts[6]); set_bg(slide)
add_title(slide, "Objectives and project scope", "A complete academic pipeline, from source collection to grounded answers", "Scope")
bullet_box(slide, 0.75, 1.55, 5.85, 4.75, [
    "Collect approved/public Daraz and Telex listings",
    "Preserve raw snapshots and reject invalid records",
    "Clean names, brands, RAM, storage and conditions",
    "Match identical products conservatively",
    "Detect daily price changes",
    "Build a SQLite star schema",
    "Serve a dashboard and read-only AI assistant",
    "Test, monitor and document data quality"
], 16)
card(slide, 7.05, 1.55, 5.55, 2.05, "Included stores", "Daraz: real collected records\nTelex: development sample until approved access", BLUE, LIGHT_BLUE)
card(slide, 7.05, 3.85, 5.55, 2.45, "Included categories", "Mobile phones • laptops • tablets • smart watches\nDaily snapshots • academic, non-commercial use", GREEN, LIGHT_GREEN)
add_footer(slide, 3)

# 4. Architecture
slide = prs.slides.add_slide(prs.slide_layouts[6]); set_bg(slide)
add_title(slide, "End-to-end system architecture", "Collection → data lake → processing → warehouse → applications", "Architecture")
labels = [(0.55, 1.55, 1.65, 0.85, "DARAZ", BLUE), (0.55, 2.65, 1.65, 0.85, "TELEX", PURPLE),
          (2.55, 2.1, 1.8, 1.15, "RAW DATA\nLAKE", NAVY),
          (5.05, 1.55, 1.8, 0.85, "VALIDATE\n+ ARCHIVE", MID_GRAY),
          (5.05, 2.55, 1.8, 0.85, "CLEAN +\nNORMALISE", ORANGE),
          (7.35, 1.55, 1.8, 0.85, "MATCH +\nPRICE CHANGE", GREEN),
          (7.35, 2.55, 1.8, 0.85, "PARQUET", MID_GRAY),
          (9.65, 2.1, 1.8, 1.15, "SQLITE\nWAREHOUSE", NAVY)]
for x,y,w,h,text,c in labels:
    s=slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h)); s.fill.solid(); s.fill.fore_color.rgb=c; s.line.fill.background()
    add_text(slide,text,x+0.08,y+0.12,w-0.16,h-0.24,12,WHITE,True,PP_ALIGN.CENTER,valign=MSO_ANCHOR.MIDDLE)
arrow(slide,2.2,1.98,2.55,2.45); arrow(slide,2.2,3.07,2.55,2.75)
arrow(slide,4.35,2.65,5.05,2.05); arrow(slide,4.35,2.65,5.05,2.97)
arrow(slide,6.85,1.98,7.35,1.98); arrow(slide,6.85,2.98,7.35,2.98)
arrow(slide,9.15,2.65,9.65,2.65)
card(slide, 0.75, 4.15, 3.75, 1.55, "Airflow orchestration", "Schedules collection and processing\nRetries failed tasks", BLUE, LIGHT_BLUE)
card(slide, 4.75, 4.15, 3.75, 1.55, "Processing engines", "PySpark in Docker/Airflow\nLocal PyArrow/Pandas fallback", PURPLE, RGBColor(240,236,248))
card(slide, 8.75, 4.15, 3.75, 1.55, "Serving layer", "Dash dashboard • daily digest\nFixed-tool AI assistant", GREEN, LIGHT_GREEN)
add_footer(slide, 4)

# 5. Collection
slide = prs.slides.add_slide(prs.slide_layouts[6]); set_bg(slide)
add_title(slide, "Data collection and compliance", "Permission-aware collection, immutable snapshots and no rate-limit bypass", "Collection")
card(slide, 0.75, 1.55, 5.75, 4.45, "Daraz", "Approved academic source\n• Public category JSON using ?ajax=true\n• Allowed category paths only\n• Minimum 3-second delay\n• No search, checkout, customer or review data", BLUE, LIGHT_BLUE)
card(slide, 6.95, 1.55, 5.75, 4.45, "Telex / Telemart", "Shopify feed, sitemap and UCP routes implemented\n• HTTP 429 occurred during testing\n• No bypass or browser spoofing\n• 24 labelled hand-written records used for development\n• Real Telex comparisons remain pending approval", PURPLE, RGBColor(240,236,248))
add_text(slide, "Raw snapshots are date-partitioned and protected against in-place modification.", 1.25, 6.28, 10.8, 0.35, 15, NAVY, True, PP_ALIGN.CENTER)
add_footer(slide, 5)

# 6. Cleaning
slide = prs.slides.add_slide(prs.slide_layouts[6]); set_bg(slide)
add_title(slide, "Cleaning and normalisation", "Convert inconsistent listings into comparable product records", "Processing")
card(slide, 0.75, 1.55, 3.65, 4.65, "Clean", "• Remove HTML and scripts\n• Standardise whitespace and text\n• Parse PKR prices\n• Remove duplicates\n• Infer brand from title", BLUE)
card(slide, 4.84, 1.55, 3.65, 4.65, "Extract", "• Model key\n• RAM and storage\n• Category and series\n• New / used / refurbished\n• Accessory status", PURPLE)
card(slide, 8.93, 1.55, 3.65, 4.65, "Reject", "• Missing name or source ID\n• Missing or negative price\n• Price above Rs 5 million\n• Incorrect currency\n• Invalid availability or discount", ORANGE)
add_text(slide, "Before: “Samsung  Galaxy A17  128GB  – 5G”     →     After: Brand=Samsung • Storage=128GB • Category=Mobile phone", 0.9, 6.38, 11.5, 0.45, 14, NAVY, True, PP_ALIGN.CENTER)
add_footer(slide, 6)

# 7. Matching
slide = prs.slides.add_slide(prs.slide_layouts[6]); set_bg(slide)
add_title(slide, "Conservative cross-store matching", "Prevent false matches between near-looking but incompatible listings", "Matching")
card(slide, 0.75, 1.55, 3.45, 4.65, "1 • Hard blockers", "Must share:\n• Brand\n• Category\n• New-condition status\n• RAM and storage\n• Model / variant / series", BLUE, LIGHT_BLUE)
card(slide, 4.94, 1.55, 3.45, 4.65, "2 • Weighted score", "Brand 25%\nModel + variant 30%\nStorage 15%\nRAM 5%\nSeries 5%\nTitle similarity 20%", PURPLE, RGBColor(240,236,248))
card(slide, 9.13, 1.55, 3.45, 4.65, "3 • Confidence", "High: ≥ 0.85\nMedium: ≥ 0.70\nLow: ≥ 0.55\nUnmatched: < 0.55 or blocked", GREEN, LIGHT_GREEN)
add_text(slide, "Only high- and medium-confidence matches appear as confirmed comparisons.", 1.0, 6.38, 11.3, 0.4, 16, NAVY, True, PP_ALIGN.CENTER)
add_footer(slide, 7)

# 8. Warehouse
slide = prs.slides.add_slide(prs.slide_layouts[6]); set_bg(slide)
add_title(slide, "Warehouse and historical analytics", "A simple star schema records what, where, when and at what price", "Warehouse")
# center fact
s=slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(5.15), Inches(2.6), Inches(3.05), Inches(1.25)); s.fill.solid(); s.fill.fore_color.rgb=NAVY; s.line.fill.background()
add_text(slide,"FACT PRICE\n+ PRICE CHANGE",5.3,2.87,2.75,0.65,16,WHITE,True,PP_ALIGN.CENTER,valign=MSO_ANCHOR.MIDDLE)
for x,y,w,text,c in [(0.75,1.55,2.7,"DIM PRODUCT",BLUE),(3.7,1.55,2.7,"DIM BRAND",PURPLE),(7.65,1.55,2.7,"DIM CATEGORY",GREEN),(10.35,1.55,2.25,"DIM DATE",ORANGE),(0.75,4.55,2.7,"DIM SOURCE",BLUE),(3.7,4.55,2.7,"DIM SELLER",PURPLE),(7.65,4.55,2.7,"MATCH FACT",GREEN),(10.35,4.55,2.25,"DAILY DIGEST",ORANGE)]:
    sh=slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(0.85)); sh.fill.solid(); sh.fill.fore_color.rgb=LIGHT_GRAY; sh.line.color.rgb=c
    add_text(slide,text,x+0.1,y+0.20,w-0.2,0.45,13,NAVY,True,PP_ALIGN.CENTER)
add_text(slide,"Key rules: one price per product/date • one best match per Daraz listing/date • same-day rows are replaced inside a transaction",1.0,6.08,11.3,0.55,14, NAVY,True,PP_ALIGN.CENTER)
add_footer(slide, 8)

# 9. Discounts
slide = prs.slides.add_slide(prs.slide_layouts[6]); set_bg(slide)
add_title(slide, "Discount verification", "The project verifies a deal against its own recorded history", "Analytics")
card(slide, 0.75, 1.55, 5.55, 4.55, "Verification rule", "1. Record at least 7 earlier snapshots\n2. Calculate the 30-day earlier average\n3. Compare today's price\n4. Mark a clear verdict", BLUE, LIGHT_BLUE)
card(slide, 6.75, 1.55, 5.85, 1.05, "Supported", "Today is ≥5% below the historical average", GREEN, LIGHT_GREEN)
card(slide, 6.75, 2.82, 5.85, 1.05, "Not supported", "Price is neither clearly low nor clearly increased", MID_GRAY, LIGHT_GRAY)
card(slide, 6.75, 4.09, 5.85, 1.05, "Price increased", "Today is >2% above the historical average", RED, RGBColor(248,235,236))
card(slide, 6.75, 5.36, 5.85, 1.05, "Insufficient history", "Fewer than 7 earlier snapshots", ORANGE, RGBColor(248,241,231))
add_footer(slide, 9)

# 10. Dashboard demo
slide = prs.slides.add_slide(prs.slide_layouts[6]); set_bg(slide)
add_title(slide, "Dashboard modules", "Seven connected views in the local Dash application", "Demonstration")
modules=[("Overview","KPI summary + daily digest",BLUE),("Price comparison","Cheapest confirmed matches",PURPLE),("Price history","Trends and recorded prices",GREEN),("Discounts","Historical deal verification",ORANGE),("Brands","Brand/category averages",BLUE),("Data quality","Rejections and pipeline logs",PURPLE),("AI assistant","Database-grounded answers",GREEN)]
for i,(t,b,c) in enumerate(modules):
    row=i//4; col=i%4; x=0.75+col*3.04; y=1.55+row*2.05
    card(slide,x,y,2.78,1.55,t,b,c,WHITE)
add_text(slide,"Open locally: http://localhost:3000",4.0,5.92,5.35,0.45,18,NAVY,True,PP_ALIGN.CENTER)
add_footer(slide,10)

# 11. Current snapshot results
slide = prs.slides.add_slide(prs.slide_layouts[6]); set_bg(slide)
add_title(slide, "Current verified snapshot — 2026-12-07", "Real Daraz records • labelled Telex development sample", "Results")
for i,(val,label,c) in enumerate([("790","raw records",BLUE),("495","clean products",PURPLE),("471","Daraz products",BLUE),("24","Telex sample products",PURPLE),("28","high-confidence matches",GREEN),("6.83%","Daraz candidate match rate",ORANGE)]):
    x=0.75+(i%3)*4.05; y=1.55+(i//3)*2.05
    card(slide,x,y,3.75,1.55,val+"\n"+label,"",c,WHITE)
add_text(slide,"294 Daraz duplicates removed • 1 Daraz outlier rejected • 18 distinct Telex products matched",0.95,5.85,11.45,0.55,15,RED,True,PP_ALIGN.CENTER)
add_text(slide,"TELEX DATA IS SAMPLE DATA — NOT A LIVE COMMERCIAL COMPARISON",1.65,6.45,9.95,0.38,16,WHITE,True,PP_ALIGN.CENTER,valign=MSO_ANCHOR.MIDDLE)
shape=slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE,Inches(1.65),Inches(6.39),Inches(9.95),Inches(0.48)); shape.fill.solid(); shape.fill.fore_color.rgb=RED; shape.line.fill.background(); slide.shapes._spTree.remove(shape._element); slide.shapes._spTree.insert(1,shape._element)
add_footer(slide,11)

# 12. AI assistant
slide = prs.slides.add_slide(prs.slide_layouts[6]); set_bg(slide)
add_title(slide, "AI assistant safety and grounding", "Natural-language questions without unrestricted database access", "AI assistant")
card(slide,0.75,1.55,3.8,4.55,"Question", "“Which store is cheaper for Samsung Galaxy A17?”",BLUE,LIGHT_BLUE)
arrow(slide,4.55,3.4,5.25,3.4)
card(slide,5.25,1.55,3.8,4.55,"Fixed read-only tools", "search_products\ncompare_sellers\nget_price_history\nget_price_changes\ntop_discounts\nbrand_summary",PURPLE,RGBColor(240,236,248))
arrow(slide,9.05,3.4,9.75,3.4)
card(slide,9.75,1.55,2.85,4.55,"Grounded answer", "Supporting rows\nTool calls\nMissing-data notice\nNo invented prices",GREEN,LIGHT_GREEN)
add_text(slide,"Offline rule-based fallback is available if Claude credentials are unavailable.",1.0,6.35,11.3,0.45,15,NAVY,True,PP_ALIGN.CENTER)
add_footer(slide,12)

# 13. Quality and testing
slide = prs.slides.add_slide(prs.slide_layouts[6]); set_bg(slide)
add_title(slide, "Quality, testing and evaluation", "Pipeline evidence is visible rather than assumed", "Quality")
card(slide,0.75,1.55,3.65,4.55,"Automated tests", "Collector • cleaning\nMatching • database\nAssistant • UCP\nPipeline fixtures\nREADME claims 72 tests",BLUE,LIGHT_BLUE)
card(slide,4.84,1.55,3.65,4.55,"Reliability", "Warehouse constraints\nIdempotent reruns\nAirflow retries\nRead-only dashboard connections\nTask and quality logs",PURPLE,RGBColor(240,236,248))
card(slide,8.93,1.55,3.65,4.55,"Matching evaluation", "Precision • recall • F1\nTrue/false positives\nTrue/false negatives\nUp to 150 labelled pairs\nManual real-data evaluation pending",GREEN,LIGHT_GREEN)
add_footer(slide,13)

# 14. Challenges
slide = prs.slides.add_slide(prs.slide_layouts[6]); set_bg(slide)
add_title(slide, "Challenges and engineering solutions", "The design makes limitations visible and controllable", "Challenges")
challenges=[("Source restrictions","Approved collection and permission-respecting fallback"),("Inconsistent titles","Shared cleaning and model extraction rules"),("False matches","Hard blockers plus conservative thresholds"),("Limited history","Explicit insufficient-history verdict"),("Engine differences","Shared Python rules across Spark and fallback"),("Read/write safety","Separate writer and read-only serving connections")]
for i,(t,b) in enumerate(challenges):
    x=0.75+(i%2)*6.05; y=1.55+(i//2)*1.55
    card(slide,x,y,5.75,1.25,t,b,[BLUE,PURPLE,GREEN,ORANGE,BLUE,PURPLE][i],LIGHT_GRAY)
add_footer(slide,14)

# 15. Future work
slide = prs.slides.add_slide(prs.slide_layouts[6]); set_bg(slide)
add_title(slide, "Future work", "Move from an academic snapshot to a larger evidence-based system", "Next steps")
bullet_box(slide,0.75,1.55,5.85,4.85,[
    "Obtain real Telex feed / UCP access",
    "Collect at least 7–30 daily snapshots",
    "Manually label real cross-store pairs",
    "Measure precision, recall and F1",
    "Add more Pakistani stores",
    "Add alerts, authentication and backups",
    "Move to cloud/object storage and monitoring",
    "Expand API or mobile access"
],15)
card(slide,7.05,1.55,5.55,4.85,"Research and product direction","The immediate priority is real source access and longitudinal history.\n\nThat enables:\n• reliable discount conclusions\n• meaningful matching evaluation\n• believable trend analysis\n• stronger academic and user evidence",PURPLE,RGBColor(240,236,248))
add_footer(slide,15)

# 16. Conclusion
slide = prs.slides.add_slide(prs.slide_layouts[6]); set_bg(slide)
add_title(slide, "Conclusion", "A complete, ethical and reproducible academic data-engineering system", "Conclusion")
card(slide,0.75,1.55,3.75,3.85,"Built", "Collection • raw lake • cleaning\nPySpark/fallback • warehouse\nMatching • analytics • monitoring\nDashboard • grounded AI",BLUE,LIGHT_BLUE)
card(slide,4.79,1.55,3.75,3.85,"Demonstrated", "495 clean products\n28 high-confidence matches\nSQL-grounded reporting\nSafety and compliance controls",PURPLE,RGBColor(240,236,248))
card(slide,8.83,1.55,3.75,3.85,"Honest limitations", "Telex records are sample data\nOnly one snapshot is available\nDiscount verdicts need history\nReal matching needs manual labels",ORANGE,RGBColor(248,241,231))
add_text(slide,"Next step: approved real Telex data and 30 days of history",1.0,5.95,11.3,0.55,20,NAVY,True,PP_ALIGN.CENTER)
add_footer(slide,16)

# save
prs.save(OUT)
print(OUT)
