"""Install an optional Windows Task Scheduler fallback for tennis recovery.

Default: print the task plan, do not install or dispatch.
--install registers an interactive, least-privilege task every 15 minutes.
--dispatch explicitly enables the existing bounded recovery launcher.
The Windows machine must be awake, online and the installing user logged in.
No token is stored in the task, XML, repository or log.
"""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

TASK = "Rallybook-Tennis-Hourly-Watchdog"
NS = "http://schemas.microsoft.com/windows/2004/02/mit/task"
SCRIPT = Path(__file__).resolve()
LAUNCHER = SCRIPT.with_name("tennis-external-recovery.py")
LOG_LIMIT = 1024 * 1024

def task_xml(python, script, user, start, dispatch=False):
    ET.register_namespace("", NS)
    root = ET.Element("{"+NS+"}Task", version="1.2")
    def add(parent, name, value=None):
        el = ET.SubElement(parent, "{"+NS+"}"+name)
        if value is not None:
            el.text = str(value)
        return el
    registration = add(root, "RegistrationInfo")
    add(registration, "Description", "Read-only tennis freshness audit, or explicitly enabled bounded monitor dispatch.")
    triggers = add(root, "Triggers")
    trigger = add(triggers, "TimeTrigger")
    repetition = add(trigger, "Repetition")
    add(repetition, "Interval", "PT15M")
    # No Duration means repeat indefinitely while the host can run the task.
    add(trigger, "StartBoundary", start.replace(microsecond=0, tzinfo=None).isoformat())
    add(trigger, "Enabled", "true")
    principals = add(root, "Principals")
    principal = add(principals, "Principal")
    principal.set("id", "Owner")
    add(principal, "UserId", user)
    add(principal, "LogonType", "InteractiveToken")
    add(principal, "RunLevel", "LeastPrivilege")
    settings = add(root, "Settings")
    add(settings, "MultipleInstancesPolicy", "IgnoreNew")
    add(settings, "DisallowStartIfOnBatteries", "false")
    add(settings, "StopIfGoingOnBatteries", "false")
    add(settings, "StartWhenAvailable", "true")
    add(settings, "RunOnlyIfNetworkAvailable", "true")
    add(settings, "ExecutionTimeLimit", "PT5M")
    actions = add(root, "Actions")
    actions.set("Context", "Owner")
    action = add(actions, "Exec")
    add(action, "Command", str(python))
    args = [str(script), "--run"] + (["--dispatch"] if dispatch else [])
    add(action, "Arguments", subprocess.list2cmdline(args))
    add(action, "WorkingDirectory", str(script.parent))
    return ET.tostring(root, encoding="utf-16", xml_declaration=True)

def log_path():
    return Path(os.environ["LOCALAPPDATA"])/"Rallybook"/"tennis-watchdog.log"

def run_once(dispatch=False):
    path = log_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.stat().st_size >= LOG_LIMIT:
        path.replace(path.with_suffix(".previous.log"))
    args = [sys.executable, str(LAUNCHER)] + (["--dispatch"] if dispatch else [])
    with path.open("a", encoding="utf-8") as log:
        log.write(dt.datetime.now(dt.timezone.utc).isoformat()+" mode="+("dispatch" if dispatch else "read_only")+"\n")
        log.flush()
        try:
            result = subprocess.run(args, stdout=log, stderr=log, timeout=240, check=False)
            log.write("exitCode="+str(result.returncode)+"\n")
            return result.returncode
        except (OSError, subprocess.TimeoutExpired) as exc:
            log.write("launcherError="+type(exc).__name__+"\n")
            return 3

def install(dispatch, replace):
    if os.name != "nt":
        raise SystemExit("Installation requires Windows.")
    if not LAUNCHER.is_file():
        raise SystemExit("Missing recovery launcher; use a complete trusted checkout.")
    if dispatch:
        if not shutil.which("gh"):
            raise SystemExit("GitHub CLI (gh) is required for dispatch mode.")
        # Do not print or persist credentials. Check only whether auth succeeds.
        auth = subprocess.run(["gh", "auth", "status", "--hostname", "github.com"],
                              capture_output=True, timeout=30, check=False)
        if auth.returncode:
            raise SystemExit("Authenticate GitHub CLI for the current Windows user first.")
    user = subprocess.check_output(["whoami.exe"], text=True, timeout=15).strip()
    if not user:
        raise SystemExit("Cannot identify current interactive user.")
    start = dt.datetime.now()+dt.timedelta(minutes=1)
    xml = task_xml(Path(sys.executable).resolve(), SCRIPT, user, start, dispatch)
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder)/"task.xml"
        path.write_bytes(xml)
        args = ["schtasks.exe", "/Create", "/TN", TASK, "/XML", str(path)]
        if replace:
            args.append("/F")
        subprocess.run(args, check=True, timeout=45, stdin=subprocess.DEVNULL)
    print(json.dumps({"task":TASK,"installed":True,"intervalMinutes":15,
                      "mode":"dispatch" if dispatch else "read_only","log":str(log_path()),
                      "publicationVerified":False}))

def self_test():
    start = dt.datetime(2026,12,15,16,0)
    # XML escaping and Windows argument quoting, including spaces.
    script = Path("C:/My Projects/Rallybook & tennis/scripts/windows.py")
    for dispatch in (False, True):
        root = ET.fromstring(task_xml("C:/Python 311/python.exe", script, "PC\\user", start, dispatch))
        def get(path):
            return root.findtext(path, namespaces={"t":NS})
        assert get("t:Triggers/t:TimeTrigger/t:Repetition/t:Interval") == "PT15M"
        assert get("t:Triggers/t:TimeTrigger/t:Repetition/t:Duration") is None
        assert get("t:Principals/t:Principal/t:LogonType") == "InteractiveToken"
        assert get("t:Principals/t:Principal/t:RunLevel") == "LeastPrivilege"
        assert get("t:Settings/t:MultipleInstancesPolicy") == "IgnoreNew"
        assert get("t:Settings/t:ExecutionTimeLimit") == "PT5M"
        assert get("t:Actions/t:Exec/t:Command") == "C:/Python 311/python.exe"
        args = get("t:Actions/t:Exec/t:Arguments")
        assert args == subprocess.list2cmdline([str(script),"--run"]+(["--dispatch"] if dispatch else []))
        assert ("--dispatch" in args) == dispatch
        assert get("t:Actions/t:Exec/t:WorkingDirectory") == str(script.parent)
    print("PASS Windows watchdog task XML: 15-minute interval, explicit dispatch, no overlap, least privilege and quoting")

def main():
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--install", action="store_true")
    mode.add_argument("--run", action="store_true")
    mode.add_argument("--self-test", action="store_true")
    p.add_argument("--dispatch", action="store_true")
    p.add_argument("--replace", action="store_true", help="Explicitly replace the existing named task.")
    args = p.parse_args()
    if args.replace and not args.install:
        p.error("--replace requires --install")
    if args.self_test:
        self_test()
    elif args.install:
        install(args.dispatch, args.replace)
    elif args.run:
        if os.name != "nt":
            p.error("--run requires Windows")
        return run_once(args.dispatch)
    else:
        print(json.dumps({"task":TASK,"installed":False,"intervalMinutes":15,
                          "mode":"dispatch" if args.dispatch else "read_only",
                          "requiresInteractiveLogin":True,"publicationVerified":False}))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
