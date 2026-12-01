#!/usr/bin/env python3
"""Build the portable FORGE HTML file and its Apple copy from the sources in web/.

  python3 build_html.py           write FORGE_Studio_1.0.html and AppleRuntime/Resources/FORGE.html
  python3 build_html.py --check   exit code 1 if either file differs from the sources

Only the Python standard library is used. The part list is web/parts.txt.
"""
import argparse
import base64
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent
PARTS = ROOT/'web'/'parts.txt'
SHELL = ROOT/'web'/'shell.html'
LEADERSHIP = ROOT/'web'/'leadership.html'
OUTPUTS = (ROOT/'FORGE_Studio_1.0.html', ROOT/'AppleRuntime'/'Resources'/'FORGE.html')
MARKERS = {'css': '<!--forge:css-->', 'leadership': '<!--forge:leadership-->', 'script': '<!--forge:script-->'}
# A part must not end the element it is embedded in.
CLOSING = {'css': '</style', 'script': '</script'}


class BuildError(Exception):
    pass


def read_parts(path=None):
    """Return {'css': [...], 'script': [...]} with file paths and '+newline' entries."""
    path = path or PARTS
    sections, current, used = {'css': [], 'script': []}, None, set()
    for number, raw in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith('#'):
            continue
        if line.startswith('[') and line.endswith(']'):
            current = line[1:-1]
            if current not in sections:
                raise BuildError(f'{path.name}:{number}: unknown section {line}')
            continue
        if current is None:
            raise BuildError(f'{path.name}:{number}: entry outside a section')
        if line != '+newline':
            if line in used:
                raise BuildError(f'{path.name}:{number}: {line} is listed twice')
            used.add(line)
        sections[current].append(line)
    return sections


def join(section, entries):
    out = []
    for entry in entries:
        if entry == '+newline':
            out.append('\n')
            continue
        file = (ROOT/entry).resolve()
        if not file.is_relative_to(ROOT) or not file.is_file():
            raise BuildError(f'missing part: {entry}')
        text = file.read_text(encoding='utf-8')
        if CLOSING[section] in text.lower():
            raise BuildError(f'{entry} contains {CLOSING[section]}; it would end the <{section[:6]}> element')
        out.append(text)
    return ''.join(out)


def build():
    shell = SHELL.read_text(encoding='utf-8')
    for marker in MARKERS.values():
        if shell.count(marker) != 1:
            raise BuildError(f'web/shell.html must contain {marker} exactly once')
    parts = read_parts()
    html = shell.replace(MARKERS['css'], join('css', parts['css']))
    html = html.replace(MARKERS['leadership'], base64.b64encode(LEADERSHIP.read_bytes()).decode('ascii'))
    return html.replace(MARKERS['script'], join('script', parts['script']))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--check', action='store_true', help='only compare, write nothing')
    args = parser.parse_args(argv)
    try:
        html = build().encode('utf-8')
    except BuildError as e:
        print('build_html:', e, file=sys.stderr)
        return 2
    stale = [p for p in OUTPUTS if not p.is_file() or p.read_bytes() != html]
    if args.check:
        for p in stale:
            print('build_html: out of date:', p.relative_to(ROOT), file=sys.stderr)
        if stale:
            print('build_html: run python3 build_html.py and commit the result', file=sys.stderr)
        return 1 if stale else 0
    for p in stale:
        p.write_bytes(html)
        print('build_html: wrote', p.relative_to(ROOT))
    if not stale:
        print('build_html: up to date')
    return 0


if __name__ == '__main__':
    sys.exit(main())
