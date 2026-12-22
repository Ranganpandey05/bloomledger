"""Build a spreadsheet with live formulas and cached initial values for previews."""

from datetime import date
from io import BytesIO
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter as col
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.workbook.defined_name import DefinedName

INK, PINE, TEAL = "172F33", "105257", "08726A"
PAPER, MINT, CLOUD, SKY, BLUE = "FFFFFF", "DAF2E9", "F1F6F5", "DCEBFF", "1654A2"
RED, BLUSH, MUTED = "9B3930", "FFE4DE", "4C696B"
INT, INR, RATE, RATIO = '#,##0', '"₹"#,##0;[Red]("₹"#,##0);"-"', "0.0%", '0.00"x"'
DELTA, PP = '+0.0%;-0.0%;0.0%', '+0.0" pp";-0.0" pp";0.0" pp"'
DAY, MONTH = "dd mmm yyyy", "mmm yyyy"


def fill(color):
    return PatternFill("solid", fgColor=color)


def put(ws, ref, value, fmt="General", bg=PAPER, fg=INK, bold=False,
        align="right", size=10, cache=None):
    c = ws[ref]
    c.value = value
    c.font = Font(name="Calibri", size=size, bold=bold, color=fg)
    c.alignment = Alignment(horizontal=align, vertical="center", indent=1)
    c.number_format = fmt
    c.fill = fill(bg)
    if c.data_type == "f":
        assert cache is not None, ref
        ws.initial[ref] = cache
    return c


def ribbon(ws, row, text, bg=PINE, fg=PAPER, size=11, end=8):
    ws.merge_cells(start_row=row, end_row=row, start_column=1, end_column=end)
    ws.row_dimensions[row].height = 34 if size >= 16 else 23
    put(ws, f"A{row}", text, bg=bg, fg=fg, bold=True, align="left", size=size)


def headings(ws, row, names):
    ws.row_dimensions[row].height = 24
    for i, name in enumerate(names, 1):
        put(ws, f"{col(i)}{row}", name, bg=PINE, fg=PAPER, bold=True,
            align="left" if i == 1 else "right")


def page(book, name, title, subtitle, widths):
    ws = book.create_sheet(name)
    ws.initial = {}
    ws.sheet_view.showGridLines = False
    ws.sheet_view.zoomScale = 85
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.sheet_properties.tabColor = TEAL if name in ("Review", "Prepaid") else "8CB8AC"
    ws.page_setup.orientation = "landscape"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 1 if name in ("Review", "Prepaid") else 0
    ws.page_margins.left = ws.page_margins.right = .25
    ws.page_margins.top = ws.page_margins.bottom = .4
    ws.sheet_format.defaultRowHeight = 21
    for i, width in enumerate(widths, 1):
        ws.column_dimensions[col(i)].width = width
    ribbon(ws, 1, "BLOOMLEDGER     /     PERSONAL CARE      •      SIMULATED DATA      /      INR",
           INK, "9BE5CF", 10, len(widths))
    ribbon(ws, 2, title, INK, PAPER, 19, len(widths))
    ribbon(ws, 3, subtitle, CLOUD, MUTED, 10, len(widths))
    return ws


def control(ws, ref, value, fmt, choices=None, high=1, low=0):
    put(ws, ref, value, fmt, SKY, BLUE, True)
    if choices:
        dv = DataValidation(type="list", formula1=choices)
    else:
        dv = DataValidation(type="decimal", operator="between", formula1=str(low), formula2=str(high))
    dv.showErrorMessage = True
    dv.error = "Choose a listed value." if choices else f"Enter a value from {low} to {high}."
    ws.add_data_validation(dv)
    dv.add(ref)


def highlight(ws, cells, value, bg, fg, operator="equal"):
    ws.conditional_formatting.add(cells, CellIsRule(operator=operator, formula=[value],
                                 fill=fill(bg), font=Font(color=fg, bold=True)))


def source(book, name, rows, fields, note):
    widths = [max(16, len(k)+6, max(len(str(r[k])) for r in rows)+5) for k in fields]
    ws = page(book, name, name + "   /   source table", note, widths)
    ws.freeze_panes = "B6"
    ws.print_title_rows = "1:5"
    headings(ws, 5, fields)
    for i, row in enumerate(rows, 6):
        for j, key in enumerate(fields, 1):
            x = row[key]
            fmt = "General"
            if key in ("month", "monday"):
                x = date.fromisoformat(x+"-01" if key=="month" else x)
                fmt = MONTH if key=="month" else DAY
            elif key in ("rate", "kept_share"):
                fmt = "0.00%"
            elif isinstance(x, float):
                fmt = "#,##0.00"
            elif isinstance(x, int):
                fmt = INT
            put(ws, f"{col(j)}{i}", x, fmt, CLOUD if i%2 else PAPER,
                align="left" if j == 1 or isinstance(x,str) else "right")
    ws.auto_filter.ref = f"A5:{col(len(fields))}{5+len(rows)}"
    return ws


def review(book, data):
    weeks = sorted(data["weekly"], key=lambda x: x["monday"])
    months = sorted(set(x["month"] for x in data["monthly"]))
    ws = page(book, "Review", "Weekly business review",
              "Blue cells are editable. Choose a full Monday–Sunday week and set your own goals. The calendar month below is independent.",
              [25,19,19,16,17,16,16,25])
    ws.freeze_panes = "B6"
    ws.print_area = "A1:H31"
    ws.column_dimensions["J"].hidden = True
    ws.column_dimensions["K"].hidden = True
    for i, week in enumerate(weeks, 1):
        put(ws, f"K{i}", date.fromisoformat(week["monday"]), DAY)
    for i, month in enumerate(months, 1):
        put(ws, f"J{i}", date.fromisoformat(month+"-01"), MONTH)
    book.defined_names.add(DefinedName("MonthList", attr_text=f"Review!$J$2:$J${len(months)}"))
    book.defined_names.add(DefinedName("WeekList", attr_text=f"Review!$K$2:$K${len(weeks)}"))
    put(ws, "A5", "Week starting", bg=CLOUD, bold=True, align="left")
    control(ws, "B5", date.fromisoformat(weeks[-1]["monday"]), DAY, "WeekList")
    ws.merge_cells("C5:H5")
    put(ws, "C5", "WoW compares the prior full week. Rate changes use percentage points (pp). Goals are illustrative.",
        bg=CLOUD, fg=MUTED, align="left")
    ribbon(ws, 7, "01    /    All channels     •     performance against plan")
    headings(ws, 8, ["Metric","Selected","Previous","WoW","Goal","vs goal","Status","Basis"])
    # Columns B:I in Weekly. Tuple fields specify numerator, optional denominator and direction.
    metrics = [
        ("Orders","B",None,INT,1000,False,"All dispatched"),
        ("Net sales","C",None,INR,450000,False,"Kept sales"),
        ("Kept AOV","C","G",INR,500,False,"Sales / kept"),
        ("Contribution","D",None,INR,100000,False,"CM2 after ads"),
        ("CM2 margin","D","C",RATE,.23,False,"CM2 / sales"),
        ("Paid ROAS","H","E",RATIO,3,False,"Attributed / spend"),
        ("Blended CAC","E","I",INR,160,True,"Spend / new buyer"),
        ("RTO rate","F","B",RATE,.08,True,"RTO / orders"),
        ("New buyers","I",None,INT,600,False,"First kept order"),
    ]
    keys = dict(zip("ABCDEFGHI", WEEK_FIELDS))
    for row,(name,n,d,fmt,goal,lower,basis) in enumerate(metrics,9):
        bg = CLOUD if row%2 else PAPER
        put(ws, f"A{row}", name, bg=bg, align="left", bold=True)
        values = []
        for letter, source_row, key in [("B",weeks[-1],"$B$5"),("C",weeks[-2],"$B$5-7")]:
            def lookup(column):
                return f"INDEX(Weekly!{column}:{column},MATCH({key},Weekly!A:A,0))"
            formula = lookup(n)
            val = source_row[keys[n]]
            if d:
                formula += "/" + lookup(d)
                val /= source_row[keys[d]]
            values.append(val)
            put(ws, letter+str(row), "="+formula, fmt, MINT if letter=="B" else bg,
                INK, letter=="B", cache=val)
        control(ws, f"E{row}", goal, fmt, high=1 if fmt==RATE else 1e9, low=.000001)
        now,prev = values
        for letter, base, denom in [("D","C",prev),("F","E",goal)]:
            expr = f"(B{row}-{base}{row})"
            expr += "*100" if fmt==RATE else f"/ABS({base}{row})"
            delta = (now-denom)*(100 if fmt==RATE else 1/abs(denom)) if denom else "n/a"
            put(ws, letter+str(row), f'=IFERROR({expr},"n/a")', PP if fmt==RATE else DELTA,
                bg, cache=delta)
        met = now<=goal if lower else now>=goal
        op = "<=" if lower else ">="
        put(ws, f"G{row}", f'=IF(B{row}{op}E{row},"Met","Review")', bg=bg, bold=True,
            align="center", cache="Met" if met else "Review")
        put(ws, f"H{row}", basis, bg=bg, fg=MUTED, align="left")
    highlight(ws, "G9:G17", '"Met"', MINT, TEAL)
    highlight(ws, "G9:G17", '"Review"', BLUSH, RED)
    ribbon(ws, 18, "Lower is better for CAC and RTO. CM2 deducts product cost, fees, freight and ad spend. Overheads are excluded.",
           CLOUD,MUTED,10)
    ribbon(ws, 20, "02    /    Channel review     •     calendar months")
    put(ws,"A21","Selected month",bg=CLOUD,bold=True,align="left")
    control(ws,"B21",date.fromisoformat(months[-1]+"-01"),MONTH,"MonthList")
    ws.merge_cells("C21:H21")
    put(ws,"C21","MoM compares net sales to the previous calendar month. Both selectors exclude the first period.",
        bg=CLOUD,fg=MUTED,align="left")
    headings(ws,22,["Channel","Net sales","Prior sales","MoM","CM2","Margin","ROAS","RTO rate"])
    channels = sorted(set(r["channel"] for r in data["monthly"]))
    for i,channel in enumerate(channels+["All channels"],23):
        total = channel=="All channels"
        bg = MINT if total else (CLOUD if i%2 else PAPER)
        put(ws,f"A{i}",channel,bg=bg,bold=True,align="left")
        def summed(letter, prior=False):
            when = "DATE(YEAR($B$21),MONTH($B$21)-1,1)" if prior else "$B$21"
            condition = "" if total else f",Monthly!$B:$B,$A{i}"
            return f"SUMIFS(Monthly!{letter}:{letter},Monthly!$A:$A,{when}{condition})"

        def amount(key,prior=False):
            return sum(r[key] for r in data["monthly"] if r["month"]==months[-2 if prior else -1]
                       and (total or r["channel"]==channel))
        sales, prior = amount("revenue"),amount("revenue",True)
        for j,(expr,fmt,val) in enumerate([
            (summed("H"),INR,sales),(summed("H",True),INR,prior),
            (f"B{i}/C{i}-1",DELTA,sales/prior-1),(summed("L"),INR,amount("cm2")),
            (f"E{i}/B{i}",RATE,amount("cm2")/sales),
            (summed("J")+"/"+summed("I"),RATIO,amount("attributed")/amount("spend")),
            (summed("M")+"/"+summed("C"),RATE,amount("rto")/amount("orders"))],2):
            put(ws,f"{col(j)}{i}","="+expr,fmt,bg,INK,total,cache=val)
    ribbon(ws,30,"Next    /    Open Prepaid to stress-test an offer. Filter Inventory by Urgent to review stock exposure.",CLOUD,TEAL,10)
    ribbon(ws,31,"Rebuilding the workbook resets your inputs. Save a separate copy to keep a scenario.",CLOUD,MUTED,10)


WEEK_FIELDS = "monday orders revenue cm2 spend failures kept attributed acquired".split()
MONTH_FIELDS = "month channel orders gross discounts reversals kept revenue spend attributed acquired cm2 rto on_time freight fees cogs".split()
PAY_FIELDS = "channel tier payment orders failures rate failed_freight unit_cm ticket kept_share kept_cm rto_cost kept_ticket".split()


def prepaid(book, rows):
    ws = page(book, "Prepaid", "Would a prepaid offer pay for itself?",
              "Web only   /   All 18 months   /   Edit blue cells. This is a hypothetical switch from cash on delivery (COD) to prepaid.",
              [24,16,21,15,20,15,20,17])
    ws.print_area = "A1:H32"
    for addr,label in [("A5","City tier"),("C5","COD switched"),("E5","Discount"),
                       ("G5","RTO drop¹"),("A7","Net saving / switch")]:
        put(ws,addr,label,bg=CLOUD,align="left",bold=True)
    tier, share, coupon, drop, saving = 3, .25, .05, .05, 7
    control(ws,"B5",tier,INT,'"1,2,3"')
    control(ws,"D5",share,RATE)
    control(ws,"F5",coupon,RATE)
    control(ws,"H5",drop,RATE)
    control(ws,"B7",saving,INR,high=100,low=-100)
    ws.merge_cells("C7:H7")
    put(ws,"C7","Assume ₹12 avoided COD fee less ₹5 prepaid processing per switched order. Use a negative value for a cost.",
        bg=CLOUD,fg=MUTED,align="left")
    ribbon(ws,9,"01    /    Web COD baseline     •     selected tier")
    headings(ws,10,["COD orders","RTO rate","Kept share","Kept CM¹","RTO cost","Kept AOV","Used drop","Switches"])
    base = next(r for r in rows if r["channel"]=="Web" and r["tier"]==tier and r["payment"]=="COD")
    for i,(letter,fmt) in enumerate(zip("DFJKLM",[INT,RATE,RATE,INR,INR,INR]),1):
        expr = f'=SUMIFS(Payments!{letter}:{letter},Payments!A:A,"Web",Payments!B:B,$B$5,Payments!C:C,"COD")'
        put(ws,f"{col(i)}11",expr,fmt,CLOUD,cache=base[PAY_FIELDS[ord(letter)-65]])
    used = min(base["rate"],drop)
    switches = round(base["orders"]*share)
    put(ws,"G11","=MIN(H5,B11)",RATE,CLOUD,cache=used)
    put(ws,"H11","=ROUND(A11*D5,0)",INT,CLOUD,cache=switches)
    ribbon(ws,12,"¹ RTO drop is absolute. Enter 5% for a fall from 19% to 14%. Kept CM is average contribution per kept order before advertising.",
           CLOUD,MUTED,10)
    headings(ws,13,["Fewer RTOs","Recovered","Fee savings","Offer cost","Δ per switch","Break-even²","Decision","Total Δ CM"])
    gain = base["kept_cm"] + base["rto_cost"]
    ticket, kept = base["kept_ticket"],base["kept_share"]
    per = saving+used*gain-coupon*(kept+used)*ticket
    outputs = [
        ("=G11*H11","#,##0.0",used*switches),
        ("=A14*(D11+E11)",INR,used*switches*gain),
        ("=B7*H11",INR,saving*switches),
        ("=(C11+G11)*F11*F5*H11",INR,(kept+used)*ticket*coupon*switches),
        ("=B7+G11*(D11+E11)-(C11+G11)*F11*F5",'"₹"0.00',per),
        ("=(B7+G11*(D11+E11))/((C11+G11)*F11)",RATE,(saving+used*gain)/((kept+used)*ticket)),
        ('=IF(H14>0,"Pilot",IF(H14<0,"Rework","Neutral"))',"General",
         "Pilot" if per>0 else "Rework" if per<0 else "Neutral"),
        ("=B14+C14-D14",INR,per*switches),
    ]
    for i,(expr,fmt,x) in enumerate(outputs,1):
        put(ws,f"{col(i)}14",expr,fmt,MINT,INK,True,cache=x)
    ribbon(ws,15,"² Break-even is the maximum affordable discount per switch at the assumed RTO change. A negative value means even a free switch loses money.",
           CLOUD,MUTED,10)
    ribbon(ws,17,"02    /    Change in contribution (₹)     •     rows vary RTO reduction, columns vary the discount")
    put(ws,"A18","RTO drop ↓   /   offer →",bg=CLOUD,align="left",bold=True)
    for i,p in enumerate([0,.01,.02,.03,.04,.05,.07],2):
        c = col(i)
        put(ws,f"{c}18",p,RATE,CLOUD,TEAL,True)
        for j,d in enumerate([0,.02,.04,.05,.06,.08,.10,.15],19):
            if i==2:
                put(ws,f"A{j}",d,RATE,CLOUD,TEAL,True,align="left")
            r = f"MIN($A{j},$B$11)"
            formula = f"=$H$11*($B$7+{r}*($D$11+$E$11)-($C$11+{r})*$F$11*{c}$18)"
            actual = min(d,base["rate"])
            delta = switches*(saving+actual*gain-(kept+actual)*ticket*p)
            put(ws,f"{c}{j}",formula,INR,cache=delta)
    for region in ["B19:H26","H14"]:
        highlight(ws,region,"0",MINT,TEAL,"greaterThan")
        highlight(ws,region,"0",BLUSH,RED,"lessThan")
    for i,text in enumerate([
        "Mechanism    /    Each avoided return to origin becomes a kept order. Recover the failed shipment cost and add the average kept contribution.",
        "Limits    /    The RTO drop is capped at baseline. Refunds, order volume, ad spend, product mix and commission amounts stay fixed.",
        "Targeting    /    Only switched buyers receive the offer on kept orders. Discounting existing prepaid buyers would erode this estimate.",
        "Test    /    Randomize eligible checkouts and compare contribution per eligible checkout after returns settle. Monitor conversion and refund rates.",
        "Interpretation    /    Green indicates a positive modeled change. Differences between existing payment groups do not prove a causal effect.",
    ],28):
        ribbon(ws,i,text,CLOUD if i%2==0 else PAPER,MUTED,10)


def save_with_previews(book,path):
    """openpyxl leaves formulas unevaluated. Seed preview values, retaining Excel recalculation."""
    stream = BytesIO()
    book.save(stream)
    namespace = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    ET.register_namespace("", namespace)
    cells = {f"xl/worksheets/sheet{i}.xml": ws.initial for i,ws in enumerate(book,1) if ws.initial}
    with ZipFile(stream) as src, ZipFile(path,"w") as dest:
        for entry in src.infolist():
            payload = src.read(entry)
            if entry.filename in cells:
                values = cells[entry.filename]
                root = ET.fromstring(payload)
                for cell in root.iter("{"+namespace+"}c"):
                    ref = cell.get("r")
                    if ref in values:
                        value = values[ref]
                        cell.set("t", "str" if isinstance(value,str) else "n")
                        cell.find("{"+namespace+"}v").text = str(value)
                payload = ET.tostring(root,encoding="utf-8")
            dest.writestr(entry,payload)


def write_excel(path,data):
    book = Workbook()
    book.remove(book.active)
    book.properties.creator = "BloomLedger"
    book.properties.title = "Weekly business review and prepaid scenarios"
    review(book,data)
    prepaid(book,data["payments"])
    source(book,"Weekly",data["weekly"],WEEK_FIELDS,
           "Full Monday–Sunday weeks only. Failures are returns to origin. Attributed sales exclude organic orders.")
    source(book,"Monthly",data["monthly"],MONTH_FIELDS,
           "One row per calendar month and channel. Gross less discounts and reversals gives net revenue.")
    source(book,"Payments",data["payments"],PAY_FIELDS,
           "Full history by channel, city tier and payment method. CM is contribution before advertising. Rate is the RTO share.")
    inv = source(book,"Inventory",data["inventory"],list(data["inventory"][0]),
                 "June 2026 close. Lead and cover are in days. Forecast is 30-day unit demand. Urgent means cover falls short of lead time.")
    for text,bg,fg in [("Urgent",BLUSH,RED),("Watch","FFF1CF","936017"),("OK",MINT,TEAL)]:
        highlight(inv,f"I6:I{5+len(data['inventory'])}",f'"{text}"',bg,fg)
    save_with_previews(book,path)
