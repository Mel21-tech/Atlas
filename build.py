from pathlib import Path
for p in (Path('app/index.html'),Path('index.html')):
    s=p.read_text()
    for ext in ('js','css','html'):
        a,b=('<!--','-->') if ext=='html' else ('/*','*/')
        start=a+'LAB_'+ext+b
        end=a+'END_'+ext+b
        i=s.index(start)+len(start)
        j=s.index(end,i)
        s=s[:i]+'\n'+Path('app/lab.'+ext).read_text()+s[j:]
    p.write_text(s)
