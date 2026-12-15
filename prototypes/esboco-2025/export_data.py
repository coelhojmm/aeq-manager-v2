import json, sys
from pathlib import Path
sys.path.insert(0, 'scripts')
import build_verification_sheet as bvs
import evaluate_department_criteria as ev
from aeq.eta_table import load_eta_table
from aeq.extraction.labquality import parse_pdf

pdfs = sorted(Path('/tmp/aeqpdf_named').glob('*.pdf'))
eta = load_eta_table(sorted(ev.ETA_DIR.glob('eta_limites_*.csv'))[-1])
rows, problems = ev.evaluate(pdfs, eta)
H = [h for h, _ in ev.HEADERS]
amap = bvs.load_map()
names = {r['codigo_edeia']: r['nota'] for r in amap.values() if r['codigo_edeia']}
# verification status per (round, analyte, sample)
bvs.ANALYTE_MAP.update(amap)
V = {n: i for i, (n, _) in enumerate(bvs.HEADERS)}
ver = {}
hist = {}
order = {}
for p in pdfs:
    rep = parse_pdf(p)
    for r in bvs._rows(rep):
        ver[(rep.current_round_label, r[V['Analito (PDF)']], r[V['Amostra']])] = (
            r[V['Verificação diff%']], r[V['Verificação z (SD do grupo)']], r[V['Unidade']], r[V['Grupo do método']])
    rnk = (rep.year, rep.round_number)
    for pg in rep.pages:
        code = amap.get(pg.analyte_literal, {}).get('codigo_edeia')
        if not code:
            continue
        for h in pg.history:
            key = (code, h.round_label, h.sample_label)
            if key not in order or order[key] <= rnk:
                order[key] = rnk
                hist[key] = h
def num(x):
    if x in (None, '-', ''): return None
    try: return float(str(x).replace('%', ''))
    except ValueError: return None
res = []
for row in rows:
    d = dict(zip(H, row))
    v = ver.get((d['Ronda'], d['Analito (PDF)'], d['Amostra']), (None,)*4)
    res.append(dict(prog=d['Cod Core'], rnd=d['Ronda'], code=d['Código Edeia'], name=names.get(d['Código Edeia'], d['Analito (PDF)']),
        pdfName=d['Analito (PDF)'], sample=d['Amostra'], target=d['Alvo (x)'], result=d['Resultado lab'], unit=v[2], group=v[3],
        bias=num(d['BIAS% (diff% publ.)']), z=num(d['SDI (z publ.)']), n=d['n grupo'], eta=num(d['ETa%']),
        etaSrc=(d['Fonte do ETa'] or '')[:60], etaNote=d['Nota ETa'] or '', outcome=d['Resultado (critério do departamento)'],
        why=d['Justificação'], page=d['Pág.'], vDiff=v[0], vZ=v[1]))
H2 = {}
for (code, rnd, s), h in hist.items():
    H2.setdefault(code, []).append(dict(rnd=rnd, sample=s, bias=num(h.diff_pct_literal), z=num(h.z_literal)))
for k in H2: H2[k].sort(key=lambda x: (tuple(int(t) for t in x['rnd'].split('/')), x['sample']))
json.dump(dict(results=res, history=H2, etaFile=eta.file_name, etaSha=eta.sha256[:12], nPdf=len(pdfs)), open('/tmp/proto/data.json', 'w'), ensure_ascii=False)
print(len(res), sum(len(v) for v in H2.values()), problems)
from collections import Counter
print(Counter(r['vDiff'] for r in res)); print(Counter(r['vZ'][:20] if r['vZ'] else None for r in res))
print(res[0])
