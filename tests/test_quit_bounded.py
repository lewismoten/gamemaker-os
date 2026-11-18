#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Strict production-slice Quit test; not full live menu/Pi acceptance.

python3 tests/test_quit_bounded.py --out PATH [--sanitize]
Only the transport tail of scan_store.h and the exact two Quit blocks in main.c
are extracted. The fixture closure is SDK abi.h + scan_cache.h + menu.h (and
its pure data headers gam.h/library.h). No saves, high scores, scanner bodies,
Makefile, ZIP or kernel implementation is read/extracted/compiled here.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]


def block(text, marker):
    """Balanced source block; the selected blocks have no brace-bearing strings."""
    start = text.index(marker)
    at = text.index('{', start)
    depth = 1
    end = at + 1
    while depth:
        depth += (text[end] == '{') - (text[end] == '}')
        end += 1
    return text[start:end]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--sanitize', action='store_true')
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    main_source = (ROOT / 'src/main.c').read_text()
    transport = (ROOT / 'src/scan_store.h').read_text()
    tail = transport[transport.index('static uint32_t cache_revision'):]
    # The discovery sealer and idle retry policy are not part of this fixture.
    tail = tail.replace(block(tail, 'static void cache_end(void)'), '')
    tail = tail.replace(block(tail, 'static int cache_publish_idle('), '')
    (out / 'quit_production.inc').write_text(tail)
    (out / 'quit_request.inc').write_text(block(main_source, 'if (a == GM_QUIT)'))
    (out / 'quit_decision.inc').write_text(block(main_source, 'if(quitting)'))
    binary = out / 'quit-bounded'
    command = ['cc', '-std=c11', '-O1', '-g', '-Wall', '-Wextra', '-Werror',
               '-pedantic', '-MMD', '-MF', str(out / 'deps.d'),
               '-I' + str(out), '-I' + str(ROOT / 'sdk/include'),
               '-I' + str(ROOT / 'src')]
    if args.sanitize:
        command += ['-fsanitize=address,undefined', '-fno-sanitize-recover=all',
                    '-fno-omit-frame-pointer']
    command += [str(ROOT / 'tests/host/quit_bounded.c'), '-o', str(binary)]
    commands = []

    def run(argv):
        start = datetime.now(timezone.utc).isoformat()
        p = subprocess.run(argv, cwd=ROOT, text=True, capture_output=True, timeout=30)
        commands.append(dict(argv=argv, start_utc=start,
                             end_utc=datetime.now(timezone.utc).isoformat(),
                             exit=p.returncode, stdout=p.stdout, stderr=p.stderr))
        print(p.stdout, end='')
        print(p.stderr, end='', file=sys.stderr)
        return p.returncode

    result = run(command)
    cases = ['persistent-submit', 'async-error', 'open-error', 'write-error',
             'short-write', 'success', 'preexisting-success', 'preexisting-error',
             'preexisting-error-retry-success', 'preexisting-error-retry-error',
             'stale-error', 'repeated-quit', 'repeated-quit-inflight', 'legacy-open', 'legacy-write',
             'legacy-sync', 'legacy-rename', 'legacy-success', 'clean',
             'revision-success', 'status-error']
    readbacks = []
    if result == 0:
        # Compiler-produced dependency closure must stay inside this allowlist.
        deps = (out / 'deps.d').read_text().replace('\\\n', '').split(':', 1)[1].split()
        allowed = {str(ROOT / p) for p in
                   ['tests/host/quit_bounded.c', 'sdk/include/sandbox/abi.h',
                    'src/scan_cache.h', 'src/menu.h', 'src/gam.h', 'src/library.h']}
        allowed.update(str(out / p) for p in
                       ['quit_production.inc', 'quit_request.inc', 'quit_decision.inc'])
        assert set(deps) == allowed, deps
        if args.sanitize:
            result = run(['nm', '-D', str(binary)])
            symbols = commands[-1]['stdout']
            assert '__asan_init' in symbols and '__ubsan_handle_' in symbols
            if result == 0:
                result = run(['ldd', str(binary)])
                assert 'libasan' in commands[-1]['stdout'] and 'libubsan' in commands[-1]['stdout']
        for case in cases:
            if result:
                break
            publication = out / (case + '.bin')
            result = run([str(binary), case, str(publication)])
            if result == 0:
                row = json.loads(commands[-1]['stdout'])
                data = publication.read_bytes()
                success = case in ('success', 'preexisting-success',
                                   'preexisting-error-retry-success', 'repeated-quit',
                                   'legacy-success', 'revision-success')
                expected = bytes((i * 17) & 255 for i in range(5000)) if success else b'OLD'
                assert data == expected and len(data) == row['published_bytes']
                readbacks.append(dict(case=case, bytes=len(data),
                                      sha256=hashlib.sha256(data).hexdigest(), **{'metrics': row}))
    inputs = ['src/main.c', 'src/scan_store.h', 'src/scan_cache.h', 'src/menu.h',
              'src/gam.h', 'src/library.h', 'sdk/include/sandbox/abi.h',
              'tests/host/quit_bounded.c', 'tests/test_quit_bounded.py']
    receipt = dict(platform=platform.platform(), cwd=str(ROOT),
                   sanitize=args.sanitize, commands=commands, exit=result,
                   cases=cases, readbacks=readbacks,
                   binary_sha256=hashlib.sha256(binary.read_bytes()).hexdigest() if binary.exists() else None,
                   environment={k: os.environ.get(k) for k in
                                ('ASAN_OPTIONS', 'UBSAN_OPTIONS', 'CC')},
                   inputs_sha256={p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest()
                                  for p in inputs},
                   generated_sha256={p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                                     for p in out.glob('*.inc')})
    (out / 'receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
    return result


if __name__ == '__main__':
    sys.exit(main())
