from pathlib import Path
for p in (Path('app/index.html'),Path('index.html')):
    s=p.read_text()
    for module in ('lab','paper'):
        for ext in ('js','css','html'):
            a,b=('<!--','-->') if ext=='html' else ('/*','*/')
            start=a+module.upper()+'_'+ext+b
            end=a+'END_'+module.upper()+'_'+ext+b
            i=s.index(start)+len(start)
            j=s.index(end,i)
            s=s[:i]+'\n'+Path('app/'+module+'.'+ext).read_text()+s[j:]
    p.write_text(s)
