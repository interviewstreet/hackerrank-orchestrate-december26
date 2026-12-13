"""Build the local transcript from supplied history and reviewed closed exports only."""
from pathlib import Path as P
import io,re,zipfile,sys,json
root=P('agent-trace')
participant='agent-trace/claude/participant-supplied-log.txt'
with zipfile.ZipFile('submission/chat_transcript.zip') as supplied:
    prior=supplied.read('log.txt').decode('utf-8-sig')
    with zipfile.ZipFile(io.BytesIO(supplied.read('agent-trace.zip'))) as z:
        original=z.read(participant)
staged=P(participant)
staged.parent.mkdir(parents=True,exist_ok=True)
if not staged.exists():staged.write_bytes(original)
assert staged.read_bytes()==original
def check(b):
    if re.search(rb'AIza[\w-]{35}|sk-[\w-]{28,}|-----BEGIN \w+ PRIVATE KEY|ghp_[a-zA-Z0-9]{32,}|Bearer [a-zA-Z0-9_\-]{25,}|[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}',b):raise ValueError('Review private strings before packaging')
def archive(name,items):
    with zipfile.ZipFile(name,'x',zipfile.ZIP_DEFLATED) as z:
        for k,b in items.items():z.writestr(k,b)
    with zipfile.ZipFile(name) as z:assert z.testzip() is None and set(z.namelist())==set(items)
files={participant:original}
for p in (root/'codex').glob('rollout-*.jsonl'):
    if '--include-reviewed' not in sys.argv:raise ValueError('Review staged files first')
    import os
    if os.getenv('CODEX_THREAD_ID') and os.environ['CODEX_THREAD_ID'] in p.name:raise ValueError('Still active')
    b=p.read_bytes()
    for line in b.splitlines():json.loads(line)
    files[p.as_posix()]=b
history=(prior.rstrip()+'\n\n'+P('log.txt').read_text('utf8')).replace('\r\n','\n').encode()
history=history.replace(str(P.home()).encode(),b'[local profile]')
for b in [history,*files.values()]:check(b)
archive('agent-trace.zip',files)
archive('chat_transcript.zip',{'log.txt':history,'agent-trace.zip':P('agent-trace.zip').read_bytes()})
print('Inner entries',list(files))

