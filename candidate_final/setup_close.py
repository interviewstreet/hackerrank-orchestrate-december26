from pathlib import Path as P
import shutil
s=P('../final_audit/after_close.py').read_text('utf-8-sig').replace("root/'final_audit'","root/'candidate_final'").replace(" shutil.copytree('agent-trace',stage/'agent-trace',dirs_exist_ok=True)"," shutil.copytree('agent-trace',stage/'agent-trace',dirs_exist_ok=True,ignore=shutil.ignore_patterns(name))")
s=s.split(' shutil.copy(target,root/')[0]+" print('Reviewed transcript:',stage/'chat_transcript.zip')\n"
s=s.replace("Closed Codex export added after participant review.","Updated final Codex export added after participant review, replacing the earlier snapshot.")
assert 'ignore_patterns(name)' in s
compile(s,'after_close.py','exec')
P('after_close.py').write_text(s,encoding='utf8')
shutil.copy('../final_audit/after_close.cmd','.')
shutil.copytree('../agent-trace','transcript/agent-trace',ignore=shutil.ignore_patterns('*01a26ed1-0e32-7a00-a28b-6dd07c212f4a*'))
P('transcript/submission').mkdir()
shutil.copy('../submission/chat_transcript.zip','transcript/submission')

