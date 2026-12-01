"""Teste opcional: python tests/benchmark_performance.py caminho/do/corpus.txt --repeat 10"""
import sys,time,json,argparse,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
from core import Project,import_corpus,export_table
from app import MainWindow

parser=argparse.ArgumentParser(description='Benchmark local sem modificar o corpus original.')
parser.add_argument('corpus',type=Path);parser.add_argument('--repeat',type=int,default=10);parser.add_argument('--output',type=Path,default=Path('benchmark_results.json'))
args=parser.parse_args()
if args.repeat<1:parser.error('--repeat deve ser positivo')
metrics={}
def measure(label,fn):
    start=time.perf_counter();result=fn();metrics[label]=round(time.perf_counter()-start,6);return result
cols,rows=measure('import_s',lambda:import_corpus(args.corpus))
metrics.update(source_bytes=args.corpus.stat().st_size,texts=len(rows),max_text_characters=max((len(r['Texto']) for r in rows),default=0))
app=QApplication.instance() or QApplication([]);w=MainWindow(check_recovery=False);w.timer.stop();w.show()
w.project=Project();w.project.data.update(columns=cols,rows=rows)
measure('table_render_s',lambda:(w.refresh(),app.processEvents()))
with tempfile.TemporaryDirectory() as d:
    path=Path(d)/'roundtrip.txt';export_table(path,cols,rows);c2,r2=import_corpus(path)
    assert c2==cols and r2==[{c:r.get(c,'') for c in cols} for r in rows]
    metrics['full_text_roundtrip_verified']=True
    extended=[dict(r,ID=f"{r['ID']}-r{i}") for i in range(args.repeat) for r in rows]
    path=Path(d)/'stress.txt';export_table(path,cols,extended);metrics['stress_file_bytes']=path.stat().st_size
    c2,r2=measure('stress_import_s',lambda:import_corpus(path))
    metrics['stress_texts']=len(r2);metrics['stress_characters']=sum(len(r['Texto']) for r in r2)
    w.project=Project();w.project.data.update(columns=c2,rows=r2)
    measure('stress_table_render_s',lambda:(w.refresh(),app.processEvents()))
    pulses=[];timer=QTimer();timer.timeout.connect(lambda:pulses.append(time.monotonic()));timer.start(20)
    start=time.perf_counter();w.nav.setCurrentRow(1)
    while w.jobs:app.processEvents();time.sleep(.002)
    app.processEvents();timer.stop()
    metrics['stress_count_and_vocab_s']=round(time.perf_counter()-start,6);metrics['ui_heartbeat_events']=len(pulses)
w.dirty=False;w.close()
args.output.write_text(json.dumps(metrics,indent=2,ensure_ascii=False),encoding='utf-8')
print(json.dumps(metrics,indent=2,ensure_ascii=False))
