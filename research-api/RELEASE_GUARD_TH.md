# Research V2 — Release Guard
ระบบตรวจสอบก่อนเผยแพร่ (อ่านอย่างเดียว)

## การใช้งาน
หลัง Merge เข้า main ให้เปิด Actions > Research release guard (read only) > Run workflow เลือก main และเว้น candidate_version ว่างในรอบแรก ระบบจะอ่านการตั้งค่าปัจจุบันด้วย GitHub Secrets และ Variable ที่มีอยู่ ไม่ต้องสร้าง Research API Token เพิ่ม
หากมี Worker Version ใหม่ที่อัปโหลดไว้แต่ยังไม่ได้ Deploy สามารถใส่ UUID ใน candidate_version เพื่อตรวจว่าชื่อและชนิด Binding, ค่าตัวแปรที่ไม่ใช่ Secret และ Runtime ตรงกับ Version ปัจจุบันหรือไม่
PASS เป็นผลตรวจแบบอ่านอย่างเดียว ไม่ใช่การอนุมัติ Deploy และไม่ยืนยันค่าจริงของ Secret หรือสิทธิ์ของทุกบัญชี

## ขอบเขต
- ตรวจ D1, R2, API/Console/Backup/Integrity flags, Secret type, Production ON, Preview OFF
- ตรวจ Cron ให้ตรงสองรายการของเฟสปัจจุบัน: 15 20 * * * และ 45 20 * * * (03:15 และ 03:45 เวลาไทย)
- ตรวจ Access redirect ทั้งหน้า Console และ API โดยไม่ส่ง Cookie หรือ Token ไปยังหน้าเว็บ
- ตรวจ Active Version ซ้ำและการเปลี่ยน Route/Cron ระหว่างตรวจ
- ไม่พิมพ์ค่าตัวแปร, Secret, API response หรือ Access redirect URL ใน Log
- ไม่เขียน D1/R2, ไม่อัปโหลด Version, ไม่ Deploy, ไม่เปลี่ยน Access policy หรือ Cron
- กรณีเพิ่ม Identity cron ในอนาคต ต้องปรับรายการที่คาดไว้ด้วยการ review แยกต่างหาก
- การตรวจ redirect ไม่ยืนยันความถูกต้องของนโยบายสมาชิกหรือ Public Access ของ R2 ทั้งหมด ต้องตรวจบน Dashboard เพิ่มเติม
- Cloudflare API อาจต้องการสิทธิ์อ่านเพิ่มเติม หากอ่านไม่ได้ให้หยุดและตรวจสอบสิทธิ์โดยไม่ขยายเกินจำเป็น

## ขั้นตอนเผยแพร่ในอนาคต
1. ตรวจ baseline ด้วย workflow นี้
2. เตรียม candidate ที่รักษา configuration และ secrets (ต้องมี workflow แยกและผ่านการทดสอบ)
3. ตรวจ candidate และตรวจ Access policy/Private R2 ด้วยตนเอง
4. อนุมัติ Deploy แยกต่างหาก แล้วทดสอบ Cloud Load และ Backup History ใหม่
5. เก็บ Active Version เดิมไว้สำหรับพิจารณา rollback หากจำเป็น; rollback code ไม่ได้ย้อนข้อมูล D1/R2

**ห้ามใช้ restricted deployment แบบ disabled template สำหรับการอัปเดต production ที่เปิดใช้งานอยู่** เพราะจะปิด endpoint และอาจเขียนทับ binding/trigger configuration
เอกสาร: https://developers.cloudflare.com/workers/versions-and-deployments/ และ https://developers.cloudflare.com/workers/wrangler/configuration/
