# Sport Research V2 — Full Online Integration

## สิ่งที่ออนไลน์แล้วและสิ่งที่ต้องแยกกัน
- Public Worker: rallybook-sports — หน้า Research 53 หัวข้อและคลังสถิติสาธารณะ อ่านอย่างเดียว
- Private Worker: rallybook-research-workspace — ฐาน D1 แยกสำหรับรายงาน การทดลอง และ identity mapping; ไม่ใช่ระบบบัญชีหลายผู้ใช้
- Private R2: backup แยกจาก D1 และแยกจากข้อมูลการเงิน
- ห้ามส่งข้อมูลการเงิน/โครงการ รหัสผ่าน หรือ API token ลง dist, GitHub หรือ public Worker

## ขั้นตอน A: เตรียม D1
1. Cloudflare Dashboard > Storage & databases > D1 SQL database > Create database
2. ตั้งชื่อ rallybook-research-workspace สร้างฐานใหม่เท่านั้น ไม่ใช้ฐานการเงิน
3. คัดลอก Database ID ไปใช้ในไฟล์ wrangler.toml ที่สร้างจาก research-api/wrangler.example.toml ในเครื่องผู้ดูแล (ไม่ commit)
4. ใช้สิทธิ์ D1 เฉพาะบัญชีที่จำเป็นสำหรับ migration; ไม่ขยายสิทธิ์ token ของ public Worker โดยไม่จำเป็น
5. จากโฟลเดอร์ research-api ใช้ Node 22+ และรัน node --test *.test.mjs ก่อนติดตั้ง; การทดสอบนี้ไม่ใช่ D1 จริง
6. ตรวจสอบฐานเป้าหมายก่อนใช้ npx wrangler d1 execute rallybook-research-workspace --remote --file=schema.sql --config wrangler.toml

## ขั้นตอน B: ป้องกันและเปิด private Worker
- ใช้เส้นทาง HTTPS ที่ป้องกันด้วย access control และ rate limiting ก่อนเปิด API; ตรวจสอบ Cloudflare Access และเส้นทางจริงกับบัญชีผู้ดูแล
- สร้าง RESEARCH_API_TOKEN แบบสุ่มอย่างน้อย 32 bytes และบันทึกเป็น Worker secret ของ private Worker เท่านั้น (ไม่ใช่ CLOUDFLARE_API_TOKEN)
- ใช้ชื่อและ binding ตาม template; RESEARCH_API_ENABLED และ RESEARCH_CONSOLE_ENABLED ค่าเริ่มต้น 0
- หลังยืนยัน access control และทดสอบ D1 staging แล้วจึงเปิดเฉพาะ feature flags ที่ผ่านการทดสอบ
- ตรวจสอบ anonymous ถูกปฏิเสธ, read/write ที่ได้รับอนุญาต, revision conflict 409, ประวัติและ restore, ไม่เผยแพร่ข้อมูลส่วนตัว
- การโอนงานข้ามอุปกรณ์ปัจจุบันเป็น manual JSON export/import จากหัวข้อ 39 ผ่าน private console ไม่ใช่ automatic sync

## ขั้นตอน C: สำรองข้อมูล
- สร้าง R2 bucket ส่วนตัวเฉพาะ research แยกจากฐานและข้อมูลการเงิน; ตรวจสอบโควตาและค่าใช้จ่ายก่อนเปิด
- ทดสอบ backup, hash verification, restore, integrity และ retention ตาม research-api/README.md
- เปิด cron และ feature flags ทีละส่วนหลังทดสอบ staging สำเร็จ ไม่ใช้ public Worker deployment เป็นหลักฐานว่า private backup เปิดแล้ว

## เกณฑ์รับมอบ
- GitHub readiness: static check 53 headings, unique HTML IDs, JavaScript syntax, dependencies, native API test suite
- Public deployment: readback ของ 3 หน้า Research และ dependencies เทียบ byte hash จริง
- Browser: ทดสอบทั้ง 53 modules ด้วยข้อมูลจริงของ 5 กีฬา; static check ไม่ใช่ browser test
- Private deployment: ทดสอบ access control, D1 migration, API, revisions, backup/restore, quota และ log โดยไม่บันทึก token
- เปิดใช้จริงเมื่อหลักฐานของแต่ละขั้นผ่านเท่านั้น
