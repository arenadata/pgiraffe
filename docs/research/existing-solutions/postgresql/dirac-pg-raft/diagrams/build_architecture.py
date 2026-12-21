"""Generate source-grounded component/deployment diagrams; optionally export PNG.

SVG: Python standard library. PNG: --png requires Playwright and a Chromium binary.
Run from any directory; generated files are written alongside this script.
"""
import argparse
from pathlib import Path
import xml.etree.ElementTree as ET

PIN = 'c7e4fd01ad32cf56181e77d43352d74adfb33aef'
BASE = f'https://github.com/dirac/pg-raft/blob/{PIN}/'
OUT = Path(__file__).resolve().parent
NS = 'http://www.w3.org/2000/svg'
ET.register_namespace('', NS)
COLORS = {'ink': '#203246', 'muted': '#53677d', 'frame': '#b5c3d1',
          'sql': '#245fa4', 'wal': '#087c70', 'control': '#b06116',
          'backup': '#8060a5', 'pg': '#eaf2fc', 'raft': '#e8f5f0',
          'interface': '#fff3de', 'store': '#f1ecf8', 'paper': '#ffffff'}
SOURCES = {
    'proxy': 'src/proxy/proxy.cc#L53-L117',
    'node': 'src/node/node.cc#L195-L357',
    'controller': 'src/node/node.cc#L487-L740',
    'fuse': 'src/node/node.cc#L765-L793',
    'hook': 'src/node/wal_hook_server.h#L5-L26',
    'module': 'src/pg_raft_wal/pg_raft_wal.c#L251-L284',
    'patch': 'external/patch_files/postgresql-18.7-pg-raft-wal-hooks.patch',
    'tracker': 'src/node/node_wal_tracker.cc#L107-L204',
    'raft': 'src/raft/raft_server.cc#L1208-L1274',
    'sender': 'src/node/node.cc#L317-L357',
    'sender_gate': 'src/node/node.cc#L470-L478',
    'promotion_gate': 'src/node/node.cc#L643-L664',
    'files': 'src/node/node.h#L14-L20',
    'init': 'src/node/init.cc#L48-L108',
    'backup': 'src/node/node.cc#L977-L1043',
}


def build(mode, lang):
    ru = lang == 'ru'
    def tr(a, b):
        return a if ru else b

    svg = ET.Element(f'{{{NS}}}svg', {
        'width': '1800', 'height': '1510', 'viewBox': '0 0 1800 1510',
        'role': 'img', 'aria-labelledby': 'title desc', 'lang': lang,
    })
    def el(tag, attrs=None, parent=None, text=None):
        element = ET.SubElement(svg if parent is None else parent, tag, attrs or {})
        if text is not None:
            element.text = text
        return element

    el('title', {'id': 'title'}, text=tr(
        f'dirac/pg-raft — архитектура {mode.upper()}',
        f'dirac/pg-raft — {mode.upper()} architecture'))
    el('desc', {'id': 'desc'}, text=tr(
        'Два узла: PostgreSQL primary и standby, каждый со своим внешним pg_raft_node. '
        'WAL проходит через Raft ledger; согласованный WAL выдаётся локальной standby. '
        'Остальные участники, прокси и отдельный путь backup показаны отдельно.',
        'Two nodes: PostgreSQL primary and standby, each with its own external pg_raft_node. '
        'WAL passes through a Raft ledger; committed WAL is served to the local standby. '
        'Other members, the proxy and the separate backup path are shown.'))
    defs = el('defs')
    for kind in ['sql', 'wal', 'control', 'backup']:
        marker = el('marker', {'id': kind, 'viewBox': '0 0 10 10', 'refX': '9',
                              'refY': '5', 'markerWidth': '8', 'markerHeight': '8',
                              'orient': 'auto-start-reverse'}, defs)
        el('path', {'d': 'M 0 0 L 10 5 L 0 10 z', 'fill': COLORS[kind]}, marker)
    el('style', text='text{font-family:"DejaVu Sans",sans-serif;fill:#203246} '
                    '.minor{fill:#53677d} a:hover rect{stroke-width:3}')
    el('rect', {'x': '0', 'y': '0', 'width': '1800', 'height': '1510', 'fill': COLORS['paper']})

    def text(x, y, value, size=20, weight='normal', anchor='start', color=None, parent=None):
        attrs = {'x': str(x), 'y': str(y), 'font-size': str(size),
                 'font-weight': weight, 'text-anchor': anchor}
        if color:
            attrs['style'] = f'fill:{color}'
        return el('text', attrs, parent, value)

    def box(x, y, w, h, title, lines=(), fill='paper', source=None, dashed=False,
            title_size=23, line_size=18):
        parent = el('a', {'href': BASE + SOURCES[source], 'target': '_blank'}) if source else svg
        attrs = {'x': str(x), 'y': str(y), 'width': str(w), 'height': str(h),
                 'rx': '10', 'fill': COLORS[fill], 'stroke': COLORS['frame'], 'stroke-width': '1.8'}
        if dashed:
            attrs['stroke-dasharray'] = '8 6'
        el('rect', attrs, parent)
        text(x + 18, y + 31, title, title_size, 'bold', parent=parent)
        for i, line in enumerate(lines):
            text(x + 18, y + 59 + 23 * i, line, line_size, parent=parent)

    def path(d, kind, both=False, dashed=False, width=3):
        attrs = {'d': d, 'fill': 'none', 'stroke': COLORS[kind], 'stroke-width': str(width),
                 'stroke-linejoin': 'round', 'stroke-linecap': 'round',
                 'marker-end': f'url(#{kind})'}
        if both:
            attrs['marker-start'] = f'url(#{kind})'
        if dashed:
            attrs['stroke-dasharray'] = '8 7' if kind == 'control' else '3 7'
        return el('path', attrs)

    text(55, 53, 'dirac/pg-raft', 34, 'bold')
    text(55, 88, tr('Обзор компонентов и развёртывания', 'Component and deployment overview'), 23)
    tag = tr('FUSE · PostgreSQL без патча · класс 1', 'FUSE · unpatched PostgreSQL · class 1') if mode == 'fuse' else tr(
        'WAL hooks · патч PG + C-модуль · класс 3', 'WAL hooks · PG patch + C module · class 3')
    text(1745, 53, tag, 25, 'bold', 'end')
    text(1745, 88, f'wal_capture={mode}  |  commit_wait=fsync / sync_rep', 19, anchor='end')
    for x, kind, label in [(55, 'sql', 'SQL / PG protocol'), (390, 'wal', tr('WAL / Raft', 'WAL / Raft')),
                           (700, 'control', tr('Управление / события / статус', 'Control / events / status')),
                           (1110, 'backup', 'Backup / restore')]:
        path(f'M {x} 125 H {x+58}', kind, dashed=kind in ['control', 'backup'])
        text(x + 73, 132, label, 19)
    text(55, 165, tr('Два узла раскрыты; остальные участники свёрнуты. Блоки внутри процесса — компоненты, не отдельные службы.',
                     'Two nodes expanded; other members collapsed. Blocks within a process are components, not separate services.'), 18)

    # Deployment boundaries.
    for x, title in [(50, tr('Узел A · текущий primary', 'Node A · current primary')),
                     (960, tr('Узел B · текущая standby', 'Node B · current standby'))]:
        el('rect', {'x': str(x), 'y': '340', 'width': '790', 'height': '895',
                    'rx': '16', 'fill': '#fafcfe', 'stroke': COLORS['frame'], 'stroke-width': '2'})
        text(x + 24, 380, title, 26, 'bold')

    # Logical request/response and data flows, not connection-initiation arrows.
    path('M 310 235 H 360', 'sql', both=True)
    path('M 565 280 V 315 H 445 V 410', 'sql', both=True)
    text(465, 310, 'SQL', 18, color=COLORS['sql'])
    path('M 800 760 H 850 V 305 H 800 V 280', 'control', dashed=True)
    path('M 1000 760 H 930 V 295 H 825 V 280', 'control', dashed=True)
    path('M 770 820 H 1030', 'wal', both=True, width=4)
    text(900, 888, 'Raft RPC', 20, 'bold', 'middle', COLORS['wal'])
    text(900, 917, 'WAL / ledger ACK', 14, anchor='middle', color=COLORS['wal'])
    # A separate direct peer connection from A, not a shared Raft bus.
    path('M 770 795 H 900 V 235 H 1000', 'wal', both=True)
    # Primary capture interface, outside the PG process boundary.
    if mode == 'fuse':
        path('M 275 565 V 630', 'wal')
    else:
        path('M 625 565 V 612 H 275 V 630', 'control', dashed=True)
    path('M 275 690 V 775', 'wal' if mode == 'fuse' else 'control', dashed=mode == 'hook')
    # Native standby receives from its own local replication server.
    path('M 1525 775 V 595', 'wal')
    text(1548, 644, 'PG replication', 19, color=COLORS['wal'])
    text(1548, 674, 'Unix socket', 18, color=COLORS['wal'])
    text(1548, 704, 'normal: flushed_lsn', 16, color=COLORS['wal'],
         parent=el('a', {'href': BASE + SOURCES['sender_gate'], 'target': '_blank'}))
    text(1548, 725, 'promote: wal_end', 16, color=COLORS['wal'],
         parent=el('a', {'href': BASE + SOURCES['promotion_gate'], 'target': '_blank'}))
    # Local process control, independently of SQL routing and WAL transport.
    path('M 120 938 H 73 V 574 H 90', 'control', dashed=True)
    path('M 1680 938 H 1730 V 574 H 1710', 'control', dashed=True)
    # Backup paths. B is a representative producer/restorer; A also restores backups.
    path('M 1680 938 H 1770 V 1368 H 1710', 'backup', both=True, dashed=True)
    path('M 690 1368 H 1000', 'backup', dashed=True)
    text(845, 1351, tr('первый backup', 'first backup'), 19, anchor='middle', color=COLORS['backup'])

    box(55, 190, 255, 90, tr('Клиент', 'Client'), ['PG driver / libpq'], fill='pg')
    box(360, 190, 465, 90, '«process» pg_raft_proxy',
        [tr('TCP routing + LeaderTracker', 'TCP routing + LeaderTracker')], source='proxy')
    box(1000, 190, 710, 90, tr('… Остальные участники кворума', '… Other voting members'),
        ['pg_raft_node + PostgreSQL · config.servers'], dashed=True, source='node')
    # PostgreSQL instances comprise several native PG processes.
    box(90, 410, 710, 185, '«PG instance» PostgreSQL primary', fill='pg', source='patch' if mode == 'hook' else 'fuse')
    if mode == 'fuse':
        box(120, 480, 650, 85, tr('Штатный PostgreSQL', 'Stock PostgreSQL'),
            [tr('SQL · MVCC · генерация WAL · обычный файловый I/O', 'SQL · MVCC · WAL generation · ordinary file I/O')], fill='pg')
    else:
        box(120, 480, 300, 85, tr('Патченое ядро PG', 'Patched PG core'),
            ['SQL / WAL + hooks'], fill='pg', source='patch', title_size=22)
        box(465, 480, 305, 85, 'pg_raft_wal', ['shared_preload_libraries'],
            fill='interface', source='module', line_size=17)
        path('M 420 522 H 465', 'control', dashed=True, width=2)
    box(1000, 410, 710, 185, '«PG instance» PostgreSQL standby',
        [tr('walreceiver → pg_wal → startup / redo', 'walreceiver → pg_wal → startup / redo'),
         tr('Тот же режим интеграции; WAL заново в Raft не публикуется',
            'Same integration mode; received WAL is not republished to Raft')], fill='pg', source='tracker')
    box(130, 630, 290, 60,
        'pg_wal · FUSE mount' if mode == 'fuse' else 'Unix socket · W / F / T / C',
        fill='interface', source=mode, title_size=19)
    text(440, 667, 'write / fsync / timeline' if mode == 'fuse' else 'write / flush / timeline / wait',
         18, color=COLORS['wal' if mode == 'fuse' else 'control'])

    # Each node contains one pg_raft_node process, rather than a process per library.
    box(90, 730, 710, 265, '', fill='raft', source='node')
    text(780, 760, '«process» pg_raft_node · leader', 22, 'bold', 'end')
    box(1000, 730, 710, 265, '', fill='raft', source='node')
    text(1020, 760, '«process» pg_raft_node · follower', 22, 'bold')
    box(120, 775, 305, 88, 'WalFuseOps' if mode == 'fuse' else 'WalHookServer',
        ['+ NodeWalTracker'] if mode == 'fuse' else ['+ NodeWalTracker', 'WAL bytes ← mmap(pg/pg_wal)'],
        source=mode, title_size=23, line_size=18 if mode == 'fuse' else 15)
    box(475, 775, 295, 88, 'RaftServer', ['election / replication / apply'], source='raft', line_size=17)
    path('M 425 820 H 475', 'wal', width=2)
    box(1030, 775, 295, 88, 'RaftServer', ['election / replication / apply'], source='raft', line_size=17)
    box(1375, 775, 305, 88, 'Local replication server', ['WalSenderServer / WalSender'], source='sender', title_size=20, line_size=16)
    for x in [120, 1375]:
        box(x, 910, 305, 65, 'Node / PgInstance',
            [tr('start · stop · promote · backup', 'start · stop · promote · backup')], source='controller', title_size=21, line_size=15)
    # Separate local ledgers, materialized WAL and native PG state.
    for x in [90, 1380]:
        text(x + 12, 1040, tr('Локальные файлы узла', 'Local node files'), 20, 'bold')
    for x, title, subtitle in [(120, 'PGDATA', tr('страницы PG', 'PG pages')),
                               (290, 'pg/pg_wal', tr('WAL самого PG', "PG's own WAL")),
                               (460, 'raft/ledger', 'term/index/WAL'),
                               (630, 'raft/wal', tr('принятый WAL', 'committed WAL')),
                               (1030, 'raft/ledger', 'term/index/WAL'),
                               (1200, 'raft/wal', tr('принятый WAL', 'committed WAL')),
                               (1370, 'pg/pg_wal', tr('WAL самого PG', "PG's own WAL")),
                               (1540, 'PGDATA', tr('страницы PG', 'PG pages'))]:
        box(x, 1090, 145, 85, title, [subtitle], fill='store', source='files', title_size=17, line_size=13)
    for x in [530, 1100]:
        path(f'M {x} 863 V 1090', 'wal', width=2)
    for x in [700, 1270]:
        path(f'M {x} 863 V 1090', 'wal', width=2)
        text(550 if x == 700 else 1110, 1020, 'commit → WAL', 16, color=COLORS['wal'])
    # FUSE copies writes into its backing file. Hook mode writes the native file first,
    # notifies the node over IPC, and the node maps/reads that file for WAL payload.
    if mode == 'fuse':
        path('M 120 840 H 85 V 1188 H 362 V 1175', 'wal', width=2)
    else:
        path('M 120 545 H 60 V 1188 H 362 V 1175', 'wal', width=2)
        path('M 435 1133 H 450 V 840 H 425', 'wal', width=2)
    # Read materialized committed WAL, not the uncommitted ledger suffix.
    path('M 1345 1133 H 1355 V 820 H 1375', 'wal', width=2)
    text(110, 1210, tr('term/vote и metadata — отдельные служебные файлы Raft',
                     'term/vote and metadata are separate Raft control files'), 17, color=COLORS['muted'])
    text(1020, 1210, tr('Raft apply ≠ PG redo; pipeline показан на одной standby',
                       'Raft apply ≠ PG redo; one standby pipeline is expanded'), 17, color=COLORS['muted'])

    if mode == 'fuse':
        text(90, 1280, tr(
            'При commit_wait=sync_rep: SyncAcker подключается к native PG walsender по TCP loopback; этот канал свёрнут.',
            'With commit_wait=sync_rep: SyncAcker connects to the native PG walsender over TCP loopback; this channel is collapsed.'), 18)
    else:
        text(90, 1280, tr(
            'При commit_wait=sync_rep: sync_rep_wait_hook → запрос C → NodeWalTracker::async_commit; SyncAcker не создаётся.',
            'With commit_wait=sync_rep: sync_rep_wait_hook → request C → NodeWalTracker::async_commit; no SyncAcker is created.'), 18)

    box(90, 1325, 600, 85, '«utility» pg_raft_initdb',
        [tr('Временный PG → первый физический backup', 'Temporary PG → first physical backup')], source='init')
    box(1000, 1325, 710, 85, '«filesystem» BackupStore',
        ['DirBackupStore · pg_basebackup / restore'], fill='store', source='backup')
    text(55, 1460, tr('Крупные блоки; внутренний алгоритм Raft, детали fsync/ACK и все restart-пути здесь не раскрыты.',
                     'High-level blocks; Raft internals, fsync/ACK details and all restart paths are not expanded here.'), 18)
    text(1745, 1490, f'Source revision: {PIN}', 16, anchor='end', color=COLORS['muted'])
    # Keep connectors visible across the deployment/process frames.
    for connector in list(svg.findall('path')):
        svg.remove(connector)
        svg.append(connector)
    return ET.tostring(svg, encoding='unicode', xml_declaration=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--png', action='store_true', help='Also export PNG with Playwright/Chromium')
    parser.add_argument('--chrome', default='/usr/bin/google-chrome', help='Chromium executable for PNG export')
    args = parser.parse_args()
    outputs = []
    for mode in ['fuse', 'hook']:
        for lang in ['ru', 'en']:
            suffix = '.ru' if lang == 'ru' else ''
            path = OUT / f'architecture-{mode}{suffix}.svg'
            path.write_text(build(mode, lang) + '\n')
            outputs.append(path)
    if args.png:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=args.chrome, headless=True,
                                         args=['--no-sandbox'])
            page = browser.new_page(viewport={'width': 1800, 'height': 1510}, device_scale_factor=1)
            for path in outputs:
                page.goto(path.as_uri())
                page.locator('svg').screenshot(path=str(path.with_suffix('.png')))
            browser.close()
    print(f'Generated {len(outputs)} SVG diagrams' + (' and PNG exports' if args.png else ''))


if __name__ == '__main__':
    main()
