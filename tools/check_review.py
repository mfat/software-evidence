"""Optional offline Chromium smoke check for verified review sites."""

import argparse
from pathlib import Path

from portal import core, project_site
from tools.check_reader import check, fits, visible


def exercise(page, site, project, script):
    errors = []
    page.on('pageerror', lambda _: errors.append('script'))
    page.on('console', lambda m: errors.append('console') if m.type == 'error' else None)
    report = core.read(site / project / 'report.json')
    profile = report['review']['profile']
    page.goto((site / project / 'review.html').resolve().as_uri())
    fits(page)
    if not profile.get('features'):
        graph = report['review']['graph']
        if graph.get('wrappers'):
            page.locator('#wrappers > summary').click()
            dest = page.locator('#wrappers a[href^="#op-"]').first.get_attribute('href')
            check(page.locator(dest).count() == 1, 'wrapper destination missing')
            fits(page)
        if not any(graph['reverse']):
            check(page.locator('#paths').count() == 1, 'missing fallback navigation')
            check(not errors, 'browser errors')
            return
        return navigate(page, errors)
    visible(page, '.goal', profile['goal'])
    if script:
        page.fill('#query', profile['features'][0]['title'])
        page.locator('#list a').first.focus()
        page.keyboard.press('Enter')
    else:
        page.locator('details.feature summary').first.click()
    page.locator('#flow-0[open]').wait_for(state='attached')
    fits(page)
    visible(page, '#flow-0', 'No workflow run verified', profile['features'][0]['criteria'][0])
    if project == 'sshpilot':
        visible(page, '#flow-0', 'test_pane_transfer_toasts_translate_and_preserve_payloads')
        if script:
            page.fill('#query', 'on upload clicked')
            page.select_option('#kind', 'functions')
            page.locator('#list a').filter(has_text='FilePane._on_upload_clicked').first.click()
            page.locator('#detail a[href*="test_file_manager_ui_i18n.py#L224"]').wait_for()
    if script:
        page.locator('#gaps').click()
        page.locator('#list a').first.focus()
        page.keyboard.press('Enter')
        page.wait_for_url('**#event-*')
        page.locator('#detail').wait_for(state='visible')
        fits(page)
        page.locator('#editor summary').click()
        page.fill('#goal', 'Test draft only')
        with page.expect_download() as saved:
            page.locator('#save').click()
        check(saved.value.suggested_filename == project + '.json', 'unexpected draft name')
        check(
            core.read(saved.value.path()) == dict(profile, goal='Test draft only'),
            'draft content differs',
        )
        visible(page, '.goal', profile['goal'])
    navigate(page, errors)


def navigate(page, errors):
    # Use actual links in both script modes, including nested collapsed details.
    link = page.locator('#paths details[id^="trigger-"] a[href^="#op-"]').first
    link.locator('xpath=ancestor::details[2]/summary').click()
    link.locator('xpath=ancestor::details[1]/summary').click()
    dest = link.get_attribute('href')
    link.click()
    page.locator(dest + ' > summary').wait_for(state='visible')
    fits(page)
    if not page.locator(dest).evaluate('(n) => n.open'):
        page.locator(dest + ' > summary').click()
    back = page.locator(dest + ' a[href^="#trigger-"]').first
    trigger = back.get_attribute('href')
    back.click()
    page.locator(trigger + ' > summary').wait_for(state='visible')
    fits(page)
    check(not errors, 'browser errors')


def main():
    from playwright.sync_api import sync_playwright

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--site', type=Path, required=True)
    parser.add_argument('--chromium')
    args = parser.parse_args()
    reports = project_site.read_site(args.site)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=args.chromium)
        for width in (360, 1280):
            for script in (True, False):
                for project in sorted(reports):
                    check('review' in reports[project], 'missing review')
                    page = browser.new_page(
                        viewport={'width': width, 'height': 850},
                        java_script_enabled=script,
                        offline=True,
                    )
                    try:
                        exercise(page, args.site, project, script)
                        print(project, width, 'scripts' if script else 'no scripts', 'OK', flush=True)
                    finally:
                        page.close()
        browser.close()


if __name__ == '__main__':
    main()
