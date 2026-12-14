from html import escape
from playwright.sync_api import sync_playwright
from app.filler import JS
from app.matching import build_plan


def test_question_cards_with_indirect_labels():
    labels = ['Full name','Email or phone','Email','المدينة','Education','Skills',
              'Date of birth','Home address','Expected salary (EGP)','Earliest start date']
    html = ''.join(f'<div role="listitem"><div id="q{i}" role="heading">'
                   f'<span>{escape(title)}</span><span> *</span></div>'
                   f'<div id="help{i}">Your answer</div>'
                   f'<input aria-labelledby="q{i} help{i}" aria-required="true"></div>'
                   for i, title in enumerate(labels))
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.set_content(html + '<span id="extra">About me</span><textarea aria-labelledby="extra"></textarea>')
        fields = page.evaluate(JS)
        assert [f['label'] for f in fields] == labels + ['About me']
        profile = dict(full_name='Nour Hassan', phone='+1 202 555 0148',email='nour@example.org',
                       city='Cairo',education='BSc',skills='Python',experience='Data Analyst')
        plan = build_plan(fields[:10], profile, {})
        assert [r['value'] for r in plan] == ['Nour Hassan','+12025550148','nour@example.org',
                                               'Cairo','BSc','Python',None,None,None,None]
        for row in plan:
            if row['value']:
                page.locator('[data-fillo="' + row['field_id'][2:] + '"]').fill(row['value'])
        assert page.locator("input").evaluate_all("els => els.map(e=>e.value)") == [r['value'] or '' for r in plan]
        browser.close()
