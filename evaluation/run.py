"""Run `python -m evaluation.run --validate-only` before a real-model evaluation."""
import argparse
import hashlib
import importlib.metadata
import json
import platform
import sqlite3
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import plotly.express as px

from evaluation.compare import results_equal
from querymind.agent import QueryMind
from querymind.config import ROOT, Settings
from querymind.database import execute_query
from querymind.llm import OllamaModel, check_ollama


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_benchmark(path=ROOT / 'evaluation/benchmark.json'):
    return json.loads(Path(path).read_text())


def validate_references(settings, benchmark):
    results = {}
    for case in benchmark['questions']:
        result = execute_query(settings.db_path, case['reference_sql'], 10000, settings.query_timeout)
        if result.truncated:
            raise ValueError(f"Reference {case['id']} exceeds evaluation row limit")
        results[case['id']] = result
    return results


def summarize(records):
    frame = pd.DataFrame(records)
    summary = []
    for configuration in ('baseline', 'querymind'):
        for difficulty in ('all', 'easy', 'medium', 'hard'):
            subset = frame[frame.configuration == configuration]
            if difficulty != 'all':
                subset = subset[subset.difficulty == difficulty]
            if subset.empty:
                continue
            eligible = subset[subset.initial_sql_error]
            summary.append({
                'configuration': configuration, 'difficulty': difficulty, 'questions': len(subset),
                'execution_success_rate': float(subset.execution_success.mean()),
                'execution_accuracy': float(subset.accurate.mean()),
                'first_attempt_accuracy': float(subset.first_accurate.mean()),
                'correction_eligible': len(eligible),
                'error_correction_success_rate': float(eligible.execution_success.mean())
                    if len(eligible) and configuration == 'querymind' else None,
                'error_correction_accuracy': float(eligible.accurate.mean())
                    if len(eligible) and configuration == 'querymind' else None,
                'mean_latency_seconds': float(subset.latency_seconds.mean()),
                'median_latency_seconds': float(subset.latency_seconds.median()),
                'average_retries': float(subset.retries.mean()),
                'rejection_rate': float(subset.rejected.mean()),
            })
    return summary


def evaluate(settings, benchmark, references, model_factory=OllamaModel, repeats=1):
    records = []
    for repeat in range(repeats):
        for i, case in enumerate(benchmark['questions']):
            # Counterbalance execution order to reduce systematic warm-cache bias.
            configurations = [('baseline', 0), ('querymind', 2)]
            if (i + repeat) % 2:
                configurations.reverse()
            for configuration, retries in configurations:
                config = settings.model_copy(update={'max_retries': retries, 'max_rows': 10000})
                state = QueryMind(config, model_factory(config), analyze=False).run(case['question'])
                attempts = state['attempts']
                first = attempts[0] if attempts else {}
                expected = references[case['id']]
                records.append({
                    'id': case['id'], 'repeat': repeat, 'question': case['question'],
                    'difficulty': case['difficulty'], 'category': case['category'],
                    'configuration': configuration, 'sql': state['sql'],
                    'execution_success': state['status'] == 'success',
                    'accurate': results_equal(state['result'], expected, case['order_matters']),
                    'first_accurate': results_equal(first.get('result'), expected, case['order_matters']),
                    'initial_sql_error': first.get('phase') in ('validation', 'execution'),
                    'retries': state['retry_count'], 'latency_seconds': state['latency']['total'],
                    'rejected': any(a['phase'] == 'validation' or
                        'not authorized' in a['error'].lower() or 'prohibited' in a['error'].lower()
                        for a in attempts),
                    'truncated': bool(state['result'] and state['result'].truncated),
                    'error': state['error'],
                    'attempts': [{k: v for k, v in a.items() if k != 'result'} for a in attempts],
                })
                print(f"{repeat+1} {case['id']} {configuration}: "
                      f"executed={records[-1]['execution_success']} accurate={records[-1]['accurate']}",
                      flush=True)
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--validate-only', action='store_true')
    parser.add_argument('--output', type=Path, default=ROOT / 'evaluation/results')
    parser.add_argument('--repeats', type=int, default=1)
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error('--repeats must be positive')
    settings, benchmark = Settings.from_env(), load_benchmark()
    references = validate_references(settings, benchmark)
    print(f"Validated {len(references)} reference queries on the configured database.")
    if args.validate_only:
        return
    model_info = check_ollama(settings)
    model = OllamaModel(settings)
    # Warm the model once; no reference SQL/results are sent to it.
    model.generate_sql('Return the number one.', 'No tables needed.')
    records = evaluate(settings, benchmark, references, repeats=args.repeats)
    summary = summarize(records)
    try:
        commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    except subprocess.CalledProcessError:
        commit = None
    metadata = {
        'timestamp_utc': datetime.now(timezone.utc).isoformat(),
        'settings': settings.model_dump(mode='json'), 'model': model_info,
        'benchmark_version': benchmark['version'], 'database_version': benchmark['dataset'],
        'benchmark_sha256': sha256(ROOT / 'evaluation/benchmark.json'),
        'database_sha256': sha256(settings.db_path), 'git_commit': commit,
        'python': platform.python_version(), 'platform': platform.platform(),
        'sqlite': sqlite3.sqlite_version, 'repeats': args.repeats,
        'packages': {name: importlib.metadata.version(name) for name in
                     ['langgraph','langchain-ollama','langchain-core','sqlglot','pandas']},
        'comparison': {'rtol': 1e-5, 'atol': 1e-6, 'column_order_matters': True},
        'latency_scope': 'Schema discovery through SQL and chart selection; excludes insight LLM calls.',
        'protocol': 'Independent calls; identical model/prompt/schema/seed; alternating configuration order; one warmup.',
        'evaluation_max_rows': 10000, 'configuration_retries': {'baseline': 0, 'querymind': 2},
    }
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / 'results.json').write_text(json.dumps(
        {'metadata': metadata, 'summary': summary, 'records': records}, indent=2) + '\n')
    csv_records = [{**r, 'attempts': json.dumps(r['attempts'])} for r in records]
    pd.DataFrame(csv_records).to_csv(args.output / 'results.csv', index=False)
    pd.DataFrame(summary).to_csv(args.output / 'summary.csv', index=False)
    chart = px.bar(pd.DataFrame(summary), x='difficulty', y='execution_accuracy',
                   color='configuration', barmode='group', range_y=[0,1],
                   title='SQL result accuracy on Chinook', template='plotly_white')
    chart.write_html(args.output / 'comparison.html', include_plotlyjs=True)
    print(f"Saved measured results to {args.output}")


if __name__ == '__main__':
    main()
