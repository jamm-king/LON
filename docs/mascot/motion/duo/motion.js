// Timing is relative to one spoken line. One drawing leads with the eyes, then the hands follow.
const DuoMotion = (() => {
  const clamp = t => Math.max(0,Math.min(1,t));
  const ease = t => { const x=clamp(t); return x*x*(3-2*x); };
  const arc = t => { const x=clamp(t); return 4*x*(1-x); };
  const still = body => ({body,eyes:'',phase:'경청',angle:0,lift:0});

  function character(id,name,timing) {
    const heart = id === 'luv';
    const clips = timing.map(([key,name,line,blink,gaze,mid,full,tilt,height]) =>
      ({key,name,line,blink,gaze,mid,full,tilt,height}));
    const files = {};
    for (const key of ['neutral','half','closed',...clips.map(c=>c.key)]) {
      files[key] = '../'+id+'/frames/'+key+'.png';
    }
    for (const c of clips) files[c.key+'-end'] = '../../expressions/'+id+'/'+c.key+'.png';

    function sample(index,time) {
      const c=clips[index], cue=440, t=time-cue, stop=cue+c.full+830;
      const active=t>=0 && time<stop;
      const plain=still(active ? c.key+'-end' : 'neutral');
      const staged=still('neutral');
      if (time>=stop) {
        const back=time-stop;
        if (back<115) staged.body=c.key;
        else if (!c.blink && index!==7 && back<215) staged.eyes=back<170 ? 'closed' : 'half';
        if (back<115 || staged.eyes) staged.phase='기본 자세로';
      } else if (active) {
        if (t>=c.full) {
          staged.body=c.key+'-end';
          staged.phase=c.name;
        } else if (t>=c.mid) {
          staged.body=c.key;
          staged.phase='중간 표정';
        } else if (t>=c.gaze) {
          staged.eyes=c.key;
          staged.phase=heart?'시선 변화':'눈썹과 시선';
        } else if (c.blink || index===7) {
          staged.eyes=c.blink && t>=45 ? 'closed' : 'half';
          staged.phase=staged.eyes==='closed'?'눈 감기':'눈 반쯤 감기';
        }

        // A quick take-off for Luv and a smaller, later response for Not.
        // Jump height sets flight time. A second small lift punctuates Luv's cheer.
        const start=c.mid-14, duration=Math.sqrt(c.height)*1340;
        const apex=duration ? start+duration/2 : c.full+70;
        const end=duration ? start+duration+130 : apex+355;
        if (duration) staged.lift=c.height*arc((t-start)/duration);
        if (index===5 && heart) staged.lift+=.013*arc((t-start-duration-35)/153);
        staged.angle=c.tilt*(ease((t-25)/(apex-25))-ease((t-apex)/(end-apex))-
          (duration ? .27*arc(t/c.mid) : 0));
      }
      return {plain,staged,active,cue,stop,length:stop+370};
    }

    function renderer(images,makeCanvas,size) {
      const cache=new Map();
      // Adjust translation against the feet and the upper contour. Keep each pose's silhouette.
      const delta=heart ? [[17,0],[3,-1],[2,-1],[2,0],[4,-2],[4,0],[3,-1],[8,-4]] :
                          [[1,-2],[1,0],[1,1],[1,0],[3,-1],[0,-1],[0,0],[2,-1]];
      function pose(body,eyes) {
        const output=makeCanvas(size,size), pen=output.getContext('2d');
        // The in-between yawn was drawn from the final pose, so it shares its foot alignment.
        const [dx,dy]=heart && body==='08-sleepy' ? [7,-5] :
          delta[clips.findIndex(c=>c.key+'-end'===body)] || [0,0];
        pen.imageSmoothingQuality='high';
        pen.drawImage(images[body],size*dx/1254,size*dy/1254,size,size);
        if (!eyes) return output;

        // Keep the original pupils and brows opaque. Feather only the surrounding clay.
        const patch=makeCanvas(size,size), m=patch.getContext('2d');
        const blink=eyes==='half' || eyes==='closed';
        // Cover the resting pupil, even when the new lid sits higher.
        const regions=heart ?
          [[.434,.420,.050,.065],[.674,.362,.042,.058]] :
          [[.357,.398,.09,.119],[.579,.392,.09,.122]];
        if (!blink) {
          if (heart) {
            regions.push([.423,.351,.114,.104],[.635,.303,.116,.103]);
            if (eyes==='07-surprise') {
              regions.push([.398,.254,.08,.065],[.654,.233,.08,.064],[.432,.381,.069,.078]);
            }
            // Cover raised cheeks as a unit, keeping the smile and hands out of the mask.
            if (['01-joy','02-sad','03-flustered','08-sleepy'].includes(eyes)) {
              regions.push([.429,.420,.084,.073]);
            }
            if (['01-joy','02-sad','08-sleepy'].includes(eyes)) regions.push([.35,.51,.111,.086]);
            if (eyes==='05-flutter' || eyes==='06-cheer') {
              regions.push([.649,.36,.05,.064]);
            } else {
              const cheekHeight = eyes==='01-joy' ? .063 : eyes==='02-sad' ? .101 : .083;
              regions.push([.743,.431,.103,cheekHeight]);
              if (eyes!=='01-joy') regions.push([.648,.381,.079,.073]);
            }
          } else {
            // The top corner of Not's smile is very close to the right eye.
            if (eyes==='01-joy') regions[1]=[.588,.407,.055,.110];
            regions.push([.354,.315,.095,.091],[.584,.32,.096,.108]);
          }
          if (['02-sad','03-flustered','04-thinking'].includes(eyes)) {
            regions.push(heart ? [.561,.463,.072,.054] : [.474,.504,.060,.029]);
          }
        }
        for (const [x,y,rx,ry] of regions) {
          m.save();
          m.translate(x*size,y*size);
          m.scale(rx*size,ry*size);
          const edge=m.createRadialGradient(0,0,.84,0,0,1);
          edge.addColorStop(0,'rgba(0,0,0,1)');
          edge.addColorStop(1,'rgba(0,0,0,0)');
          m.fillStyle=edge;
          m.fillRect(-1,-1,2,2);
          m.restore();
        }
        m.globalCompositeOperation='source-in';
        m.imageSmoothingQuality='high';
        m.drawImage(images[eyes],0,0,size,size);
        pen.globalCompositeOperation='source-atop';
        pen.drawImage(patch,0,0);
        return output;
      }
      return function draw(ctx,state,x,floor,side) {
        const token=state.body+'/'+state.eyes;
        if (!cache.has(token)) cache.set(token,pose(state.body,state.eyes));
        const rad=state.angle*Math.PI/180;
        // Scale uniformly to a common standing height, rotating around the weight-bearing foot.
        const length=side*(heart ? 1.064 : .978);
        const anchor=heart ? .497 : .483;
        const weight=Math.sign(rad)*(heart ? .124 : .153);
        ctx.save();
        ctx.translate(x+length*weight,floor-side*state.lift);
        ctx.rotate(rad);
        ctx.imageSmoothingQuality='high';
        ctx.drawImage(cache.get(token),-length*(anchor+weight),-length*(heart ? .893 : .946),length,length);
        ctx.restore();
      };
    }
    return {id,name,files,clips,sample,renderer};
  }
  return {character};
})();
