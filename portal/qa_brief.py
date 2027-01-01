"""A compact JSON digest of one checked review, sized for another program to read whole."""
SCHEMA = 'software-evidence/qa-brief/1'
CAUTION = ('Every quoted line was matched to the pinned commit. Meaning is only as good as the '
           'recorded reviews. A statement marked unreviewed is the AI scanner’s word. Nothing here proves '
           'absence, runtime behavior or safety. Replay before relying on it.')


def brief(report):
    req, second = report['request'], report.get('second')
    rows = []
    kind = report['agent'].get('kind', 'model')
    written = {'model': 'ai_scanner', 'none': 'none_static_scanners_only'}.get(kind, 'person_self_declared')
    for i, (q, a) in enumerate(zip(req['questions'], report['answers'], strict=True)):
        other = second['answers'][i] if second else None
        statements = []
        for j, c in enumerate(a['claims']):
            row = dict(text=c['answer'], source=written, meaning=c['meaning'],
                       scanner_call_sites_on_cited_lines=c.get('scanner_call_sites', 0),
                       lines=[f'{r["path"]}:{r["start"]}-{r["end"]}' for r in c['citations']])
            if 'reviewer' in c:
                row['reviews'] = [dict(reviewer=c['reviewer'], verdict=c.get('first_verdict', c['meaning']),
                                       reason=c['reason'])] + [
                    dict(reviewer=r['reviewer'], verdict=r['verdict'], reason=r['reason'])
                    for r in c.get('more_reviews', ())]
            if other:
                row['second_reader_same_lines'] = [other['claims'][k]['answer'] for k in other['overlaps'][j]]
            statements.append(row)
        entry = dict(id=q['id'], question=q['question'], status=a['status'], result=a['result'],
                     limits=a['limits'], statements=statements,
                     uncited_own_code=dict(
                         calls=a.get('outside_own_sites', 0),
                         search_patterns=sum(bool(s.get('outside_own_files')) for s in a['searches'])),
                     uncited_calls_total=a['outside_sites'])
        if a['rejected_claims']:
            entry['withheld_statements'] = a['rejected_claims']
        if other:
            entry['second_reader_status'] = other['status']
            entry['second_reader_only'] = [other['claims'][k]['answer'] for k in other['only']]
        rows.append(entry)
    result = dict(schema=SCHEMA, caution=CAUTION, repo=req['repo'], tag=req['tag'], commit=req['commit'],
                  request_sha256=req['request_sha256'], response_sha256=report['response_sha256'],
                  reader=dict(report['agent'], kind=kind), counts=report['counts'],
                  sources=dict(statements=written, uncited_own_code='static_scanner',
                               reviews='each review names its reviewer and kind'), judgments=report.get('judgments', {}),
                  files=report['files'], skipped_files=len(report['skipped']), questions=rows,
                  replay='python3 -m portal qa check response.json --request request.json --git CLONE')
    if second:
        result['second_reader'] = dict(second['agent'], kind=second['agent'].get('kind', 'model'))
    if len(report.get('others', ())) > 1:
        result['other_readers'] = [dict(o['agent'], kind=o['agent'].get('kind', 'model')) for o in report['others']]
    if 'scanners' in report:
        result['scanners'] = [dict(name=r['name'], enabled=r['enabled'], files=r['files'], call_sites=r['call_sites'])
                              for r in report['scanners']]
    if 'reported' in report:
        from . import qa_reported
        # Reported by an AI scanner or a person. The tool checked only that each line exists and reads as quoted.
        result['reported_call_sites'] = qa_reported.brief(report['reported'])
        result['sources']['reported_call_sites'] = 'each names its reporter. ' + qa_reported.CHECKED
    if 'tool' in report:
        result['tool'] = report['tool']
    if 'runtime' in report:
        from . import runtime
        result['runtime_scanners'] = runtime.brief(report['runtime'])
    if 'reviewers' in report:
        result['reviewers'] = report['reviewers']
    if 'comparison' in report:
        result['newer_release'] = dict(report['comparison'],
                                       differs=report['comparison']['commit'] != req['commit'])
    return result
