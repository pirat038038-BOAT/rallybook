# เหตุการณ์เฉพาะกีฬา

เปิด research-events.html?sport=football หรือเลือกกีฬาที่ต้องการบนหน้าเว็บ มีสูตรเฉพาะ 19 กีฬา เลือกกลุ่มเปรียบเทียบ ตัวกรอง วันที่ รายการ นักกีฬา และจำนวนรหัสนัดล่าสุดได้

แต่ละแถวคือหนึ่งหน่วยตามคำอธิบายในหน้า ไม่ใช่หนึ่งนัดเสมอไป เช่น ข้อมูลเทนนิสสองฝั่งมีสองแถวต่อนัด ผลรวมคำนวณจากตัวตั้งรวมและตัวหารรวม เมื่อฐานเป็นศูนย์แสดงขีด กดกลุ่มเพื่อดูหลักฐานและส่งออก

ดาวน์โหลดหัวตารางเฉพาะกีฬา ใส่รหัสนัดเดียวกันทุกหน่วยของนัดนั้นและรหัสหน่วยไม่ซ้ำสำหรับผู้แข่งขันคนเดียวกัน ตรวจข้อมูลก่อนนำเข้า ห้ามป้อนช่วงเวลาที่ทับซ้อนกันหรือรวมระดับแมตช์กับระดับยก แถวที่เป็นไฟล์จะอยู่ในแท็บนี้เท่านั้น และข้อมูลในไฟล์ต้องมาจากแหล่งที่ใช้งานได้ตามสิทธิ์

## สร้างคลังตัวอย่างซ้ำ

เตรียมไฟล์ต้นทางในโฟลเดอร์เดียวกันและใช้ Python ที่มี zstandard และ duckdb เรียก `python scripts/research_sources/event_metrics.py CACHE` ตามด้วย `node --test tests/research-events.cjs` ตรวจชื่อแหล่ง วันและจำนวนก่อนเผยแพร่ ไฟล์ผลอยู่ใน dist/research-data/events-*.json.gz และมีที่มา เงื่อนไข และคำอธิบายการแปลงแยกตามกีฬา

- ฟุตบอลใช้ matches.csv, goals.csv และ bookings.csv จาก [Fjelstul](https://github.com/jfjelstul/worldcup/tree/master/data-csv) ภายใต้ CC BY-SA 4.0 ใช้จำนวนถูกไล่ออกตามบันทึก อาจรวมผู้เล่นสำรอง
- เทนนิสใช้ [serve-and-volley](https://github.com/serve-and-volley/atp-world-tour-tennis-data) ภายใต้ CC BY 4.0 บันทึก tournaments_2020-2022.csv, match_scores_2020-2022.csv และ match_stats_2022.csv เป็น tournaments.csv, scores.csv และ serves.csv ตามลำดับ ใช้ทั้งแมตช์และวันเริ่มรายการ
- หมากรุกใช้ [Lichess Broadcast](https://database.lichess.org/#broadcasts) ธันวาคม 2024 เก็บเป็น chess202412.zst ภายใต้ CC BY-SA 4.0 ใช้เกมมาตรฐานที่มีบันทึกเวลาครบทั้งสองสีหลังตา 30 และต่อถึงตา 31
- อเมริกันฟุตบอลใช้ [nflverse](https://github.com/nflverse/nflverse-data/releases/tag/pbp) ภายใต้ CC BY 4.0 เก็บ play_by_play_YYYY.csv.gz เป็น pbpYYYY ปี 2023 ถึง 2025
- คริกเก็ตใช้ [Cricsheet](https://cricsheet.org/downloads/) ภายใต้ ODC-By 1.0 เก็บ odis_json.zip, t20s_json.zip เป็น odis.zip, t20s.zip ตามลำดับ คัดเกมที่ไม่มีการลดโอเวอร์หรือจำนวนลูกเกินหกลูกที่นับจริงต่อโอเวอร์

- บาสเกตบอลใช้ [SportsDataverse · NBA](https://github.com/sportsdataverse/sportsdataverse-data/releases/tag/espn_nba_pbp) เก็บ play_by_play_2024.parquet เป็น espn_nba.parquet นับรหัสการครองบอลจริงในแหล่งและตรวจสกอร์ทุกควอเตอร์ รวมทุกชุดผู้เล่น ข้อมูลชุดนี้ไม่แยกไลน์อัพ
- ฮอกกี้น้ำแข็งใช้ [SportsDataverse · PWHL](https://github.com/sportsdataverse/sportsdataverse-data/releases/tag/pwhl_pbp) เก็บ play_by_play_2024.parquet เป็น pwhl.parquet คำนวณเวลาอิงช่วงโทษ 2 นาที แยกเฉพาะสองพีเรียดแรกที่มีหลักฐานและไม่พบการซ้อนโทษหรือเปลี่ยนผู้รักษาประตู ใช้กฎจบโทษเมื่อฝั่งใดทำประตูของ PWHL 2024 การนับ 5 ต่อ 5 เป็นการอนุมานจากบันทึกโทษ ไม่ใช่การนับผู้เล่นแบบวินาทีต่อวินาที
- เบสบอลใช้ [Retrosheet](https://www.retrosheet.org/downloads/2025/2025csvs.zip) เก็บเป็น 2025csvs.zip จับคู่ไฟล์ allplayers, pitching และ gameinfo ตรวจรันที่ผู้ขว้างรับผิดชอบรวมตรงสกอร์ และนับเอาต์จริง
- MMA ใช้ [Greco1899 · UFCStats](https://github.com/Greco1899/scrape_ufc_stats) เก็บ ufc_event_details.csv, ufc_fight_results.csv และเก็บ ufc_fight_stats.csv เป็น mma.csv จับคู่เหตุการณ์ ไฟต์ ยก และคู่ชก ตรวจเวลาจริงกับไฟต์ที่กำหนดยกละ 5 นาที เผยแพร่เฉพาะยอดรวมตามฝ่ายชนะและแพ้ในยกที่มีข้อมูลอย่างน้อย 3 ไฟต์ต่อรายการ จำนวนที่แสดงคือจำนวนรายการ UFC ก่อนกรองรุ่นและไฟต์รายคน ใช้ไฟล์ CSV ของคุณสำหรับผลรายนักกีฬา

Data: SportsDataverse (sportsdataverse.org), CC BY 4.0 สำหรับสิทธิ์ของผู้รวบรวมเท่านั้น

The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".

อีก 10 กีฬาให้ใช้ไฟล์ตามแบบฟอร์มจนกว่าจะมีหลักฐานครบสำหรับสูตรนั้น ไม่สามารถแทนเหตุการณ์ด้วยสกอร์จบได้
