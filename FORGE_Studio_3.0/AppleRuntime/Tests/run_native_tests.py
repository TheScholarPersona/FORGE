"""Portable Swift/SQLite and bridge tests; no Apple runtime claim."""
from pathlib import Path
import platform,subprocess,sys,tempfile,shutil,argparse
root=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--capacity-report');p.add_argument('--export-report');args=p.parse_args()
with tempfile.TemporaryDirectory() as d:
    exe=Path(d)/'native_store_test'
    cmd=['swiftc']
    if platform.system()=='Linux':cmd+=['-I',str(root/'Tests/CSQLite')]
    elif platform.system()!='Darwin':raise SystemExit('Swift/SQLite test supports Linux or macOS')
    cmd += [str(root/'Sources/NativeStore.swift'),str(root/'Sources/NativeExport.swift'),str(root/'Sources/Endpoint.swift'),str(root/'Tests/NativeStoreTests.swift'),str(root/'Tests/NativeExportTests.swift'),'-o',str(exe)]
    subprocess.run(cmd,check=True)
    subprocess.run([str(exe)],check=True)
    subprocess.run(['node',str(root/'Tests/test_native_vault.js'),str(exe)],check=True)
    capacity=['node',str(root/'Tests/test_native_capacity.js'),str(exe)]
    if args.capacity_report:capacity+=['--report',str(Path(args.capacity_report).resolve())]
    if platform.system()=='Darwin':
        subprocess.run(capacity,check=True)
        export=['node',str(root/'Tests/test_native_export.js'),str(exe)]
        if args.export_report:export+=['--report',str(Path(args.export_report).resolve())]
        subprocess.run(export,check=True)
    else:print('NOT RUN chunk-capacity/export suites: Apple CryptoKit required',flush=True)
    subprocess.run([sys.executable,str(root/'Tests/test_native_ui.py'),str(exe)],check=True)
print('RESULT: '+('5/5' if platform.system()=='Darwin' else '3/3; chunk capacity/export NOT RUN')+' native-core/bridge suites passed. Not a WebKit/Apple-device test.')
