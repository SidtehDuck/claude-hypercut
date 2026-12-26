"""Minimal stdio MCP client for resolve-pilot: rp.py <tool> '<json args>'  |  rp.py --list"""
import json, subprocess, sys
import os
srv = subprocess.Popen([os.environ.get('RESOLVE_PILOT_BIN', 'resolve-pilot')], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
def rpc(i, method, params=None):
    srv.stdin.write(json.dumps({'jsonrpc': '2.0', 'id': i, 'method': method, 'params': params or {}}) + '\n'); srv.stdin.flush()
    while True:
        m = json.loads(srv.stdout.readline())
        if m.get('id') == i: return m
rpc(1, 'initialize', {'protocolVersion': '2024-11-05', 'capabilities': {}, 'clientInfo': {'name': 'rp', 'version': '0'}})
srv.stdin.write(json.dumps({'jsonrpc': '2.0', 'method': 'notifications/initialized'}) + '\n'); srv.stdin.flush()
if sys.argv[1] == '--list':
    for t in rpc(2, 'tools/list')['result']['tools']: print(t['name'], '-', t.get('description', '')[:110].replace('\n', ' '))
elif sys.argv[1] == '--schema':
    for t in rpc(2, 'tools/list')['result']['tools']:
        if t['name'] == sys.argv[2]: print(json.dumps(t, indent=1))
else:
    r = rpc(2, 'tools/call', {'name': sys.argv[1], 'arguments': json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}})
    for c in r.get('result', {}).get('content', []): print(c.get('text', c.get('type')))
    if 'error' in r: print(r['error'])
srv.terminate()
