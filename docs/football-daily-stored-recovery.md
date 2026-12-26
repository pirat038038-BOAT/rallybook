# Football Daily: missing-only recovery from retained evidence

The three day-case is based on the committed Bangkok-date boards and archive,
not new provider requests. Do not interpret these counts as worldwide
fixture completeness or new market-price observations.

| Bangkok date | Fixtures | Team sides with new W/D/L form | Added DC / handicap / total quotes | Added gender / round |
| --- | ---: | ---: | ---: | ---: |
| 2026-12-17 | 329 | 264 | 0 / 0 / 0 | 18 / 10 |
| 2026-12-18 | 52 | 2 | 0 / 0 / 0 | 36 / 15 |
| 2026-12-19 | 173 | 0 | 99 / 32 / 99 | 74 / 3 |

`recover-football-daily-columns.py` reads only committed JSON gzip snapshots.
Run without `--write` to preview the count. For W/D/L it matches only exact
native provider, team identifier, name and gender scope against validated
archived completed results. Old kickoffs are strictly before the fixture day.
At most the newest ten distinct results within 120 days are displayed as
prior form, not league-season standings. Existing verified cells are kept.
Round/competition aliases apply only with matching native identity.
Prices use the existing archive bridges, import missing cells only, retain
source times, and do not populate a market if no validated records exist.
The audit separates saved from stage-verified recent A/X/B odds.

## Football Daily วันนี้และอีก 7 วันตามเวลาไทย

ตารางยังใช้ 25 คอลัมน์เดิมของ `dist/sports-daily.js` วันที่ยึดตามเวลาเริ่มแข่งใน `Asia/Bangkok` รอบรายชั่วโมงยังให้ความสำคัญกับวันนี้และพรุ่งนี้ จากนั้นหมุนเวียนตรวจโปรแกรมล่วงหน้าด้วยคำขอ ESPN ที่มีอยู่เดิม วันที่ 2–7 จึงอาจมีเวลาตรวจต่างกัน ถ้ามีคู่เตะหลังเที่ยงคืนไทยในหน้าวันก่อนหน้า ต้องตรวจรหัสการแข่งขันและเวลาเตะที่ ESPN ส่งกลับก่อนนำมาใช้

* `hourly-sport-recovery.py` รับวันล่วงหน้าที่มีหลักฐานจากรอบนั้น รวมถึงวันไกลที่ตัวเก็บข้อมูลเดิมเลือกเป็นครั้งคราว เก็บข้อมูลเดิมเมื่อแหล่งล้มเหลว และแยกเวลาพยายามดึงจากเวลาที่พบข้อมูลจริง
* `enrich-football-week.py` ทำงานในขั้นตอนอัปเดตราคาที่อ่านข้อมูลหลังเก็บโปรแกรม ใช้ตารางคะแนน ESPN และคลังเดิมเพื่อเติมอันดับและสถิติของทั้งสองฝั่งเมื่อจับคู่ทีม ลีก ฤดูกาล และเวลาตรวจได้ สถิติก่อนแข่งแยกจากสถิติฤดูกาล ผลครึ่งเวลาต้องตรงกับผลรวมที่ยืนยันแล้ว
* ใช้ LiveScore เฉพาะเลขนัดในลีกที่ตรวจสอบแล้ว ต้องตรงทั้งประเทศ ลีก ทีมเหย้าและเยือนตามลำดับ เวลาเตะ และสถานะ เก็บหลักฐานใน `fieldEvidence.round` ข้อมูลนี้ไม่ใช้สร้างคู่ ราคา หรือผลแข่งขัน
* แต่ละรอบขอข้อมูลส่วนเพิ่มสูงสุด 12 ตารางลีกและ 8 หน้ารายวันจากแหล่งสาธารณะ เริ่มคำขอตารางภายใน 45 วินาทีและคำขอรอบแข่งขันภายใน 60 วินาที ใช้แคชและช่วงพักของตัวดึงข้อมูลเดิม ไม่ต้องใช้กุญแจใหม่
* `project-priority-daily-odds.py` ตรวจราคาที่เก็บไว้ถึงวันที่ 7 สำหรับฟุตบอล กีฬาอื่นยังใช้วันนี้กับพรุ่งนี้ ราคาเก่าคงเวลาต้นทางและต้องแยกจากราคาที่เพิ่งตรวจ
* `football-daily-90-demand.py` แสดงจำนวนที่มีและยังขาดในแต่ละวัน ไม่ถือว่าช่องที่ยังไม่ถึงเวลาใช้งานหรือ AI ที่ยังไม่ได้วัดผ่านเกณฑ์

### ตรวจสอบในเครื่อง

ใช้ Python 3.11 ขึ้นไปที่โฟลเดอร์หลักของโครงการ และติดตั้ง lxml เมื่อต้องการดึงจากภายนอก

```sh
python3 scripts/check-hourly-sport-recovery.py
python3 scripts/check-football-week-standings.py
python3 scripts/check-football-week-rounds.py
python3 scripts/check-enrich-football-week.py
python3 scripts/project-priority-daily-odds.py --self-test
python3 scripts/enrich-football-week.py
python3 scripts/enrich-football-week.py --fetch
python3 scripts/project-priority-daily-odds.py --dry-run
python3 scripts/football-daily-90-demand.py
```

หากต้องการบันทึกลงสำเนาโปรเจกต์ให้ใช้ `python3 scripts/enrich-football-week.py --fetch --write` ร่วมกับ `python3 scripts/project-priority-daily-odds.py` คำสั่งหลังประมวลผลราคาให้กีฬาที่รองรับทั้งหมดตามช่วงวันของแต่ละกีฬา การทดสอบที่ใช้ `--fetch` อาจบันทึกแคชและช่วงพักเมื่อผู้ให้บริการจำกัดจำนวนคำขอ

รายงาน `gains` นับค่าที่เพิ่มในข้อมูลหลักของแต่ละวัน แยกจำนวนครั้งที่ใช้สถิติย้อนหลังไว้ใน `form` ส่วนการแสดงผลบนหน้าเว็บอาจมีข้อมูลเสริมจากแหล่งอื่น ตัวเลขจึงอาจต่างกัน

### การตรวจข้อมูลฟุตบอลรายวันเพิ่มเติม

- หน้า Daily คง 25 คอลัมน์เดิมและแสดงจำนวนรายการตามรหัสต้นทาง วันที่ยังไม่ได้เลือกแสดงจำนวนในตารางหลัก ส่วนวันที่เปิดดูรวมรายการเสริมที่โหลดได้
- คู่ที่เลยเวลาเริ่มแล้วแต่ไม่มีสถานะใหม่ และผลสดที่ไม่ได้ตรวจภายในหนึ่งชั่วโมง อยู่ในตัวกรอง **รอยืนยันผล** เก็บสกอร์ล่าสุดไว้พร้อมคำกำกับ ระบบไม่คาดเดาผลจบจากเวลาที่ผ่านไป
- หากลีก ประเทศ เวลาเริ่ม และชื่อทีมทั้งสองตามลำดับตรงกันตามกติกาที่ตรวจไว้ ระบบจะแสดงลิงก์เปรียบเทียบระหว่างสองแหล่งในช่องสถานะ ยังแยกรหัส ผล และราคาออกจากกัน
- การเติมอันดับจาก ESPN ใช้ตารางเฉพาะลีก ฤดูกาล และทีมที่ตรวจสอบตัวตนได้ ข้ามกรณีที่มีหลายตัวเลือก การเติมเลขนัดจาก LiveScore ตรวจคู่แข่ง เวลา และรหัสทีมเมื่อชื่อสะกดต่างกัน
- `python3 scripts/football-week-overlay.py` แสดงจำนวนช่องที่เติมได้จากไฟล์เสริม MoviOdds โดยไม่เรียก API และไม่แก้ไขไฟล์ ใช้ `--write` เพื่อบันทึกประเทศและประเภทเมื่อชื่อรายการตรงกับรายการที่ตรวจไว้ ระบุทีมหญิงเฉพาะเมื่อชื่อรายการและทั้งสองทีมมีหลักฐานตรงกัน
- รอบเก็บข้อมูลปกติตรวจผลย้อนได้อีกสองวันตามเวลาไทย โดยใช้ผลจบที่ได้รับใหม่จากแหล่งเดิม รหัส เวลา และทีมต้องตรงกันทั้งในตารางรายวันและประวัติ ไม่ใช้ผลจากชื่อทีมคล้ายกันแทน
- ตรวจการทำงานด้วย `python3 scripts/check-football-week-overlay.py`, `node scripts/check-football-week-view.cjs` และชุดทดสอบข้างต้น

## อันดับและผลงานรายวันของทั้งสองทีม

งาน `hourly-tennis-data.yml` ตั้งเวลาไว้ที่นาที 17 ของทุกชั่วโมง รอบเก็บข้อมูลจะเรียก `football-week-team-records.py --fetch --write` หลังรวมตารางหลักกับรายการเสริม ครอบคลุมวันนี้และอีก 7 วันตามเขตเวลา Asia/Bangkok รอบเผยแพร่ซ้ำอย่างเดียวจะไม่เรียกแหล่งข้อมูล

- รีเฟรชตาราง ESPN ก่อนเริ่มแข่งเมื่อข้อมูลทั้งสองฝั่งเป็นของวันก่อน ตรวจรหัสทีมตามลำดับ ฤดูกาล และจำนวนเกมก่อนแทนที่ข้อมูล
- สำหรับลีกที่กำหนดไว้ หากไม่มีอันดับทั้งสองฝั่ง ให้ตรวจตารางฤดูกาลจาก Wikipedia ภาษาอังกฤษ ตรวจชื่อสโมสร ลิงก์ประจำสโมสร หัวข้อลีก วันที่ของตารางไม่เกิน 14 วัน และผลรวมชนะ เสมอ แพ้เท่ากับจำนวนเกม ข้อมูลตัวเลขที่คัดจากตารางมีลิงก์ต้นฉบับและเครดิต Wikipedia contributors ภายใต้ [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)
- เก็บตารางเสริมใน `footballTeamSeasons` ของไฟล์ฟอร์มรายวัน แยกตามรหัสคู่แข่ง ชื่อทีม แหล่ง ลีก และเวลาแข่งที่ตรงกัน ไม่เขียนทับราคา สกอร์ หรือข้อมูลตารางหลัก เมื่อพบความขัดแย้งให้ข้ามคู่ดังกล่าว
- อันดับปีก่อนหมายถึงอันดับฤดูกาลที่จบแล้ว หากตรวจพบการย้ายดิวิชันด้วยรหัสทีม ESPN ในประเทศเดียวกัน ให้ระบุชื่อดิวิชันเดิม หากยืนยันไม่ได้ให้เว้นค่าไว้
- ข้ามข้อมูลที่ตรวจแล้วในวันเดียวกัน เก็บเวลาเรียกแต่ละลีกใน `data/football-week-team-attempts.json` ลองช่องที่ยังขาดอีกครั้งหลัง 6 ชั่วโมงหรือเมื่อขึ้นวันใหม่ จำกัด 24 ลีกต่อรอบ เว้นช่วงการเรียก และหยุดเมื่อแหล่งจำกัดการเข้าถึง เก็บผลเดิมเมื่อดึงไม่สำเร็จ
- บนหน้าฟุตบอล กด “ตรวจข้อมูลอันดับและผลงานทั้ง 10 ช่อง” เพื่อดูจำนวนแถวที่มีแต่ละค่าสำหรับทีม A และ B ของวันที่เลือก แยกสถิติฤดูกาลจากฟอร์มย้อนหลัง รายการบอลถ้วยและลีกที่ไม่มีตารางยืนยันอาจมีข้อมูลไม่ครบ
