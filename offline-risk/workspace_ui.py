"""Render an independent navigation shell on loopback only."""
import re
MP="capital-multi-portfolio.html"
FX="capital-multi-currency.html"
LEDGER="capital-ledger.html"
RISK="risk-improvement.html"
HOME="dashboard.html"
NAV=[
 ("ภาพรวม","Dashboard",[(HOME,"ภาพรวมการเงิน"),(MP+"#masterDashboard","สรุปบัญชี"),("rallybook-systems.html","สารบัญเครื่องมือ")]),
 ("เงินทุน","Capital",[(LEDGER+"#setup","ตั้งแผนเงินทุน"),(LEDGER+"#allocation","จัดสรรทุน"),(LEDGER+"#reservePlans","เงินสำรอง"),("master-capital-growth.html","การเติบโตของทุน")]),
 ("บัญชี","Accounts",[(MP+"#accounts","ทะเบียนบัญชี"),(MP+"#statements","กระทบยอด"),(FX+"#accounts","สกุลเงินต่างประเทศ"),(FX+"#rates","อัตราแลกเปลี่ยน"),(MP+"#netWorth","สินทรัพย์สุทธิ")]),
 ("ธุรกรรม","Transactions",[(MP+"#transactions","ฝาก ถอน โอน"),(FX+"#transactions","รายการต่างสกุล"),(LEDGER+"#ledger","สมุดเงินทุน"),(MP+"#history","ประวัติยอดเงิน")]),
 ("งบประมาณ","Budget",[(MP+"#categories","หมวดหมู่"),(MP+"#categoryBudgets","งบรายหมวด"),(MP+"#dailyBudget","รายวันและสัปดาห์"),(MP+"#monthlyPlans","แผนรายเดือน"),(MP+"#annualBudget","สรุปรายปี")]),
 ("วางแผน","Planning",[(MP+"#financialGoals","เป้าหมายการเงิน"),(MP+"#cashflowForecast","คาดการณ์เงินสด"),(MP+"#debtPlan","แผนชำระหนี้"),("capital-goal-protection.html","ปกป้องเป้าหมาย"),("financial-monte-carlo.html","จำลอง Monte Carlo")]),
 ("ความเสี่ยง","Risk",[(HOME+"#rbGuard","ทดสอบขีดจำกัด"),(RISK+"#register","ทะเบียนความเสี่ยง"),(RISK+"#heatmap","แผนที่ความเสี่ยง"),(LEDGER+"#financialIncidents","เหตุการณ์และผลกระทบ"),(LEDGER+"#capitalRecovery","แผนฟื้นฟู"),("bankroll-risk-studio.html","สถานการณ์ขาดทุน"),("deep-sports-risk.html","มาตรการป้องกัน 5 กีฬา")]),
 ("หลักฐาน","Evidence",[("sports-research-evidence.html","หลักฐานการวิจัย"),("historical-data-quality.html","ตรวจข้อมูลย้อนหลัง"),(RISK+"#effectiveness","ติดตามการแก้ไข")]),
 ("รายงาน","Reports",[(MP+"#financialMasterReport","รายงานการเงิน"),(MP+"#forecastReview","คาดการณ์เทียบจริง"),(LEDGER+"#actual","แผนเทียบผลจริง"),(MP+"#healthTrend","แนวโน้มการเงิน"),(FX+"#currencyHistory","ประวัติอัตราแลกเปลี่ยน")]),
 ("ตั้งค่าและสำรอง","Settings",[(HOME+"#rbBackupPanel","สำรองและประวัติ"),(MP+"#rbImport","นำเข้าธุรกรรม CSV"),(MP+"#rbStorage","ข้อมูลบัญชี THB"),(FX+"#rbStorage","บัญชีหลายสกุล"),(LEDGER+"#rbStorage","สมุดเงินทุน"),(RISK+"#rbStorage","ความเสี่ยง")])
]
EXTRA={MP:['persist','csv'],FX:['persist'],LEDGER:['persist'],RISK:['persist'],HOME:['guard']}



def sidebar(suite):
    back = '<a id="rbBack" href="http://127.0.0.1:8764/" target="_blank" rel="noopener noreferrer">← Rallybook Suite</a>' if suite else ''
    groups=[]
    for i,(label,english,items) in enumerate(NAV,1):
        links=''.join(f'<a href="{url}">{text}</a>' for url,text in items)
        groups.append(f'<details><summary><i>{i:02}</i>{label}<small>{english}</small></summary>{links}</details>')
    return f"""<a href="#rbPage" class="rbSkip">ข้ามไปยังเนื้อหา</a>
    <aside id="rbSidebar" aria-label="เมนูหลัก">
    <a class="rbBrand" href="{HOME}"><b>R</b><span>Rallybook<small>Financial &amp; Risk Studio</small></span></a>
    <input type="search" id="rbFind" placeholder="ค้นหาเมนู" aria-label="ค้นหาเมนู" autocomplete="off">
    <div id="rbLinks">{''.join(groups)}</div>
    <div class="rbBottom">{back}<span>V6.5　·　ออฟไลน์</span></div></aside>"""


def dashboard():
    return """<main class="rbDash">
    <div class="rbHero"><div><h1>ภาพรวมการเงิน</h1>
    <p>เฉพาะบัญชีเงินบาทที่บันทึกจริง แยกบัญชีจำลองและสกุลเงินอื่น</p></div>
    <a class="rbPrimary" href="capital-multi-portfolio.html#transactions">+ บันทึกรายการ</a></div>
    <div id="rbKpi"><article>ยอดคงเหลือ (บาท)<b id="rbTotal">—</b></article>
    <article>เงินเข้าทั้งหมด<b id="rbIn">—</b></article><article>เงินออกและค่าธรรมเนียม<b id="rbOut">—</b></article>
    <article>โอนภายใน<b id="rbTransfer">—</b></article></div>
    <p id="rbInfo" role="status">กำลังอ่านยอดจากเครื่องนี้</p>
    <div class="rbJump"><a href="capital-multi-portfolio.html#accounts">ทะเบียนบัญชี</a>
    <a href="capital-multi-portfolio.html#monthlyPlans">งบและแผน</a>
    <a href="capital-multi-portfolio.html#financialMasterReport">รายงานการเงิน</a>
    <a href="risk-improvement.html#register">ทะเบียนความเสี่ยง</a></div>
    <section id="rbGuard"></section>
    <section id="rbBackupPanel"><h2>สำรองข้อมูลและตรวจประวัติ</h2>
    <p>ฐานข้อมูลและไฟล์สำรองไม่มีการเข้ารหัส เก็บในพื้นที่ส่วนตัวและใช้ชื่อเรียกแทนเลขบัญชี
    เลือกทะเบียนจากเมนูตั้งค่าเพื่อดูตัวอย่าง JSON ก่อนกู้คืน หรือย้อนกลับหนึ่งครั้งจากฉบับก่อนหน้า</p>
    <a class="rbPrimary" href="/local/backup" download>สำรอง SQLite ทั้ง 4 ทะเบียน</a>
    <h3>ประวัติการบันทึกล่าสุด</h3><div id="rbAudit"></div></section></main>"""


def directory():
    return '<main class="rbDash"><h1>สารบัญเครื่องมือ</h1><p>เลือกหัวข้อเพื่อเปิดข้อมูลหรือกรอกด้วยตนเอง</p><div class="rbCatalog">'+''.join(
        '<section><h2>'+label+'</h2>'+''.join(f'<a href="{url}">{text}</a>' for url,text in links)+'</section>'
        for label,_,links in NAV)+'</div></main>'


def offline_links(body):
    # Retain source citations as plain text. Offline pages cannot open a
    # remote feed or jump to a site outside the distributed module.
    def local_link(m):
        url=m[1]
        if url.startswith(("http:", "https:", "//")):
            return '<span class="rbCitation">'+m[2]+'</span>'
        if url.split("#")[0] in ("daily-overview.html","index.html","sports.html"):
            return ""
        return m[0]
    return re.sub(r'<a\b[^>]*\bhref="([^"]+)"[^>]*>(.*?)</a>',local_link,body,flags=re.S|re.I)


def render(name, html, suite=False):
    tools=EXTRA.get(name,[])
    if name in (HOME,"rallybook-systems.html"):
        title="Financial Management &amp; Risk Studio V6.5" if name==HOME else "สารบัญเครื่องมือ"
        head=f'<!doctype html><html lang="th"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title>'
        body=dashboard() if name==HOME else directory()
    else:
        head,body=html.split("</head><body>",1)
        body=body.rsplit("</body>",1)[0]
        body=offline_links(body)
        body=re.sub(r'ข้อมูล(?:ที่กรอก)?อยู่ในหน่วยความจำ(?:ของหน้าเท่านั้น เปิดใหม่จะหาย ต้องสำรอง JSON เอง|ของหน้า ไม่จัดเก็บอัตโนมัติ เปิดหน้าใหม่ข้อมูลหาย|เท่านั้น ไม่ส่งไปเซิร์ฟเวอร์|ของหน้านี้ ไม่ส่งไปยังเซิร์ฟเวอร์ ไม่บันทึกอัตโนมัติ)',"ทะเบียนบันทึกในเครื่องเท่านั้น",body) if "persist" in tools else body
        body=body.replace("ไม่ใช่ระบบแจ้งเตือนอัตโนมัติหรือฐานข้อมูลถาวร","ไม่มีการส่งแจ้งเตือนอัตโนมัติ")
    css=''.join(f'<link rel="stylesheet" href="/{x}.css">' for x in ["studio",*tools])
    js=''.join(f'<script src="/{x}.js" defer></script>' for x in [*tools,"studio"])
    storage='<div id="rbStorage"></div>' if 'persist' in tools else ''
    if name==MP:
        storage+='<div id="rbImport"></div>'
    mode="บันทึกในเครื่อง" if storage else ("วิเคราะห์ชั่วคราว" if name not in (HOME,"rallybook-systems.html") else "ออฟไลน์")
    return f"""{head}{css}</head><body>{sidebar(suite)}
    <div id="rbPage" tabindex="-1"><div id="rbTop"><button type="button" id="rbMenu" aria-controls="rbSidebar" aria-expanded="false">☰ เมนู</button>
    <span id="rbCrumb">Financial Management &amp; Risk Studio</span><strong>{mode}</strong></div>
    {storage}<div id="rbContent">{body}</div></div>{js}</body></html>"""
