from pathlib import Path
import json
app=Path('app')
def read(name):return (app/name).read_text(encoding='utf-8')
cards=[json.loads(line) for line in read('knowledge.jsonl').splitlines()]
sources=json.loads(read('sources.json'))
knowledge='const staticCards='+json.dumps(cards,ensure_ascii=False).replace('</','<\\/')+';\nconst staticSources='+json.dumps(sources,ensure_ascii=False).replace('</','<\\/')+';\n'
for server in (False,True):
    css='\n'.join(read(name) for name in ('base.css','lab.css','paper.css','layout.css'))
    layout=read('layout.html').replace('<div id="serverModules"></div>','<div id="serverModules">'+(read('server-extra.html') if server else '')+'</div>')
    page='''<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><meta name="theme-color" content="#080f19"><title>ATLAS 1.9 — Simulation</title><style>'''+css+'''</style></head><body><header><div><h1>◈ ATLAS <span>1.9</span></h1><small>Portefeuille &amp; recherche</small></div><small>SIMULATION</small></header><main>'''+read('paper.html')+layout+read('lab.html')+'</main>'
    modules=([read('server-extra.js')] if server else [])+[read('lab.js'),knowledge,read('layout.js'),read('paper.js')]
    page+='\n'.join('<script>'+m+'</script>' for m in modules)+'</body></html>'
    (app/'index.html' if server else Path('index.html')).write_text(page,encoding='utf-8')
