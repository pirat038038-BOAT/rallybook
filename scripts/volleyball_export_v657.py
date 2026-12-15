"""V6.57 bounded CSV/XLSX exports from existing read-only league audits.
No additional dependencies, provider requests, or database writes.
"""
import csv
import io
import json
import math
import zipfile
from xml.etree import ElementTree as ET
from datetime import timedelta
from volleyball_source_integration_v2 import _stamp
from volleyball_upcoming_inventory_v638 import TH

LIMIT=2000
DATASETS=("daily","upcoming","history","rankings","standings","odds","odds_history","player","modules")
NS="http://schemas.openxmlformats.org/spreadsheetml/2006/main"

def collect(conn,now,dataset,filters):
    if dataset not in DATASETS:raise ValueError("Unknown dataset")
    clock=_stamp(now)
    common={k:filters[k] for k in ("priority","country","gender","league_key","season") if filters.get(k) is not None}
    continent=filters.get("continent")
    keys=None
    if continent:
        from volleyball_priority_daily_v628 import load_registry
        from volleyball_league_expansion_v632 import load_b,load_c,load_d
        from volleyball_league_roadmap_v630 import QUOTAS
        if continent not in QUOTAS:raise ValueError("Invalid continent")
        keys={r["key"] for reg in (load_registry(),load_b(),load_c(),load_d()) for r in reg["targets"] if r["continent"]==continent}
        if common.get("league_key") and common["league_key"] not in keys:raise ValueError("League outside continent")
        if dataset=="player" and common.get("league_key") not in keys:raise ValueError("Player league outside continent")
    # Region filtering is done after the underlying audited scope, with the
    # explicit cap applied before filtering so no truncated region is returned.
    start=filters.get("start_day")
    days=filters.get("days",1 if dataset in ("daily","odds","odds_history") else 30)
    team=filters.get("team_id")
    src=filters.get("source_id")
    book=filters.get("bookmaker")
    if type(days) is not int or not 1<=days<=366:raise ValueError("Invalid date range")
    allowed={"daily": {"source_id","bookmaker","standing_source_id","start_day","days","window","side"},
             "upcoming":{"team_id","start_day","days"},"history":{"team_id","start_day","days"},
             "rankings":{"team_id","start_day","days","source_id","phase","pool"},
             "standings":{"team_id","source_id","phase","pool","scope"},
             "odds":{"source_id","bookmaker","phase","start_day","days","match_id"},
             "odds_history":{"source_id","bookmaker","phase","start_day","days","match_id"},
             "player":{"season_id","team_id","person_id","source_id","side","window"},
             "modules":set()}[dataset]
    for k,v in filters.items():
        if v is not None and k not in allowed|{"priority","country","gender","league_key","season","continent"}:raise ValueError("Filter not supported for this dataset: "+k)
    if dataset in ("daily","odds","odds_history") and days>31:raise ValueError("Daily and odds export limit is 31 days")
    if common.get("priority") not in (None,"A","B","C","D") or common.get("gender") not in (None,"M","W"):raise ValueError("Invalid scope")
    if dataset=="modules" and common.get("season"):raise ValueError("Module matrix has no season filter")
    if dataset=="player":
        from volleyball_player_profile_v652 import build
        if not all((common.get("league_key"),filters.get("season_id"),team,filters.get("person_id"),src)):raise ValueError("Player export requires league, season ID, team, player and source")
        if any(common.get(k) for k in ("country","gender","priority","season")):raise ValueError("Use exact league and season ID for player export")
        def fetch(page):return build(conn,now,league_key=common["league_key"],season_id=filters["season_id"],team_id=team,person_id=filters["person_id"],source_id=src,side=filters.get("side") or "overall",window=filters.get("window") or "all",page=page)
        field,total_field,size="history","historyTotal",25
    elif dataset=="modules":
        from volleyball_league_modules_v645 import build,MODULES
        report=build(conn,now,**common)
        if report["state"]!="audited":raise ValueError("Schema missing")
        rows=[{"key":r["key"],"priority":r["priority"],"country":r["country"],"gender":r["gender"],"league":r["league"],"module":name,**r["modules"][k]} for r in report["rows"] if keys is None or r["key"] in keys for k,name,_ in MODULES]
        return finish(dataset,now,filters,rows,report,limit=5000)
    elif dataset=="daily":
        from volleyball_daily_columns_v653 import build
        if days!=1:raise ValueError("Daily export requires exactly one date")
        def fetch(page):return build(conn,now,day=start,**common,window=filters.get("window") or 5,side=filters.get("side") or "overall",standing_source_id=filters.get("standing_source_id"),odds_source_id=src,bookmaker=book,page=page,page_size=100)
        field,total_field,size="rows","total",100
    elif dataset in ("odds","odds_history"):
        from volleyball_league_odds_v647 import build,load_archives
        start=start or clock.astimezone(TH).date().isoformat()
        docs,missing,invalid=load_archives(start,days)
        def fetch(page):
            r=build(conn,now,docs,start_day=start,days=days,**common,source_id=src,bookmaker=book,phase_filter=filters.get("phase"),match_id=filters.get("match_id"),history=dataset=="odds_history",page=page,page_size=100)
            r.update(unavailableFiles=missing,invalidFiles=invalid)
            return r
        field,total_field,size=("series","seriesTotal",100) if dataset=="odds_history" else ("rows","total",100)
    else:
        if dataset=="upcoming":from volleyball_upcoming_inventory_v638 import build
        elif dataset=="history":from volleyball_history_inventory_v639 import build
        elif dataset=="rankings":from volleyball_opponent_rank_v641 import build
        else:from volleyball_standings_inventory_v640 import build
        opts={**common,"team_id":team}
        if dataset!="standings":opts.update(start_day=start,days=days)
        if dataset in ("rankings","standings"):opts.update(source_id=src,phase=filters.get("phase"),pool=filters.get("pool"))
        if dataset=="standings":opts["scope"]=filters.get("scope")
        def fetch(page):return build(conn,now,**opts,page=page,page_size=100)
        field,total_field,size="rows","total",100
    first=fetch(1)
    if first["state"]!="audited":raise ValueError("Required schema missing")
    total=first[total_field]
    if total>LIMIT:raise ValueError("Export exceeds 2000 rows; narrow filters")
    rows=list(first[field])
    for page in range(2,(total+size-1)//size+1):
        r=fetch(page)
        if r["state"]!="audited" or r[total_field]!=total:raise ValueError("Export scope changed")
        rows.extend(r[field])
    if len(rows)!=total:raise ValueError("Incomplete export")
    if keys is not None and dataset!="player":rows=[r for r in rows if r.get("key") in keys]
    return finish(dataset,now,filters,rows,first)

def finish(dataset,now,filters,rows,report,limit=LIMIT):
    if len(rows)>limit:raise ValueError("Export row limit exceeded")
    meta=[{"field":"dataset","value":dataset},{"field":"audit_time_utc","value":_stamp(now).isoformat()},
          {"field":"exported_rows","value":len(rows)},{"field":"verifiedSeasonCoveragePct","value":report.get("verifiedSeasonCoveragePct")},
          {"field":"note","value":report.get("note")},{"field":"scope_note","value":"Coverage and gap metadata, where present, refer to the underlying audited scope before continent filtering."}]
    for k,v in filters.items():
        if v is not None:meta.append({"field":"filter_"+k,"value":v})
    for k in ("day","startDay","days","season","team","player","gaps","missingArchiveDays","invalidArchiveDays","unavailableFiles","invalidFiles","rejections","missingOptionalTables","coverage","storedCoverage"):
        if k in report:meta.append({"field":k,"value":report[k]})
    return {"dataset":dataset,"rows":rows,"metadata":meta}

def columns(rows):
    return list(dict.fromkeys(k for r in rows for k in r)) or ["no_rows"]

def value(v):
    if isinstance(v,(dict,list,tuple)):return json.dumps(v,ensure_ascii=False,separators=(",",":"))
    return v

def csv_bytes(rows):
    stream=io.StringIO(newline="")
    writer=csv.writer(stream)
    cols=columns(rows);writer.writerow(cols)
    def safe(v):
        v=value(v)
        if isinstance(v,str) and (v.lstrip().startswith(("=","+","-","@")) or v.startswith(("\t","\r","\n"))):return "'"+v
        return v
    for r in rows:writer.writerow([safe(r.get(k)) for k in cols])
    return stream.getvalue().encode("utf-8-sig")

def colname(i):
    s=""
    while i:i,r=divmod(i-1,26);s=chr(65+r)+s
    return s

def xml_text(v):
    return "".join(c for c in str(v) if c in "\t\n\r" or 32<=ord(c)<=0xD7FF or 0xE000<=ord(c)<=0xFFFD or 0x10000<=ord(c)<=0x10FFFF)[:32767]

def sheet(rows):
    cols=columns(rows)
    root=ET.Element("worksheet",xmlns=NS)
    views=ET.SubElement(root,"sheetViews");view=ET.SubElement(views,"sheetView",workbookViewId="0")
    ET.SubElement(view,"pane",ySplit="1",topLeftCell="A2",activePane="bottomLeft",state="frozen")
    data=ET.SubElement(root,"sheetData")
    for i,record in enumerate([dict(zip(cols,cols)),*rows],1):
        row=ET.SubElement(data,"row",r=str(i))
        for j,k in enumerate(cols,1):
            v=value(record.get(k))
            if v is None:continue
            cell=ET.SubElement(row,"c",r=colname(j)+str(i))
            if i==1:cell.set("s","1")
            if type(v) in (int,float) and math.isfinite(v):ET.SubElement(cell,"v").text=str(v)
            elif type(v) is bool:cell.set("t","b");ET.SubElement(cell,"v").text="1" if v else "0"
            else:
                cell.set("t","inlineStr");ET.SubElement(ET.SubElement(cell,"is"),"t",{"{http://www.w3.org/XML/1998/namespace}space":"preserve"}).text=xml_text(v)
    ET.SubElement(root,"autoFilter",ref="A1:"+colname(len(cols))+str(len(rows)+1))
    return ET.tostring(root,encoding="utf-8",xml_declaration=True)

def xlsx_bytes(report):
    out=io.BytesIO()
    with zipfile.ZipFile(out,"w",zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml",'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'+''.join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' for i in (1,2))+'</Types>')
        rel="http://schemas.openxmlformats.org/officeDocument/2006/relationships"
        pkg="http://schemas.openxmlformats.org/package/2006/relationships"
        z.writestr("_rels/.rels",f'<Relationships xmlns="{pkg}"><Relationship Id="rId1" Type="{rel}/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        z.writestr("xl/workbook.xml",f'<workbook xmlns="{NS}" xmlns:r="{rel}"><sheets><sheet name="Data" sheetId="1" r:id="rId1"/><sheet name="Metadata" sheetId="2" r:id="rId2"/></sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels",f'<Relationships xmlns="{pkg}">'+''.join(f'<Relationship Id="rId{i}" Type="{rel}/worksheet" Target="worksheets/sheet{i}.xml"/>' for i in (1,2))+f'<Relationship Id="rId3" Type="{rel}/styles" Target="styles.xml"/></Relationships>')
        z.writestr("xl/styles.xml",f'<styleSheet xmlns="{NS}"><fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><color rgb="FFFFFFFF"/><sz val="11"/><name val="Calibri"/></font></fonts><fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FF17365D"/><bgColor indexed="64"/></patternFill></fill></fills><borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/><xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1"/></cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>')
        z.writestr("xl/worksheets/sheet1.xml",sheet(report["rows"]))
        z.writestr("xl/worksheets/sheet2.xml",sheet(report["metadata"]))
    return out.getvalue()
