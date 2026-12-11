#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""打印交付环境的版本与实际产物尺寸，写入 docs/checks/env.log。

用法（仓库根目录）：
    python tools/env_report.py
"""

import subprocess
import sys
from pathlib import Path

from pypdf import PdfReader


def main():
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
    root = Path(__file__).resolve().parents[1]
    print('# 环境与依赖（与 tests/verify_script.py 同机实测）')
    print('# 生成: python tools/env_report.py')
    print('python  :', sys.version.split()[0])
    import docx, pypdf
    print('docx    :', getattr(docx, '__version__', 'n/a'))
    print('pypdf   :', getattr(pypdf, '__version__', 'n/a'))
    try:
        node_v = subprocess.run(['node', '--version'], capture_output=True, text=True, timeout=30).stdout.strip()
    except Exception as exc:
        node_v = 'n/a (%s)' % exc
    print('node    :', node_v)
    so = Path(r'C:\\Program Files\\LibreOffice\\program\\soffice.exe')
    print('soffice :', so.exists())
    print('')
    print('docs/exports（本次运行时的实际尺寸）:')
    for p in sorted((root / 'docs' / 'exports').iterdir()):
        print('  %-20s %d bytes' % (p.name, p.stat().st_size))
    pages = len(PdfReader(str(root / 'docs' / 'exports' / 'mentor-board.pdf')).pages)
    print('pdf 页数（pypdf 读取）:', pages)
    print('')
    print('docs/checks（证据文件数量）:', len(list((root / 'docs' / 'checks').glob('*'))))
    return 0


if __name__ == '__main__':
    sys.exit(main())