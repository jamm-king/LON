async function startDuo(root, sources, host, initial) {
  const one = s=>root.querySelector(s);
  const many = s=>Array.from(root.querySelectorAll(s));
  const actors = {luv:Luv,not:Not};
  const views=many('[data-view]'), choices=many('[data-faces] button');
  const stages=many('figure canvas'), titles=many('[data-title]'), lines=many('.line');
  const play=one('[data-play]'), all=one('[data-all]'), speed=one('select');
  const seek=one('input[type=range]'), phase=one('[data-stage]'), caption=one('[data-caption]');
  const exportLink=document.getElementById('animation');
  const reduce=matchMedia('(prefers-reduced-motion: reduce)');
  const makeCanvas=(width,height)=>Object.assign(document.createElement('canvas'),{width,height});
  const draw={};
  // Decode a few at a time. Only keep the display-sized drawings in the cache.
  try {
    for (const actor of [Luv,Not]) {
      const images={}, entries=Object.entries(sources[actor.id]);
      for (let n=0;n<entries.length;n+=4) {
        await Promise.all(entries.slice(n,n+4).map(async ([key,path])=>{
          const image=new Image();
          image.src=path;
          await image.decode();
          const size=Math.min(image.naturalWidth,560);
          const buffer=makeCanvas(size,size), g=buffer.getContext('2d');
          g.imageSmoothingQuality='high';
          g.drawImage(image,0,0,size,size);
          images[key]=buffer;
        }));
      }
      draw[actor.id]=actor.renderer(images,makeCanvas,images.neutral.width);
    }
  } catch {
    caption.textContent='그림을 불러오지 못했어요. 러브와 낫의 이미지 경로를 확인해 주세요.';
    return;
  }

  let mode='both', index=4, time=0, outgoing=null;
  let playing=false, sequence=false, preview=true, frame=0, last=0;
  const pair = ()=>mode==='both';
  const actorsOnStage=()=>pair()?[Luv,Not]:[actors[mode],actors[mode]];
  const lag=i=>pair() && i===1 ? 85 : 0;
  const limit=()=>Math.max(...actorsOnStage().map((a,i)=>a.sample(index,0).stop+lag(i)))-1;
  const still = a=>a.sample(index,0).stop-1;

  function paint() {
    const phases=actorsOnStage().map((actor,i)=>{
      const at = Math.min(still(actor), time-lag(i));
      const state = outgoing!==null ? actor.sample(outgoing,actor.sample(outgoing,0).stop+time) : actor.sample(index,at);
      if (outgoing!==null && actor.clips[index].blink) state.staged.eyes='';
      const pose=pair() || i===1 ? state.staged : state.plain;
      const canvas=stages[i], g=canvas.getContext('2d');
      g.clearRect(0,0,canvas.width,canvas.height);
      draw[actor.id](g,pose,canvas.width*.5,canvas.height*.946,canvas.width*.888);
      return state.staged.phase;
    });
    phase.textContent = pair() && phases[0]!==phases[1] ? '표정 전환' : phases[1];
    seek.value=Math.round(time);
    seek.setAttribute('aria-valuetext',phase.textContent+' · '+Math.round(time)+'밀리초');
  }
  function label() {
    root.dataset.mode=mode;
    views.forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.view===mode)));
    choices.forEach((b,j)=>b.setAttribute('aria-pressed',String(j===index)));
    const n=Luv.clips[index].name;
    actorsOnStage().forEach((actor,i)=>{
      const title=pair()?actor.name:i===0?'바로 교체':'중간 표정 포함';
      titles[i].textContent=title;
      lines[i].textContent=pair()?'“'+actor.clips[index].line+'”':'';
      lines[i].hidden=!pair();
      stages[i].setAttribute('aria-label',actor.name+' · '+n+' · '+(pair()?'중간 표정 포함':title));
    });
    caption.textContent=pair() ? '러브와 낫 · '+n : n+'  “'+actors[mode].clips[index].line+'”';
    caption.classList.toggle('sr-only',pair());
    if (exportLink) exportLink.href=pair()?'duo.webp':'../'+mode+'/'+mode+'.webp';
    seek.max=limit();
  }
  function thumbnails() {
    if (!exportLink) return;
    choices.forEach((b,j)=>{
      const canvas=b.querySelector('canvas') || makeCanvas(200,138);
      canvas.setAttribute('aria-hidden','true');
      const g=canvas.getContext('2d');
      g.clearRect(0,0,200,138);
      const actorsHere=pair()?[Luv,Not]:[actors[mode]];
      actorsHere.forEach((a,i)=>{
        draw[a.id](g,a.sample(j,a.sample(j,0).stop-1).staged,pair()?52+96*i:100,128,pair()?104:133);
      });
      b.prepend(canvas);
    });
  }
  function save() {
    host?.setWidgetState?.({
      modelContent:{character:pair()?'러브와 낫':actors[mode].name,emotion:Luv.clips[index].name},
      privateContent:{mode,index,speed:speed.value}
    }).catch(()=>{});
  }
  function pause() {
    playing=false;
    cancelAnimationFrame(frame);
    play.textContent=preview?'처음부터':time>=limit()?'다시 재생':'재생';
    all.setAttribute('aria-pressed','false');
  }
  function step(now) {
    if (!playing) return;
    time+=Math.min(50,Math.max(0,now-last))*Number(speed.value);
    last=now;
    if(time>=230) outgoing=null;
    if(time>=limit()){
      time=limit();
      if(sequence && index<choices.length-1){
        outgoing=index;
        index++;
        time=0;
        label();
      } else {
        sequence=false;
        pause();
        save();
      }
    }
    paint();
    if (playing) frame=requestAnimationFrame(step);
  }
  function resume() {
    cancelAnimationFrame(frame);
    playing=true;
    last=performance.now();
    play.textContent='일시 정지';
    all.setAttribute('aria-pressed',String(sequence));
    frame=requestAnimationFrame(step);
  }
  function begin(id,playlist=false) {
    outgoing=!preview && time>=limit()-380 ? index : null;
    index=id; preview=false; sequence=playlist; time=0;
    label(); paint(); save(); resume();
  }
  function showStill() {
    outgoing=null;
    sequence=false;
    preview=true;
    label();
    time=pair()?limit():actors[mode].sample(index,0).cue+actors[mode].clips[index].mid+12;
    pause(); paint();
  }
  function restore(state) {
    const p=state?.privateContent;
    const valid=v=>views.some(b=>b.dataset.view===v);
    mode=valid(p?.mode)?p.mode:valid(initial)?initial:'both';
    index=Number.isInteger(p?.index) && choices[p.index]?p.index:4;
    speed.value=['1','0.5','0.25'].includes(p?.speed)?p.speed:'1';
    showStill();
    thumbnails();
  }
  views.forEach(btn=>btn.addEventListener('click',()=>{
    if (mode===btn.dataset.view) return;
    mode=btn.dataset.view;
    showStill(); thumbnails(); save();
    if(exportLink) location.hash=mode;
  }));
  choices.forEach((btn,j)=>btn.addEventListener('click',()=>{
    if(!reduce.matches){ begin(j); return; }
    index=j; showStill(); time=limit(); paint(); save();
  }));
  play.addEventListener('click',()=>{
    if(playing) pause();
    else if(preview || time>=limit()) begin(index);
    else resume();
  });
  all.addEventListener('click',()=>{
    if(playing && sequence) pause();
    else begin(0,true);
  });
  seek.addEventListener('input',()=>{
    time=Number(seek.value);
    preview=false; sequence=false; outgoing=null;
    pause(); paint();
  });
  speed.addEventListener('change',save);
  document.addEventListener('visibilitychange',()=>{if(document.hidden && playing) pause()});
  if(exportLink) window.addEventListener('hashchange',()=>{
    const value=location.hash.slice(1)||'both';
    if(value!==mode && views.some(b=>b.dataset.view===value)){
      mode=value; showStill(); thumbnails();
    }
  });
  window.addEventListener('openai:set_globals',e=>{
    const globals=e.detail?.globals;
    if(!globals || !('widgetState' in globals)) return;
    const prefs=globals.widgetState?.privateContent;
    if(prefs?.mode===mode && prefs.index===index && prefs.speed===speed.value) return;
    restore(globals.widgetState);
  });
  restore(host?.widgetState);
  many('button,input,select').forEach(b=>b.disabled=false);
  root.removeAttribute('aria-busy');
}
