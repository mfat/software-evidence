"""Summarize two checked QA runs on the same requests. No inference from shared unknowns."""
import argparse
from collections import Counter
from pathlib import Path
from portal import core, qa_check
from tools.qa_trial import ROOT


def spans(answer):
    return {(r['path'], r['start'], r['end']) for c in answer['claims'] for r in c['citations']}


def compare(a, b):
    core.require(a['request'] == b['request'], 'Different requests')
    totals = Counter()
    for first, second in zip(a['answers'], b['answers'], strict=True):
        core.require(first['id'] == second['id'], 'Different questions')
        totals['questions'] += 1
        x, y = first['status'], second['status']
        totals['same_status'] += int(x == y)
        totals['both_unsure'] += int(x == y == 'unsure')
        totals['both_found'] += int(x == y == 'found')
        totals['either_answered'] += int(x != 'unsure' or y != 'unsure')
        totals['same_span_questions'] += int(bool(spans(first) & spans(second)))
    return dict(totals)


def decisions(path, selected):
    lines = [r.split('\t') for r in selected.read_text().splitlines()]
    result = {}
    for row in path.read_text().splitlines():
        num, verdict, reason = row.split('\t')
        core.require(1 <= int(num) <= len(lines), 'Invalid row reference')
        key, q, _, answer = lines[int(num)-1]
        core.require((key, q, answer) not in result, 'Duplicate assessment')
        result[key, q, answer] = (verdict, reason)
    return result


def audit(a, key, judgments, reviewer):
    rows = []
    for answer in a['answers']:
        for c in answer['claims']:
            verdict = judgments.pop((key, answer['id'], c['answer']), None)
            if verdict:
                rows.append(dict(id=c['id'], verdict=verdict[0], reason=verdict[1]))
    if rows:
        review = dict(reviewer=reviewer, request_sha256=a['request']['request_sha256'],
                      response_sha256=a['response_sha256'], decisions=rows)
        qa_check.adjudicate(a, review)
    return dict(Counter(c['meaning'] for answer in a['answers'] for c in answer['claims']))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('first', type=Path)
    parser.add_argument('second', type=Path)
    parser.add_argument('--judgments', type=Path)
    parser.add_argument('--reviewer', default='Second reader')
    args = parser.parse_args()
    judgments = decisions(args.judgments, ROOT/'reader.tsv') if args.judgments else {}
    results = []
    for p in core.read(ROOT/'pins.json'):
        key = p['repo'].split('/')[1]
        a, b = (core.read(directory/key/'checked.json') for directory in (args.first, args.second))
        core.require(a['request']['commit'] == p['commit'] and a['request']['repo'] == p['repo'],
                     'Wrong trial source')
        results.append(dict(repo=p['repo'], group=p['group'], agreement=compare(a, b),
                            judgments=audit(a, key, judgments, args.reviewer)))
    core.require(not judgments, 'Review decisions did not match replayed claims')
    print(core.encode(results).decode(), end='')


if __name__ == '__main__':
    main()
