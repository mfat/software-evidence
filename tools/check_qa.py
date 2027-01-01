"""Open checked QA pages with scripting disabled at two widths, entirely offline."""
import argparse
from pathlib import Path

from portal import core
from tools.check_reader_privacy import check


def check_sources(page, answers):
    """Validate one source block per range and the local links for every claim."""
    sources, references = {}, {}
    for i, answer in enumerate(answers, 1):
        for j, claim in enumerate(answer['claims'], 1):
            ids = set()
            for ref in claim['citations']:
                key = ref['path'], ref['blob'], ref['start'], ref['end']
                if key not in sources:
                    sources[key] = (f'src-{len(sources)+1}', ref['text'])
                ids.add(sources[key][0])
            references[f'claim-{i}-{j}'] = sorted(ids)
    actual = page.locator('section[id^="claim-"]').evaluate_all("""nodes => Object.fromEntries(
        nodes.map(n => [n.id, Array.from(n.querySelectorAll('.source, a.reuse'),
            item => item.id || item.hash.slice(1)).sort()]))""")
    core.require(actual == references, 'Citation missing or linked to the wrong claim')
    texts = page.locator('.source pre').all_text_contents()
    # HTML normalizes line endings and strips one initial newline in a pre.
    def displayed(text):
        return text.replace('\r\n', '\n').replace('\r', '\n').removeprefix('\n')
    core.require(texts == [displayed(text) for _, text in sources.values()],
                 'Repeated, missing or changed excerpt')
    expected = [f'#checks-{i}' for i, a in enumerate(answers, 1)
                if a['outside_sites'] or any(s['outside_citations'] for s in a['searches'])]
    badges = page.locator('a[href^="#checks-"]').evaluate_all('nodes => nodes.map(n => n.hash)')
    core.require(badges == expected, 'Extra match indicator mismatch')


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
                if page.locator('nav[aria-label="Review priorities"]').count():
                    check_sources(page, report['answers'])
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
