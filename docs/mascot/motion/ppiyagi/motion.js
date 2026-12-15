// Each clip starts from listening. Times are in milliseconds, relative to the reaction cue.
// The first three keys are shared. Each emotion adds a passing pose and an existing end pose.
const Ppiyagi = (() => {
  const clips = [
    // file, label, dialogue, closing blink, glance, passing pose, landing pose, tilt (degrees), hop height
    ['01-joy', '기쁨', '드디어 단서를 찾았어!', true, 96, 130, 222, -2.8, .059],
    ['02-sad', '슬픔', '나도 마음이 무거워.', true, 145, 211, 425, 2.6, 0],
    ['03-flustered', '당황', '앗, 내가 잘못 짚었나?', false, 15, 66, 140, -3.3, .014],
    ['04-thinking', '고민', '그전에 뭐라고 했지?', false, 60, 156, 330, 3.1, 0],
    ['05-flutter', '설렘', '이건 좀 설레는데?', true, 105, 166, 325, -2.3, .012],
    ['06-cheer', '응원', '좋아, 한 걸음씩 가 보자!', true, 100, 145, 225, -3.4, .076],
    ['07-surprise', '놀람', '먼저 연락이 왔다고?', false, 0, 40, 116, -2.8, .048],
    ['08-sleepy', '졸림', '추리는 내일 마저 하자…', false, 150, 250, 526, 3.7, 0]
  ].map(([key, name, line, blink, gaze, mid, full, tilt, height]) =>
    ({key, name, line, blink, gaze, mid, full, tilt, height}));
  const files = {
    neutral: 'frames/neutral.png', half: 'frames/half.png', closed: 'frames/closed.png'
  };
  for (const c of clips) {
    files[c.key] = 'frames/' + c.key + '.png';
    files[c.key + '-end'] = '../../expressions/ppiyagi/' + c.key + '.png';
  }

  // Registration marks from each original end pose, expressed in thousandths of image size.
  // The glass center and ground contact pin both scale and translation without stretching the art.
  const pins = [[399,463,965], [407,467,966], [406,467,964], [404,465,966],
                [408,467,963], [404,466,964], [398,461,964], [409,467,964]];
  const clamp = x => Math.max(0, Math.min(1, x));
  const smooth = x => { const u = clamp(x); return u*u*(3-2*u); };
  const arc = x => { const u = clamp(x); return 4*u*(1-u); };

  function pose(c, t) {
    let body = 'neutral', eyes = '', phase = '경청';
    if (t >= c.full) {
      body = c.key + '-end';
      phase = c.name;
    } else if (t >= c.mid) {
      body = c.key;
      phase = '중간 표정';
    } else if (t >= c.gaze) {
      eyes = c.key;
      phase = '시선 변화';
    } else if (t >= 0 && (c.blink || c.key === '08-sleepy')) {
      eyes = c.blink && t >= 44 ? 'closed' : 'half';
      phase = eyes === 'half' ? '눈 반쯤 감기' : '눈 감기';
    }

    // A short anticipation, a ballistic hop for energetic emotions, then a quiet recovery.
    const start = c.mid - 15;
    const flight = 1380 * Math.sqrt(c.height);
    const peak = c.height ? start + flight/2 : c.full + 90;
    const settle = c.height ? start + flight + 150 : peak + 310;
    const lift = flight ? c.height * arc((t-start)/flight) : 0;
    const angle = c.tilt * (smooth((t-25)/peak) - smooth((t-peak)/(settle-peak)) -
      (c.height ? .25 * arc(t/c.mid) : 0));
    return {body, eyes, phase, lift, angle};
  }
  const still = body => ({body, eyes:'', phase:'', lift:0, angle:0});
  function sample(index, time) {
    const c = clips[index];
    const cue = 450;
    const t = time - cue;
    const stop = c.full + 800;
    const length = cue + stop + 395;
    const active = t >= 0 && t < stop;
    const plain = still(active ? c.key + '-end' : 'neutral');
    let staged = pose(c,t);
    if (t >= stop) {
      const back = t - stop;
      staged = still(back < 115 ? c.key : 'neutral');
      // Avoid a second blink just after closing the eyes to enter an emotion.
      const blinkOut = !c.blink && c.key !== '08-sleepy';
      if (blinkOut && back >= 115 && back < 178) staged.eyes = 'closed';
      if (blinkOut && back >= 178 && back < 224) staged.eyes = 'half';
      staged.phase = back < (blinkOut ? 224 : 115) ? '기본 자세로' : '경청';
    }
    return {plain, staged, length, cue, stop:cue+stop, active};
  }

  function renderer(images, makeCanvas, size) {
    const cache = new Map();
    const bake = (key, gaze) => {
      const surface = makeCanvas(size, size);
      const ctx = surface.getContext('2d');
      ctx.imageSmoothingQuality = 'high';
      const idx = clips.findIndex(c => c.key+'-end' === key);
      const [cx,cy,foot] = pins[idx] || [409,467,964];
      const length = size * 497 / (foot-cy);
      ctx.drawImage(images[key], (409*size-cx*length)/1000, (964*size-foot*length)/1000, length, length);
      if (gaze) {
        // Let the eyes react before the beak and the wing. Feather only the patch edges,
        // keeping the two eye drawings opaque at all times.
        const mask = makeCanvas(size,size);
        const m = mask.getContext('2d');
        const patches = [[.431,.467,.099,.106], [.644,.432,.091,.097], [.658,.481,.056,.061]];
        if (gaze === '07-surprise') patches.push([.635,.367,.081,.062], [.414,.345,.09,.068]);
        for (const [x,y,rx,ry] of patches) {
          m.save();
          m.translate(x*size,y*size);
          m.scale(rx*size,ry*size);
          const edge = m.createRadialGradient(0,0,.79,0,0,1);
          edge.addColorStop(0,'rgba(0,0,0,1)');
          edge.addColorStop(1,'rgba(0,0,0,0)');
          m.fillStyle = edge;
          m.fillRect(-1,-1,2,2);
          m.restore();
        }
        // Keep the closed beak untouched where the small eye almost meets its upper edge.
        m.globalCompositeOperation = 'destination-out';
        m.beginPath();
        m.ellipse(.573*size,.543*size,.058*size,.078*size,0,0,Math.PI*2);
        m.fillStyle = 'black';
        m.fill();
        m.globalCompositeOperation = 'source-in';
        m.imageSmoothingQuality = 'high';
        m.drawImage(images[gaze],0,0,size,size);
        ctx.drawImage(mask,0,0);
      }
      return surface;
    };
    return function draw(ctx, state, x, floor, side) {
      const id = state.body + '/' + state.eyes;
      if (!cache.has(id)) cache.set(id, bake(state.body,state.eyes));
      const rad = state.angle*Math.PI/180;
      ctx.save();
      ctx.imageSmoothingQuality = 'high';
      ctx.translate(x, floor-side*(state.lift+.18*Math.abs(Math.sin(rad))));
      ctx.rotate(rad);
      ctx.drawImage(cache.get(id),-.5*side,-.964*side,side,side);
      ctx.restore();
    };
  }
  return {clips, files, sample, renderer};
})();
if (typeof module !== 'undefined' && module.exports) module.exports = Ppiyagi;
