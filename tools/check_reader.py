"""Exercise the standalone trial as a keyboard reader in offline Chromium.

Playwright is an optional development dependency. Serve only local HTML from an
in-memory origin. GitHub links land on an empty intercepted document so this
checks the exact destination, not the external service or its availability.
"""
import argparse
from pathlib import Path
import re
from urllib.parse import quote, urljoin

from portal import core, project_site
from portal.behavior_page import LABELS

BASE = 'https://reader.invalid/'
FOCUS = """() => {
  const a = document.activeElement, r = a.getBoundingClientRect(), s = getComputedStyle(a);
  return {href: a.href, visible: a.matches(':focus-visible') && s.visibility === 'visible'
    && Number(s.opacity) > 0 && s.outlineStyle !== 'none' && parseFloat(s.outlineWidth) > 0
    && s.outlineColor !== 'rgba(0, 0, 0, 0)' && r.width > 0 && r.height > 0
    && r.top < innerHeight && r.bottom > 0 && r.left >= 0 && r.right <= innerWidth};
}"""


class CheckFailed(Exception):
    """Only fixed diagnostic labels may be printed."""


def check(condition, label):
    if not condition:
        raise CheckFailed(label)


def fits(page):
    check(page.evaluate('document.documentElement.scrollWidth <= innerWidth'), 'horizontal overflow')


def follow(page, href):
    destination = urljoin(page.url, href)
    for n in range(1, 65):
        page.keyboard.press('Tab')
        focus = page.evaluate(FOCUS)
        check(focus['visible'], 'missing or obscured keyboard focus')
        if focus.get('href') == destination:
            page.keyboard.press('Enter')
            page.wait_for_url(destination)
            fits(page)
            return n
    raise CheckFailed('destination unreachable by Tab')


def visible(page, selector, *values):
    node = page.locator(selector)
    check(node.is_visible(), 'missing visible content')
    text = ' '.join(node.inner_text().split())
    check(text and all(' '.join(v.split()) in text for v in values), 'visible text differs from record')
    return text


def cases(page, record):
    anchor = record['behavior_anchor']
    check(re.fullmatch(r'fn-[0-9a-f]{20}', anchor), 'invalid test anchor')
    check([c['control'] for c in record['cases']] == [False, True], 'missing control')
    for case in record['cases']:
        suffix = core.sha(core.encode(case['id']))[:16]
        row = '#' + anchor + '-' + suffix
        visible(page, row, case['id'], case['input'], case['expected'], LABELS[case['outcome']])
        check(page.locator(row + ' .control').is_visible() == case['control'], 'wrong control label')


def journey(page, pin, record, paired):
    key, ident = pin['id'], record['id']
    prefix = 'answer-' if paired else 'question-'
    path = key + '/' + prefix + ident + '.html'
    source = record['source'] if paired else record
    span = f"#L{source['line']}"
    if paired or source['end'] != source['line']:
        span += f"-L{source['end']}"
    url = f"https://github.com/{pin['repo']}/blob/{pin['commit']}/{quote(source['path'])}{span}"
    page.goto(BASE + 'index.html')
    fits(page)
    question = visible(page, f'a[href="{path}"]')
    tabs = dict(directory=follow(page, path))
    visible(page, 'h1', question)
    visible(page, 'main', pin['commit'], pin['tag'])
    if paired:
        check(record['project'] == pin and source['url'] == url, 'answer revision mismatch')
        visible(page, 'h1', record['question'])
        visible(page, '.verdict', record['answer'])
        visible(page, '.boundary', record['limit'])
    else:
        visible(page, '.verdict', source['observation']['claim'])
        visible(page, '.boundary', source['observation']['limit'])
        visible(page, '#gap', 'No runtime test')
        if source['language'] == 'c':
            visible(page, 'main', 'did not compile or run C code')

    # Restart at the same question for each independent one-link route.
    tabs['source'] = follow(page, url)
    page.goto(BASE + path)
    tabs['history'] = follow(page, 'history.html')
    visible(page, 'h1', 'Release history')
    visible(page, 'main', pin['commit'], pin['tag'], question)
    visible(page, 'a[href$="/evidence/milestone-4b.json"]')
    page.goto(BASE + path)
    if paired:
        tabs['tests'] = follow(page, 'behavior.html#' + record['behavior_anchor'])
        cases(page, record)
        page.goto(BASE + path)
    tabs['replay'] = follow(page, '#verify')
    expected = (record['replay'] if paired else
                f'python3 -m portal projects verify --project {key} --git ../{key} --report report.json '
                f'--registry data/onboarding/projects --id {ident}')
    check(visible(page, '#verify .recipe') == expected, 'wrong replay instruction')
    return tabs


def trial(browser, files, items, width, scripts):
    def intercept(route):
        url = route.request.url
        path = url.removeprefix(BASE)
        if url.startswith(BASE) and path.endswith('.html') and path in files:
            route.fulfill(content_type='text/html', body=files[path])
        elif url.startswith('https://github.com/'):
            route.fulfill(content_type='text/html', body='<title>Intercepted source</title>')
        else:
            route.abort()

    context = browser.new_context(offline=True, service_workers='block', java_script_enabled=scripts,
                                  viewport=dict(width=width, height=800))
    try:
        context.route('**/*', intercept)
        page = context.new_page()
        page.set_default_timeout(3000)
        return dict(width=width, javascript=scripts,
                    tabs=[journey(page, *item) for item in items])
    finally:
        context.close()


def run(args):
    from playwright.sync_api import sync_playwright
    files = core._read_tree(args.site, project_site.FORMAT)
    digest = core.sha(files['SHA256SUMS'])
    check(args.expected is None or args.expected == digest, 'wrong publication')
    catalog = core.decode(files['catalog.json'])
    items = []
    for key, project in sorted(catalog['projects'].items()):
        report = core.decode(files[key + '/report.json'])
        pin = report['project']
        ident = catalog['observations'][key]
        call, = (row for row in report['release']['calls'] if row['id'] == ident)
        check(pin == project['project'] and pin['id'] == key and pin['commit'] == report['release']['commit'],
              'wrong source revision')
        items.append((pin, call, False))
        for name in sorted(project['files']):
            if re.fullmatch(r'answer-[0-9a-f]{64}\.json', name):
                items.append((pin, core.decode(files[key + '/' + name]), True))
    check(len(items) == 3 and sum(item[2] for item in items) == 1, 'incomplete onboarding questions')
    with sync_playwright() as driver:
        browser = driver.chromium.launch(executable_path=args.chromium, args=['--disable-gpu'])
        runs = [trial(browser, files, items, width, scripts)
                for scripts in (False, True) for width in (360, 1280)]
        version = browser.version
        browser.close()
    return dict(manifest_sha256=digest, chromium=version, runs=runs,
                questions=[core.sha(core.encode(row)) for _, row, _ in items],
                links=dict(answer=0, gap=0, tests=1, source=1, history=1, replay=1))


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, 'Invalid arguments. See --help.\n')


if __name__ == '__main__':
    parser = Parser(description=__doc__)
    parser.add_argument('--site', type=Path, required=True)
    parser.add_argument('--expected', help='Retained SHA-256 of the standalone SHA256SUMS')
    parser.add_argument('--chromium', help='Local Chromium executable, defaults to Playwright Chromium')
    try:
        print(core.encode(run(parser.parse_args())).decode().rstrip())
    except CheckFailed as exc:
        raise SystemExit(str(exc)) from None
    except ImportError:
        raise SystemExit('Install Playwright for the optional Chromium check') from None
    except Exception:
        # Browser errors can carry local paths, URLs, page text or executable arguments.
        raise SystemExit('Reader check could not complete. Check the local site and browser installation.') from None
