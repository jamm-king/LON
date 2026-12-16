// Reaction times are in milliseconds after the dialogue cue. Heights are fractions of a sprite.
const Mongle = (() => {
  const clips = [
    // file, emotion, line, blink, eyes, flippers, held expression, tilt, height, light
    ['01-joy', '기쁨', '네가 웃으니까 나도 좋아.', true, 108, 163, 302, -3, .041, .22],
    ['02-sad', '슬픔', '많이 속상했겠다.', true, 134, 229, 484, 2, -.026, .07],
    ['03-flustered', '당황', '앗, 내가 너무 앞서갔나?', false, 18, 83, 202, -3.6, .017, .12],
    ['04-thinking', '고민', '어떤 마음이 제일 컸을까?', false, 45, 147, 358, -4, .009, .11],
    ['05-flutter', '설렘', '마음이 간질간질해.', true, 120, 211, 394, -2.1, .025, .43],
    ['06-cheer', '응원', '네 속도로 가도 돼.', false, 52, 122, 232, 3.3, .052, .25],
    ['07-surprise', '놀람', '정말 그렇게 말했어?', false, 0, 48, 150, 2.9, .046, .27],
    ['08-sleepy', '졸림', '이제 마음도 쉬어 가자…', false, 169, 287, 576, 3.8, -.034, .08]
  ].map(([key,name,line,blink,gaze,mid,full,tilt,height,light]) =>
    ({key,name,line,blink,gaze,mid,full,tilt,height,light}));
  const files = {neutral:'frames/neutral.png',half:'frames/half.png',closed:'frames/closed.png'};
  for (const c of clips) {
    files[c.key] = 'frames/'+c.key+'.png';
    files[c.key+'-end'] = '../../expressions/mongle/'+c.key+'.png';
  }
  const still = body => ({body,eyes:'',phase:'경청',lift:0,dx:0,angle:0,glow:0});
  const ease = x => x < 0 ? 0 : x > 1 ? 1 : x*x*(3-2*x);
  const pulse = (t,start,peak,end) => ease((t-start)/(peak-start)) - ease((t-peak)/(end-peak));

  function sample(index,time) {
    const c = clips[index], cue = 440, t = time-cue, hold = c.full+840;
    const stop = cue + hold, length = stop + 400;
    const active = t>=0 && t<hold;
    const plain = still(active ? c.key+'-end' : 'neutral');
    const staged = still('neutral');
    if (t >= hold) {
      const back = t-hold;
      const exitTime = c.height<0 ? 165 : 112;
      if (back < exitTime) staged.body = c.key;
      if (back >= exitTime && !c.blink && c.height>=0) {
        if (back<exitTime+60) staged.eyes = 'closed';
        else if (back<exitTime+108) staged.eyes = 'half';
      }
      if (back < exitTime || staged.eyes) staged.phase = '기본 자세로';
    } else if (active) {
      if (t >= c.full) {
        staged.body = c.key+'-end';
        staged.phase = c.name;
      } else if (t >= c.mid) {
        staged.body = c.key;
        staged.phase = '중간 표정';
      } else if (t >= c.gaze) {
        staged.eyes = c.key;
        staged.phase = '시선 변화';
      } else if (c.blink || c.key==='08-sleepy') {
        staged.eyes = c.blink && t>=45 ? 'closed' : 'half';
        staged.phase = staged.eyes==='half' ? '눈 반쯤 감기' : '눈 감기';
      }
      // A drifting arc with a delayed change of direction. No stretching of the jelly outline.
      const apex = c.full+(c.height<0 ? 165 : 66);
      const float = pulse(t, 0, apex, hold);
      const lean = pulse(t, 0, apex+60, hold);
      staged.lift = c.height*float - .005*pulse(t,0,c.mid,c.full);
      staged.angle = c.tilt*lean;
      staged.dx = .0025*c.tilt*(lean + .3*pulse(t,apex,apex+200,hold));
      const beat = pulse(t,c.mid,c.full+52,c.full+360);
      const echo = c.key==='05-flutter' ? .76*pulse(t,c.full+265,c.full+423,c.full+755) : 0;
      staged.glow = c.light*(beat+echo);
    }
    return {plain,staged,length,cue,stop,active};
  }

  function renderer(images,makeCanvas,size) {
    const cache = new Map();
    function bake(body,eyes) {
      const buffer = makeCanvas(size,size);
      const ctx = buffer.getContext('2d');
      ctx.imageSmoothingQuality = 'high';
      // Keep the curl and hem registered while the heart itself moves up or down.
      const scale = body==='02-sad-end' ? 1.033 : 1;
      const offset = (1-scale)*size/2;
      ctx.drawImage(images[body],offset,offset,size*scale,size*scale);
      if (!eyes) return buffer;
      // Sample the two eyes from the actual passing drawing before the arms start moving.
      // Only the outside edge is feathered. The pupil and lid are never cross-faded.
      const patch = makeCanvas(size,size), m = patch.getContext('2d');
      m.imageSmoothingQuality = 'high';
      const areas = [[.336,.454,.073,.069],[.536,.413,.067,.056],[.338,.49,.041,.04]];
      if (['02-sad','03-flustered','04-thinking','07-surprise'].includes(eyes)) {
        // The arched brows can rise well above the eyes. Keep the three blush lines clear.
        areas.push([.319,.376,.069,.073],[.516,.347,.071,.074]);
      }
      if (eyes==='02-sad') areas.push([.336,.477,.056,.059],[.526,.447,.051,.06]);
      if (eyes==='08-sleepy') areas.push([.33,.486,.067,.055],[.541,.449,.05,.043]);
      // Carry the cheek marks with the face when they move close to an eyelid.
      if (['01-joy','04-thinking','06-cheer','07-surprise','08-sleepy'].includes(eyes)) {
        areas.push([.283,.542,.074,.07]);
      }
      if (['02-sad','03-flustered','04-thinking'].includes(eyes)) {
        // The smile relaxes as soon as the gaze shifts, ahead of the arms.
        areas.push([.454,.502,.05,.038]);
      }
      for (const [x,y,rx,ry] of areas) {
        m.save();
        m.translate(x*size,y*size);
        m.scale(rx*size,ry*size);
        const a = m.createRadialGradient(0,0,.87,0,0,1);
        a.addColorStop(0,'rgba(0,0,0,1)');
        a.addColorStop(1,'rgba(0,0,0,0)');
        m.fillStyle = a;
        m.fillRect(-1,-1,2,2);
        m.restore();
      }
      m.globalCompositeOperation='source-in';
      m.drawImage(images[eyes],0,0,size,size);
      ctx.drawImage(patch,0,0);
      return buffer;
    }
    const lights = {
      '01-joy-end':[.49,.69], '02-sad-end':[.455,.72], '03-flustered-end':[.47,.71],
      '04-thinking-end':[.49,.72], '05-flutter':[.48,.67], '05-flutter-end':[.475,.642],
      '06-cheer-end':[.49,.71], '07-surprise-end':[.474,.71], '08-sleepy-end':[.482,.735]
    };
    return (ctx,state,x,floor,side) => {
      const key=state.body+'/'+state.eyes;
      if (!cache.has(key)) cache.set(key,bake(state.body,state.eyes));
      ctx.save();
      ctx.imageSmoothingQuality='high';
      ctx.translate(x+side*state.dx,floor-side*(.48+state.lift));
      ctx.rotate(state.angle*Math.PI/180);
      ctx.translate(-.5*side,-.5*side);
      ctx.drawImage(cache.get(key),0,0,side,side);
      if (state.glow>.001) {
        const [hx,hy]=lights[state.body] || [.485,.708];
        ctx.translate(hx*side,hy*side);
        const r=side*.098;
        const light=ctx.createRadialGradient(0,0,0,0,0,r);
        light.addColorStop(0,'rgba(255,255,227,1)');
        light.addColorStop(1,'rgba(255,216,188,0)');
        ctx.globalAlpha=state.glow;
        ctx.fillStyle=light;
        ctx.fillRect(-r,-r,2*r,2*r);
      }
      ctx.restore();
    };
  }
  return {clips,files,sample,renderer};
})();
if (typeof module!=='undefined' && module.exports) module.exports=Mongle;
