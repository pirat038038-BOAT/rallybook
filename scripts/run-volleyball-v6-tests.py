"""Run the explicitly selected volleyball regression scripts without network access."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter

SUITES=(
 "test-volleyball-quality-v2.py",
 "test-volleyball-archive-readiness.py",
 "test-volleyball-team-form-v67.py",
 "test-volleyball-player-directory-v6.py",
 "test-volleyball-player-stats-v6.py",
 "test-volleyball-team-stats-v6.py",
 "test-volleyball-lineups-v6.py",
 "test-volleyball-rally-history-v6.py",
 "test-volleyball-historical-recovery-v6.py",
 "test-volleyball-daily-center-v6.py",
 "test-volleyball-web-integration-v6.py",
 "test-volleyball-performance-v6.py",
 "test-volleyball-system-v6.py",
 "test-volleyball-coverage-v620.py",
 "test-volleyball-price-binding-v626.py",
 "test-volleyball-historical-statistics-v629.py",
 "test-volleyball-league-roadmap-v630.py",
 "test-volleyball-league-review-v631.py",
 "test-volleyball-league-expansion-v632.py",
 "test-volleyball-league-expansion-v633.py",
 "test-volleyball-league-expansion-v634.py",
 "test-volleyball-canonical-binding-audit-v635.py",
 "test-volleyball-season-inventory-v636.py",
 "test-volleyball-team-inventory-v637.py",
 "test-volleyball-upcoming-inventory-v638.py",
 "test-volleyball-history-inventory-v639.py",
 "test-volleyball-standings-inventory-v640.py",
 "test-volleyball-opponent-rank-v641.py",
 "test-volleyball-form-inventory-v642.py",
 "test-volleyball-team-comparison-v643.py",
 "test-volleyball-stats-inventory-v644.py",
 "test-volleyball-league-modules-v645.py",
 "test-volleyball-set-analysis-v646.py",
 "test-volleyball-league-odds-v647.py",
 "test-volleyball-odds-history-v648.py",
 "test-volleyball-rank-graph-v649.py",
 "test-volleyball-odds-graph-v650.py",
 "test-volleyball-team-profile-v651.py",
 "test-volleyball-player-profile-v652.py",
 "test-volleyball-daily-columns-v653.py",
 "test-volleyball-hourly-health-v654.py",
 "test-volleyball-performance-v655.py",
 "test-volleyball-provider-discovery-v656.py",
 "test-volleyball-export-v657.py",
 "test-volleyball-native-season-v658.py",
 "test-volleyball-cached-season-v659.py",
 "test-volleyball-coverage-dashboard-v658.py",
 "test-volleyball-recovery-preview-v659.py",
 "test-volleyball-current-rank-recovery-v671.py",
 "test-volleyball-league-points-recovery-v672.py",
 "test-volleyball-native-round-recovery-v673.py",
 "test-volleyball-native-gender-recovery-v674.py",
 "test-volleyball-multi-source-odds-v675.py",
 "test-volleyball-win-loss-recovery-v676.py",
 "test-volleyball-upcoming-rotation-v678.py",
 "test-volleyball-focus-recovery-v679.py",
 "test-volleyball-native-adapter-v660.py",
 "test-volleyball-website-snapshot-v661.py",
 "test-volleyball-hourly-snapshot-v662.py",
 "test-volleyball-native-batch-v661.py",
 "test-volleyball-official-fixture-v662.py",
 "test-volleyball-priority-validation-v663.py",
)
OFFLINE="""import runpy,sys
def offline(event,args):
    if event in ('socket.connect','socket.connect_ex','socket.getaddrinfo','socket.gethostbyname','socket.gethostbyaddr','socket.sendto'):
        raise RuntimeError('Network disabled in volleyball regression tests')
sys.addaudithook(offline)
path=sys.argv[1]
sys.argv=[path]
runpy.run_path(path,run_name='__main__')
"""

def run():
    root=Path(__file__).resolve().parent
    results=[]
    for name in SUITES:
        start=perf_counter()
        path=root/name
        if not path.is_file():
            state="missing"
        else:
            try:
                print("\n=== "+name+" ===",flush=True)
                p=subprocess.run([sys.executable,"-c",OFFLINE,name],cwd=root,timeout=60)
                state="passed" if p.returncode==0 else "failed"
            except subprocess.TimeoutExpired:state="timeout"
        results.append({"suite":name,"state":state,"seconds":round(perf_counter()-start,3)})
    return {"version":"6.63","suites":len(results),"passed":sum(r["state"]=="passed" for r in results),
            "ready":all(r["state"]=="passed" for r in results),"results":results,
            "note":"Synthetic/local tests only; not production data or provider availability."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--report",type=Path)
    a=p.parse_args()
    report=run()
    raw=json.dumps(report,ensure_ascii=False,indent=2)
    if a.report:a.report.write_text(raw+"\n",encoding="utf-8")
    print(raw)
    if not report["ready"]:raise SystemExit(1)
if __name__=="__main__":main()
