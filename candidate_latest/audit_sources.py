import sqlite3,pathlib
for p in pathlib.Path('dataset').glob('*.sqlite'):
 c=sqlite3.connect(p)
 print('DB',p.name)
 for (t,) in c.execute("select name from sqlite_master where type='table' order by name"):
  cols=[r[1] for r in c.execute('pragma table_info('+t+')')]
  n=c.execute('select count(*) from '+t).fetchone()[0]
  print(' ',t,n,','.join(cols))
 c.close()
