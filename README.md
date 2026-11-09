# rallybook
Tennis Statistics Website

เว็บไซต์: https://rallybook-wta-th.primebead25.chatgpt.site

Repository นี้เก็บโค้ดและข้อมูลของ Rallybook จาก Sites ณ วันที่ 9 พฤศจิกายน 2026
อ้างอิง source commit: `a27b47bea00ec1305897742f99086f2746fab56f`

## โครงสร้าง

- `dist/` — เว็บไซต์ HTML, CSS, JavaScript และข้อมูล พร้อมให้บริการแบบ static
- `scripts/` — สคริปต์อัปเดตและตรวจสอบข้อมูลเทนนิส
- `.openai/hosting.json` — การตั้งค่าเว็บไซต์เดิมบน Sites

## เปิดเว็บในเครื่อง

ใช้ Python 3 จากโฟลเดอร์ repository:

```sh
python3 -m http.server 8000 --directory dist
```

จากนั้นเปิด http://localhost:8000

## การอัปเดต

สามารถแก้ไขและเก็บเวอร์ชันโค้ดผ่าน GitHub ได้ เว็บจริงยังเผยแพร่ผ่าน Sites
การ push เข้า repository นี้ยังไม่ทำให้เว็บจริงอัปเดตอัตโนมัติ
เมื่อต้องการเผยแพร่ ให้ใช้ขั้นตอนเผยแพร่ Sites กับ project เดิมใน `.openai/hosting.json`
และซิงก์การแก้ไขระหว่าง GitHub กับ source repository ของ Sites ก่อนเผยแพร่
