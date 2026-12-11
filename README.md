# Rallybook Private Account Database — Standalone Offline V1.10.0 (experimental)

แยกเฉพาะ Private Account Database จาก V1.9.6 (source commit d2f68f8f617c5b52dad04ecf00b573138c023454). ไม่มี dependency กับ Rallybook Sports, Personal Finance, Project Finance, Betting Studio, Timeline หรือ Login กลาง ข้อมูลจริงไม่เก็บบน GitHub

## ใช้งาน Windows แบบ Offline
1. ติดตั้ง Node.js 22 LTS จาก nodejs.org ครั้งแรก (ถ้าติดตั้งแล้วไม่ต้องติดตั้งใหม่)
2. ดาวน์โหลด ZIP ของ **branch standalone-private-account-database** แล้ว Extract All ลงโฟลเดอร์ส่วนตัว อย่าเก็บไฟล์ข้อมูล/Backup ใน Git repository
3. ถ้าเคยใช้คลังเดิม สำรองไฟล์ JSON เข้ารหัสก่อนเปลี่ยนรุ่น และปิด server เดิมบน port 8767
4. ดับเบิลคลิก `START_WINDOWS.bat` (หรือเปิด terminal ในโฟลเดอร์นี้แล้วรัน `npm start`). เปิดเบราว์เซอร์ที่ http://127.0.0.1:8767/login
5. นำ temporary access code จาก Terminal ไปกรอกที่หน้า login จากนั้นกรอก Master Password แยกต่างหาก ห้ามแชร์ทั้งสองรหัส
6. เมื่อทำงานเสร็จ ดาวน์โหลด Backup JSON จากปุ่ม Backup บันทึกในโฟลเดอร์ส่วนตัวนอก repository ตรวจสอบไฟล์ใน Backup Center และล็อกคลัง ปิด Terminal เพื่อหยุด server

เมื่อดาวน์โหลด source และติดตั้ง Node แล้ว ไม่ต้องใช้ internet, npm install, API key หรือฐานข้อมูลอื่นในการเปิดใช้งาน ไม่เปิด port ให้ LAN/Internet

## ที่เก็บข้อมูล
- เข้ารหัส AES-256-GCM, PBKDF2 และเก็บใน localStorage ของ browser profile เดิม (origin http://127.0.0.1:8767) ไม่ใช่ SQLite และไม่เขียนไฟล์ข้อมูลอัตโนมัติลงโฟลเดอร์ source
- Backup / Restore เป็นไฟล์ JSON เข้ารหัสที่ผู้ใช้เลือกบันทึกเอง ไม่เก็บ Master Password ใน GitHub หากลืมรหัสหลักจะกู้ข้อมูลไม่ได้
- ใช้ origin และ storage key เดิมเพื่อเปิดคลัง V1.9.x ที่อยู่ในเครื่องเดิมได้; สำรองก่อนอัปเกรด รุ่นเก่าอาจอ่าน schema ใหม่ไม่ได้ การย้ายเครื่องหรือ browser profile ให้ใช้ Backup/Restore
- Internal finance ledger, account/website/personal relationships, local balance plans, verification, layouts, recent records, import/export CSV และ dashboard เดิมยังอยู่
- ลบทางลัดไป module อื่นและปิด Central Finance Exchange UI/handlers; ข้อมูล schema เดิมและฟังก์ชัน pure logic เก็บไว้เพื่อให้สำรองและ restore รุ่นเก่าได้ Local balance plan และ reconciliation เป็นไฟล์ที่ผู้ใช้จัดการเอง ไม่มีการเชื่อมต่อภายนอก
- ไม่ใช่ password manager: ไม่เก็บรหัสผ่านเว็บไซต์จริง PIN, OTP, private key, seed phrase หรือ API secret; ใช้ reference ไปยัง password manager ที่ดูแลเอง

## Tests
`npm test` (Node logic, WebCrypto, local HTTP, isolation; ไม่ต้อง install dependency)
Browser UAT อยู่ใน scripts/test-private-vault-browser.cjs; Playwright จำเป็นเฉพาะตอนทดสอบ ไม่ใช่ตอนใช้งาน
CI ใช้ synthetic data เท่านั้น ไม่มี deployment

## Release gates
ยังเป็นรุ่นทดลอง ใช้ข้อมูลจำลองก่อน: ทดสอบ full backup/restore, concurrency, legacy migration, local server browser UAT, mobile และ independent security review. ไม่รับรองว่าเหมาะกับข้อมูลจริงจนกว่าจะผ่านการทดสอบทั้งหมด. เครื่องและ browser ต้องเชื่อถือได้.
