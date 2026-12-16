// Controller shared by the local preview and the compact comparison.
async function startPpiyagi(root, sources, host) {
  const query = s => root.querySelector(s);
  const choices = [...root.querySelectorAll('[data-faces] button')];
  const canvases = [...root.querySelectorAll('canvas')];
  const play = query('[data-play]'), all = query('[data-all]'), speed = query('select');
  const scrub = query('input[type=range]'), line = query('[data-line]');
  const stage = query('[data-stage]'), label = query('[data-label]');
  const {clips, sample} = Ppiyagi;
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  let index = 0, ms = 0, cursor = 0, running = false, playlist = false;
  let request = 0, last = 0, outgoing = null, preview = true;
  const art = {};
  try {
    await Promise.all(Object.entries(sources).map(async ([key,url]) => {
      const im = new Image();
      im.src = url;
      await im.decode();
      art[key] = im;
    }));
  } catch {
    line.textContent = '삐약이 그림을 불러오지 못했어요. 이미지 폴더를 확인해 주세요.';
    return;
  }
  const draw = Ppiyagi.renderer(art, (width, height) => {
    const canvas = document.createElement('canvas');
    canvas.width = width;
    canvas.height = height;
    return canvas;
  }, Math.min(640, art.neutral.width));
  const limit = () => sample(index,0).stop-1;

  function show() {
    const state = outgoing ? sample(outgoing.id, outgoing.stop + ms) : sample(index,ms);
    if (outgoing && clips[index].blink) state.staged.eyes = '';
    [state.plain, state.staged].forEach((frame,k) => {
      const canvas = canvases[k], ctx = canvas.getContext('2d');
      ctx.clearRect(0,0,canvas.width,canvas.height);
      draw(ctx, frame, canvas.width*.5, canvas.height*.94, canvas.height*.897);
    });
    scrub.value = Math.round(ms);
    stage.textContent = state.staged.phase;
    scrub.setAttribute('aria-valuetext', state.staged.phase+' · '+Math.round(ms)+'밀리초');
  }

  function select(id) {
    index = id;
    const clip = clips[index];
    choices.forEach((button,i) => button.setAttribute('aria-pressed', String(index===i)));
    label.textContent = clip.name;
    line.textContent = '“' + clip.line + '”';
    scrub.max = limit();
  }

  function save() {
    host?.setWidgetState?.({
      modelContent: {character:'삐약이', emotion:clips[index].name},
      privateContent: {index, speed:speed.value}
    }).catch(()=>{});
  }
  function pause() {
    cancelAnimationFrame(request);
    running = false;
    play.textContent = preview ? '처음부터' : ms >= limit() ? '다시 재생' : '재생';
    all.setAttribute('aria-pressed','false');
  }
  function step(now) {
    if (!running) return;
    // Don't skip the short blink or a passing pose after a background tab resumes.
    ms += Math.max(0, Math.min(50, now-last))*Number(speed.value);
    last = now;
    if (outgoing && ms >= 232) outgoing = null;
    if (ms >= limit()) {
      ms = limit();
      if (playlist && cursor < clips.length-1) {
        outgoing = {id:index,stop:sample(index,0).stop};
        select(++cursor);
        ms = 0;
      } else {
        playlist = false;
        pause();
        save();
      }
    }
    show();
    if (running) request = requestAnimationFrame(step);
  }
  function resume() {
    cancelAnimationFrame(request);
    running = true;
    last = performance.now();
    play.textContent = '일시 정지';
    all.setAttribute('aria-pressed',String(playlist));
    request = requestAnimationFrame(step);
  }
  function begin(id, sequence=false) {
    const current = sample(index,ms);
    outgoing = !preview && current.active && current.staged.body.endsWith('-end') ?
      {id:index,stop:current.stop} : null;
    preview = false;
    playlist = sequence;
    cursor = id;
    select(id);
    ms = 0;
    show();
    save();
    resume();
  }
  function restore(s) {
    const prefs = s?.privateContent;
    preview = true;
    pause();
    outgoing = null;
    playlist = false;
    select(Number.isInteger(prefs?.index) && clips[prefs.index] ? prefs.index : 0);
    speed.value = ['1','0.5','0.25'].includes(prefs?.speed) ? prefs.speed : '1';
    ms = sample(index,0).cue + clips[index].mid + 10;
    show();
    pause();
  }
  choices.forEach((btn,i) => {
    btn.addEventListener('click', () => {
      if (!reduced.matches) { begin(i); return; }
      pause();
      outgoing = null;
      playlist = false;
      select(i);
      ms = limit();
      show();
      pause();
      save();
    });
  });
  scrub.addEventListener('input', () => {
    preview = false;
    ms = Number(scrub.value);
    playlist = false;
    outgoing = null;
    pause();
    show();
  });
  play.addEventListener('click', () => {
    if (running) pause();
    else if (preview || ms >= limit()) begin(index);
    else resume();
  });
  all.addEventListener('click', () => {
    if (playlist && running) { pause(); return; }
    begin(0,true);
  });
  speed.addEventListener('change', save);
  document.addEventListener('visibilitychange', () => {
    if (document.hidden && running) pause();
  });
  window.addEventListener('openai:set_globals', event => {
    const globals = event.detail?.globals;
    if (!globals || !('widgetState' in globals)) return;
    const saved = globals.widgetState?.privateContent;
    // An acknowledgement of our own selection must not interrupt playback.
    if (saved?.index === index && saved.speed === speed.value) return;
    restore(globals.widgetState);
  });
  restore(host?.widgetState);
  root.querySelectorAll('button, input, select').forEach(control => control.disabled = false);
  root.removeAttribute('aria-busy');
}
