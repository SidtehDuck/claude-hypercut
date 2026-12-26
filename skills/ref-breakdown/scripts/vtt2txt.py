#!/usr/bin/env python3
"""YouTube auto-caption .vtt -> clean text with a [m:ss] stamp every ~20 s. usage: vtt2txt.py file.vtt [...]"""
import re, sys, html
for f in sys.argv[1:]:
    out, last, stamp = [], '', -99
    for block in open(f, errors='replace').read().split('\n\n'):
        m = re.search(r'(\d+):(\d+):(\d+)\.\d+ -->', block)
        if not m: continue
        t = int(m[1]) * 3600 + int(m[2]) * 60 + int(m[3])
        for l in block.split('\n')[1:]:
            l = html.unescape(re.sub(r'<[^>]+>', '', l)).strip()
            if not l or l == last or '-->' in l: continue
            if t - stamp >= 20: out.append(f'\n[{t // 60}:{t % 60:02d}]'); stamp = t
            out.append(l); last = l
    print(f'### {f}\n' + ' '.join(out).strip() + '\n')
