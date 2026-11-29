"""Run from the repository root: streamlit run app.py."""
from pathlib import Path

import streamlit as st

from querymind.agent import QueryMind
from querymind.config import Settings
from querymind.database import compact_schema, discover_schema
from querymind.llm import ModelUnavailable, OllamaModel, check_ollama
from querymind.visualization import create_chart

EXAMPLES = [
    'Which five artists generated the highest revenue?',
    'What are the top ten best-selling tracks by units sold?',
    'Which countries have the highest total sales?',
    'Calculate the average invoice value by country.',
    'Compare monthly revenue across available years.',
    'Who are the top ten customers by total spending?',
    'Which music genres generate the highest revenue?',
    'Which ten albums have the most tracks?',
    'Calculate year-over-year revenue growth.',
]


def main():
    st.set_page_config(page_title='QueryMind · Analytics', page_icon='◈', layout='wide')
    st.markdown('''<style>
    .block-container {max-width:1200px;padding-top:2.5rem;padding-bottom:3rem;}
    h1 {letter-spacing:-.045em;font-weight:750!important;}
    h2,h3 {letter-spacing:-.02em;}
    [data-testid="stSidebar"] {border-right:1px solid #e2e9ec;}
    [data-testid="stMetric"] {background:#f4f7f8;border-radius:10px;padding:1rem;}
    .eyebrow {color:#176b59;font-size:.8rem;font-weight:700;letter-spacing:.12em;}
    .intro {color:#586b76;font-size:1.05rem;max-width:770px;margin-bottom:1.5rem;}
    </style>''', unsafe_allow_html=True)
    try:
        settings = Settings.from_env()
        schema = discover_schema(settings.db_path)
    except Exception as exc:
        st.title('QueryMind')
        st.error(f'Configuration or database error: {exc}')
        st.info('Check .env and the bundled data/Chinook.sqlite file. See README.md for setup.')
        return

    with st.sidebar:
        st.markdown('### ◈ QueryMind')
        st.caption('YOUR LOCAL ANALYTICS WORKSPACE')
        st.divider()
        st.markdown('**Connected database**')
        st.write(Path(settings.db_path).name)
        st.caption(f'SQLite · {len(schema)} tables · read-only')
        with st.expander('Browse database schema'):
            for table, details in schema.items():
                st.write(f'**{table}** · {len(details["columns"])} columns')
            st.code(compact_schema(schema), language='text')
        st.markdown('**Model configuration**')
        model_name = st.text_input('Ollama model', value=settings.model)
        endpoint = st.text_input('Ollama endpoint', value=settings.ollama_url)
        retries = st.slider('Maximum corrections', 0, 2, settings.max_retries)
        st.caption('Use qwen2.5:7b or qwen2.5:14b for more complex questions if your hardware allows.')
        st.divider()
        st.markdown('**Try a business question**')
        example = st.selectbox('Example questions', ['Choose an example…'] + EXAMPLES,
                               label_visibility='collapsed')
        if st.button('Use example', width='stretch', disabled=example not in EXAMPLES):
            st.session_state.question = example
        if st.button('Reset workspace', width='stretch'):
            st.session_state.pop('analysis', None)
            st.session_state.pop('analysis_question', None)
            st.session_state.question = ''
        st.caption('Local educational prototype. Use only databases you are authorized to analyze.')

    settings = Settings(**{**settings.model_dump(), 'model': model_name,
                           'ollama_url': endpoint, 'max_retries': retries})
    st.markdown('<div class="eyebrow">ASK · QUERY · UNDERSTAND</div>', unsafe_allow_html=True)
    st.title('QueryMind')
    st.subheader('Natural Language to SQL Analytics Agent')
    st.markdown('<div class="intro">Turn a business question into a database query, '
                'interactive charts and insights grounded in your data. Powered by a local language model.</div>',
                unsafe_allow_html=True)
    with st.container(border=True):
        st.markdown('#### What would you like to understand?')
        question = st.text_area('Business question', key='question', height=100, max_chars=2000,
                                placeholder='Which five artists generated the highest revenue?',
                                label_visibility='collapsed')
        col, note = st.columns([1, 3])
        run = col.button('Run Analysis', type='primary', width='stretch', disabled=not question.strip())
        note.caption('Chinook music store · Sales, customers, catalog and listening genres')
    if run:
        st.session_state.pop('analysis', None)
        try:
            check_ollama(settings)
            with st.status('Analyzing your question…', expanded=True) as status:
                def progress(node, state):
                    st.write(node.replace('_', ' ').capitalize())
                result = QueryMind(settings, OllamaModel(settings)).run(question, on_update=progress)
                status.update(label='Analysis complete' if result['status'] == 'success' else 'Analysis stopped',
                              state='complete' if result['status'] == 'success' else 'error', expanded=False)
            st.session_state.analysis = result
            st.session_state.analysis_question = question
        except ModelUnavailable as exc:
            st.error(str(exc))
            st.code(f'ollama serve\n# In another terminal:\nollama pull {settings.model}', language='bash')
        except Exception as exc:
            st.error(f'Analysis could not start: {exc}')

    if 'analysis' not in st.session_state:
        st.markdown('### A clear path from question to answer')
        a, b, c = st.columns(3)
        with a:
            st.markdown('**Ask in plain language**')
            st.caption('Explore sales, customers and the music catalog without writing SQL.')
        with b:
            st.markdown('**Inspect every query**')
            st.caption('See generated SQL, validation and up to two correction attempts.')
        with c:
            st.markdown('**Explore the evidence**')
            st.caption('Review tables, charts and verified facts. Export results as CSV.')
        return

    state = st.session_state.analysis
    st.markdown('### Analysis')
    st.write(st.session_state.analysis_question)
    if state['status'] == 'error':
        st.error(state['error'])
    result = state['result']
    columns = st.columns(4)
    columns[0].metric('Returned rows', len(result.rows) if result else '—')
    columns[1].metric('SQL attempts', len(state['attempts']))
    columns[2].metric('SQL execution', f'{result.execution_seconds:.3f}s' if result else '—')
    columns[3].metric('Total response', f'{state["latency"]["total"]:.2f}s')
    if result:
        if result.truncated:
            st.warning(f'Results capped at {len(result.rows)} rows. Chart, summary and CSV use this subset.')
        if not result.rows:
            st.info('No rows matched this question. Try a broader filter or a different date range.')
        st.markdown('#### Analytical summary')
        st.caption(state['insight_mode'])
        for fact in state['insights']:
            st.text(f'• {fact}')  # database content stays plain text
        frame = result.dataframe()
        chart_tab, table_tab = st.tabs(['Visualization', 'Result table'])
        with chart_tab:
            if state['visualization']['kind'] == 'kpi':
                col = state['visualization']['value']
                st.metric(col, frame.iloc[0][col])
            else:
                chart = create_chart(frame, state['visualization'])
                if chart is not None:
                    st.plotly_chart(chart, width='stretch')
                else:
                    st.caption('A table is the clearest view for this result.')
                    st.dataframe(frame, width='stretch', hide_index=True)
        with table_tab:
            st.dataframe(frame, width='stretch', hide_index=True)
        # CSV formula neutralization protects spreadsheet users from untrusted text cells.
        export = frame.copy()
        for col in export.select_dtypes(include=['object', 'string']):
            export[col] = export[col].map(lambda x: "'" + x if isinstance(x, str) and
                                         x.lstrip().startswith(('=', '+', '-', '@')) else x)
        st.download_button('Download results as CSV', export.to_csv(index=False).encode('utf-8'),
                           'querymind-results.csv', 'text/csv')
        st.caption('CSV export neutralizes formula-like text cells for safer spreadsheet viewing.')
    with st.expander('Generated SQL', expanded=True):
        st.code(state['sql'] or '-- No SQL generated', language='sql')
    with st.expander('Execution details'):
        st.write('Validation: ' + ('passed' if state['validated'] else 'not passed'))
        st.write(f"Corrections attempted: {state['retry_count']} / {settings.max_retries}")
        st.write('Correction status: ' + ('recovered' if state['retry_count'] and state['status'] == 'success'
                 else 'not needed' if not state['retry_count'] else 'exhausted or stopped'))
        st.json(state['latency'])
        for i, attempt in enumerate(state['attempts'], 1):
            st.write(f"Attempt {i} · {attempt['phase']}")
            st.code(attempt['sql'] or '-- Structured generation failed', language='sql')
            if attempt['error']:
                st.text(attempt['error'])


if __name__ == '__main__':
    main()
