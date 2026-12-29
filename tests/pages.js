// Runs inside headless Chrome, see test_pages.py. Resizes every page and reports what is cut off or jumps
const P=__PAGES__, out=[], wait=ms=>new Promise(r=>setTimeout(r,ms));
const long='A fairly long answer with **bold** and `code_that_is_long_enough_to_wrap_somewhere/in/the/middle.swift`. 한국어 문장도 섞어서 길게 써 봅니다. 日本語の文章も混ぜます。\n\n| a | b |\n|---|---|\n| 1 | long cell text here |\n\n```\nlet x = "'+'x'.repeat(120)+'"\n```';
function feed(w,state,text){
  if(w.H.work)w.H.work({sessions:[1,2,3,4].map(i=>({tool:'claude',id:'claude:s'+i,pid:100+i,title:'Session with a long title '+i,status:i==1?'busy':'idle'}))});
  w.H.push({items:{'claude-chat':{data:{n:1,voice:true,words:{wake:'my own word',end:'end word',cancel:'cancel word'}}},'claude-chat-s1':{data:{items:Array.from({length:30},(_,i)=>({i:i+1,k:i%3==0?'u':i%3==1?'a':'t',t:i%3==2?'Bash':long,s:'ok',d:i%3==2?'run tests':undefined})),queue:[]}},'claude-voice':{data:{n:Math.random(),state:state||'listen',text:text||'',learn:true}}}});
}
function check(tag,w){
  const d=w.document,W=w.innerWidth,Hh=w.innerHeight,bad=[];
  if(d.body.scrollWidth>W+1)bad.push('body-x '+d.body.scrollWidth);
  if(d.body.scrollHeight>Hh+1)bad.push('body-y '+d.body.scrollHeight);
  for(const id of ['log','guide','said','step','mic','speak','head','learn','words']){const e=d.getElementById(id);if(!e||e.hidden)continue;const r=e.getBoundingClientRect();
    if(r.bottom>Hh+1||r.right>W+1||r.top<-1)bad.push(id+' outside');
    if(id!='step'&&!(id=='log'&&w.getComputedStyle(e).overflowX=='hidden')&&e.scrollWidth>e.clientWidth+1)bad.push(id+' x-clip '+e.scrollWidth+'>'+e.clientWidth);
    if(id=='mic'&&e.scrollHeight>e.clientHeight+2)bad.push(id+' y-clip '+e.scrollHeight+'>'+e.clientHeight);
    if(id=='log'&&r.height<50)bad.push('log h='+r.height);}
  const g=d.getElementById('guide');if(g&&!g.hidden)for(const c of [g.children[0]]){const r=c.getBoundingClientRect(),q=g.getBoundingClientRect();if(r.top<d.getElementById('mic').getBoundingClientRect().bottom-1||(r.bottom>Hh+1&&Hh>=110)){bad.push('guide row clipped');break;}}
  if(bad.length)out.push(tag+' '+W+'x'+Hh+': '+bad.join('; '));
}
(async()=>{let n=0;
 for(const l in P)for(const p in P[l]){
  const f=document.createElement('iframe');f.style.cssText='width:560px;height:380px;border:0';document.body.append(f);
  await new Promise(r=>{f.onload=r;f.srcdoc=P[l][p]});const w=f.contentWindow;feed(w);await wait(1200);
  const sizes=p=='listen'?[[280,190],[400,300],[200,140],[160,110],[280,150],[600,90],[140,400],[280,190]]:[[560,380],[900,700],[320,240],[220,160],[240,640],[1100,300],[560,380]];
  for(const [W,H] of sizes){f.style.width=W+'px';f.style.height=H+'px';await wait(1300);n++;check(l+'/'+p,w);
   const g=w.document.getElementById('log');if(g&&g.scrollHeight-g.scrollTop-g.clientHeight>4)out.push(l+'/'+p+' '+W+'x'+H+': not at bottom');}
  if(p=='listen'){if(!w.document.getElementById('wake').textContent.includes('my own word')||!w.document.getElementById('mic').textContent.includes('my own word'))out.push(l+' does not show the user\'s words');
   for(const s of ['start','capture','sending','sent','cancel','error'])for(const [W,H] of [[280,190],[160,110]]){f.style.width=W+'px';f.style.height=H+'px';feed(w,s,long);await wait(300);n++;check(l+'/listen:'+s,w);}}
  else{ // reading older messages while resizing: the message at the top must stay
   const g=w.document.getElementById('log'),top=()=>[...g.children].find(e=>e.offsetTop+e.offsetHeight>g.scrollTop+1).dataset.i;
   g.dispatchEvent(new w.WheelEvent('wheel'));g.scrollTop=g.scrollHeight*.5;await wait(200);const a=top();
   for(const [W,H] of [[320,240],[900,700],[560,380]]){f.style.width=W+'px';f.style.height=H+'px';await wait(1300);n++;if(top()!==a)out.push(l+'/'+p+' reading jumped '+a+'->'+top()+' at '+W+'x'+H);}
   if(p=='voice-chat'){const own=()=>JSON.stringify(w.calls.filter(x=>x[0]!='claude-chat-sync'));if(own()!='[]')out.push('ran while hidden: '+own());w.show(1);await wait(50);const c=own();if(c!='[["claude-target",101]]')out.push('shown page ran: '+c);
    w.document.querySelectorAll('.tab')[1].click();await wait(50);const z=w.calls[w.calls.length-1];if(z.join()!='claude-front,102')out.push('tap: '+z);}
  }
  f.remove();}
document.body.innerHTML='<pre id=r></pre>';document.getElementById('r').textContent='checks '+n+'\n'+(out.join('\n')||'all ok');
})().catch(e=>{document.body.innerHTML='<pre id=r></pre>';document.getElementById('r').textContent='ERR '+e.stack});
