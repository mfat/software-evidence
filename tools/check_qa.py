"""Open checked QA pages with scripting disabled at two widths, entirely offline."""
import argparse
from pathlib import Path

from portal import core
from tools.check_reader_privacy import check


def main():
    from playwright.sync_api import sync_playwright
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sites', type=Path, nargs='+')
    parser.add_argument('--chromium')
    args = parser.parse_args()
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=args.chromium)
        page = browser.new_page(java_script_enabled=False, offline=True)
        network, flagged = [], 0
        page.on('request', lambda r: network.append(r) if not r.url.startswith('file:') else None)
        for site in args.sites:
            path = site/'index.html'
            report = core.read(site/'report.json')
            for file in (path, site/'report.json'):
                try:
                    check(file.read_bytes())
                except ValueError:
                    flagged += 1
            page.goto(path.resolve().as_uri())
            if 'assignment' in report:
                plan = report['assignment']
                expected = len(plan['groups']) + len(plan['brief']['request']['questions'])
                expected += sum(len(r['discovery']['findings']) for r in report['readers'])
            else:
                expected = len(report['answers'])
            core.require(page.locator('article').count() == expected, 'Missing cards')
            core.require(page.locator('a[href^="#"]').evaluate_all(
                '(links) => links.every(a => document.getElementById(a.hash.slice(1)))'),
                'Broken internal link')
            core.require(not page.locator('script,form,iframe,object').count(), 'Active content')
            core.require(page.locator('a[href="report.json"]').count() == 1, 'Missing JSON link')
            for width in (360, 1280):
                page.set_viewport_size(dict(width=width, height=800))
                for expanded in (False, True):
                    page.locator('details').evaluate_all('(nodes, v) => nodes.forEach(n => n.open=v)', expanded)
                    core.require(page.evaluate('document.documentElement.scrollWidth <= innerWidth'),
                                 'Page overflow')
        browser.close()
        core.require(not network, 'Unexpected network request')
    print('Offline layout passed for', len(args.sites), 'reports')
    if flagged:
        raise SystemExit(f'Privacy review required for {flagged} files. Inspect locally.')


if __name__ == '__main__':
    main()
