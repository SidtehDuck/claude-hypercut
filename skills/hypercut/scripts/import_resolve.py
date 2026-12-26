"""Run a hypercut handoff's resolve_import.json against the live Resolve (resolve-pilot MCP over stdio).

usage: import_resolve.py HANDOFF_DIR [--dry-run] [--from N]
Needs Resolve running with the ResolvePilotBridge started (Workspace > Scripts) and a project open that you're happy to add a
timeline to (resolve-pilot's manage_projects can create one; ask the user before switching projects).
Prints each step's result; stops at the first error so you can fix it and resume with --from N.
Server binary: $RESOLVE_PILOT_BIN or `resolve-pilot` on PATH."""
import json, os, subprocess, sys

class Pilot:
    def __init__(self):
        self.p = subprocess.Popen([os.environ.get('RESOLVE_PILOT_BIN', 'resolve-pilot')], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True); self.i = 0
        self.rpc('initialize', {'protocolVersion': '2024-11-05', 'capabilities': {}, 'clientInfo': {'name': 'hypercut-import', 'version': '1'}})
        self._send({'jsonrpc': '2.0', 'method': 'notifications/initialized'})
    def _send(self, m): self.p.stdin.write(json.dumps(m) + '\n'); self.p.stdin.flush()
    def rpc(self, method, params):
        self.i += 1; self._send({'jsonrpc': '2.0', 'id': self.i, 'method': method, 'params': params})
        while True:
            m = json.loads(self.p.stdout.readline())
            if m.get('id') == self.i: return m
    def call(self, tool, args):
        r = self.rpc('tools/call', {'name': tool, 'arguments': args})
        if 'error' in r: return False, r['error']
        res = r['result']; text = '\n'.join(c.get('text', '') for c in res.get('content', []))
        return not res.get('isError'), text

hd = os.path.abspath(sys.argv[1]); dry = '--dry-run' in sys.argv; start = int(sys.argv[sys.argv.index('--from') + 1]) if '--from' in sys.argv else 0
recipe = json.load(open(f'{hd}/resolve_import.json'))
if dry:
    for k, s in enumerate(recipe['steps']): print(f"[{k}] {s['tool']}: {s['why']}")
    sys.exit()
pilot = Pilot()
ok, st = pilot.call('resolve_pilot_status', {})
if '"running": true' not in st or 'heartbeat' not in st: print('bridge not running: start Workspace > Scripts > ResolvePilotBridge'); print(st[:800]); sys.exit(1)
for k, s in enumerate(recipe['steps']):
    if k < start: continue
    ok, text = pilot.call(s['tool'], s['args'])
    print(f"[{k}] {s['tool']} ({s['why']}): {'OK' if ok else 'FAILED'}\n{text[:1500]}\n")
    if not ok or '"ok": false' in text: print(f'stopped at step {k}; fix and rerun with --from {k}'); sys.exit(1)
pilot.call('run_lua', {'code': 'return resolve:GetProjectManager():SaveProject()'})
print('done; project saved. Check with timeline_frames against the preview, then continue with resolve-film-pipeline.')
