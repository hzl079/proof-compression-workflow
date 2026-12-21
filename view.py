"""Offline, searchable review report."""
from html import escape
import re

def dashboard(lines, rows, summary, progress, log, version):
    headings=[]
    for n,line in enumerate(lines,1):
        match=re.match(r'\\section\{([^}]+)',line)
        if match:
            headings.append((n,match[1]))
    parts=['''<!doctype html><html lang="zh"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>简证复核报告</title>
<style>
body{margin:auto;background:#f4f6f3;color:#203934;font:16px/1.7 system-ui}
main,header>div{max-width:980px;margin:auto;padding:22px}
header{background:#133e39;color:white}h1{font-size:25px;margin:0}
article,details{background:white;border:1px solid #dce6de;border-radius:10px;padding:14px 18px;margin:14px 0}
h2{font-size:18px;margin:5px 0}small{color:#526d65}
summary{cursor:pointer;font-weight:600}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f3f6f5;padding:16px;font:14px/1.6 monospace}
select,input{font:inherit;color:inherit;padding:7px;border:1px solid #bed1cb;border-radius:6px;background:white;max-width:100%}
b{color:#05685e}p{overflow-wrap:anywhere}#filters{position:sticky;top:0;background:#f4f6f3;padding:8px 0}article[hidden]{display:none}
</style><header><div><h1>局部简证 · 独立复核报告</h1>''',
        escape(summary),'<br>',escape(progress),'</div></header><main>',
        '探索与复核分别使用独立会话。推荐复查仍需人工检查，未作形式化验证。净成本为模型判断，字符数只用于辅助比较。',
        '''<div id="filters"><select id="status"><option value="">全部状态</option><option>推荐复查</option><option>需补证</option><option>无净缩短</option><option>不成立</option><option>待复核</option></select>
<select id="area"><option value="">全部位置</option></select>
<label><input type="checkbox" id="shorter">篇幅也缩短</label> <input id="q" placeholder="搜索行号、标题、推导"> <span id="count"></span></div>''']
    for v,x,y in rows:
        a,b=x['start'],x['end']
        title=next((name for n,name in reversed(headings) if n<=a),'正文')
        area='正文'
        if version.startswith('7231eac3da04b6f8'):
            area='引言和大纲' if a<1533 else ('主体' if a<11479 else '附录')
        old='\n'.join(lines[a-1:b])
        old_size=len(''.join(old.split()))
        new_size=len(''.join(x['latex'].split()))
        parts.extend([f'<article data-v="{escape(v)}" data-a="{area}" data-short="{int(old_size>new_size)}"><small>{area} · {escape(title)}</small>',
                      f'<h2>{a}–{b}　{escape(x["title"])}</h2><b>{escape(v)}</b>',
                      f' · LaTeX 非空白字符 {old_size} → {new_size}'])
        for label,content in [('原路线',x['old']),('新路线',x['idea']),('复核',y.get('check','待核')),('缺口',y.get('gap','待核')),('净成本',y.get('cost','待核'))]:
            parts.append(f'<p><b>{label}　</b>{escape(content)}</p>')
        for label,content in [('替换证明',x['latex']),('原文',old),('依赖与探索说明',x['dependencies']+'\n'+x['saving'])]:
            parts.append(f'<details><summary>{label}</summary><pre>{escape(content)}</pre></details>')
        parts.append('</article>')
    parts.extend(['<details><summary>逐批扫描记录</summary>',*(f'<p>{escape(t)}</p>' for t in log),'</details>',
    '''<script>
const entries=[...document.querySelectorAll('article')];
const [state,area,query]=document.querySelectorAll('select,#q');
for(const a of new Set(entries.map(e=>e.dataset.a)))area.add(new Option(a,a));
function filter(){
 let n=0;
 for(const e of entries){
  e.hidden=!!((document.getElementById('shorter').checked&&e.dataset.short==='0')||(state.value&&e.dataset.v!==state.value)||(area.value&&e.dataset.a!==area.value)||!e.textContent.toLowerCase().includes(query.value.toLowerCase()));
  if(!e.hidden)n++;
 }
 document.getElementById('count').textContent=n+' 条'
}
document.addEventListener('input',filter);filter()
</script></main></html>'''])
    return ''.join(parts)
