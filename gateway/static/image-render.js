// Coordinates are always document pixels. Only the preview may use a reduced backing store.
export const clamp = (v, min, max) => Math.min(max, Math.max(min, v));
export function canvas(w, h) {
  const c = document.createElement("canvas");
  c.width = w;
  c.height = h;
  return c;
}
export function blob(c, type = "image/png", quality = .96) {
  return new Promise((resolve, reject) => c.toBlob(b => {
    if (!b || b.type !== type) reject(new Error("This browser cannot encode the selected format."));
    else resolve(b);
  }, type, quality));
}
export function load(src) {
  const img = new Image();
  img.decoding = "async";
  img.src = src;
  return img.decode().then(() => img, () => { throw new Error("Missing or unreadable image. Restore the original media."); });
}
export function transform(ctx, l) {
  ctx.translate(l.x + l.w / 2, l.y + l.h / 2);
  ctx.rotate(l.angle * Math.PI / 180);
  ctx.scale(l.flipX ? -1 : 1, l.flipY ? -1 : 1);
  ctx.translate(-l.w / 2, -l.h / 2);
}
export function point(layer, x, y) {
  const dx = x - layer.x - layer.w/2, dy = y - layer.y - layer.h/2;
  const a = -layer.angle * Math.PI / 180;
  return [layer.w/2 + (dx*Math.cos(a)-dy*Math.sin(a))*(layer.flipX?-1:1),
          layer.h/2 + (dx*Math.sin(a)+dy*Math.cos(a))*(layer.flipY?-1:1)];
}
export const adjustments = ["exposure","brightness","contrast","saturation","vibrance","temperature","tint",
  "highlights","shadows","whites","blacks","gamma","sharpness","noise","vignette"];
async function adjust(ctx, w, h, settings) {
  if (!settings || !adjustments.some(k => settings[k])) return;
  const values = adjustments.map(k => (settings[k] || 0)/100);
  const [exp,bright,con,sat,vib,temp,tint,high,low,white,black,gamma,sharp,noise,vignette] = values;
  const gain = 2 ** (2*exp), power = 2 ** -gamma, contrast = 2 ** (con*2);
  const source = ctx.getImageData(0,0,w,h), p = source.data;
  const dest = ctx.createImageData(w,h), out = dest.data;
  for (let y=0; y<h; y++) {
    if (y && y%256===0 && w*h>1500000) await new Promise(resolve => setTimeout(resolve, 0));
    for (let x=0, i=y*w*4; x<w; x++,i+=4) {
      const r=p[i], g=p[i+1], b=p[i+2];
      if (!p[i+3]) continue;
      const l = (.2126*r+.7152*g+.0722*b);
      const t = l/255;
      const saturation = 1+sat+vib*(1-(Math.max(r,g,b)-Math.min(r,g,b))/255);
      const radial = ((2*x/w-1)**2 + (2*y/h-1)**2)/2;
      const bias = 80*bright+65*(high*t*t+low*(1-t)**2+white*t**6+black*(1-t)**6)-135*vignette*radial;
      for (let ch=0;ch<3;ch++) {
        const j=i+ch;
        let v=l+(p[j]-l)*saturation;
        if ((sharp||noise) && x && x<w-1 && y && y<h-1) {
          const detail = p[j]-(p[j-4]+p[j+4]+p[j-w*4]+p[j+w*4])*.25;
          v += detail*(sharp*1.6-noise*Math.max(0,1-Math.abs(detail)/36));
        }
        v += ch===0 ? 35*temp+12*tint : ch===1 ? -24*tint : -35*temp+12*tint;
        out[j] = 255 * clamp(((v*gain-127.5)*contrast+127.5+bias)/255,0,1)**power;
      }
      out[i+3]=p[i+3];
    }
  }
  ctx.putImageData(dest,0,0);
}

export async function render(doc, image, {scale=1, only, background, stale=()=>false}={}) {
  const w=Math.round(doc.width*scale), h=Math.round(doc.height*scale);
  const surface=canvas(w,h), ctx=surface.getContext("2d");
  if (background) {ctx.fillStyle=background;ctx.fillRect(0,0,w,h);}
  for (const l of doc.layers) {
    if (l.hidden || (only && l.id!==only)) continue;
    if (stale()) return null;
    const density=Math.min(scale,4096/Math.max(l.w,l.h));
    const sw=Math.max(1,Math.round(l.w*density)), sh=Math.max(1,Math.round(l.h*density));
    const local=canvas(sw,sh), c=local.getContext("2d",{willReadFrequently:true});
    c.imageSmoothingQuality="high";
    c.scale(sw/l.w,sh/l.h);
    c.fillStyle=l.color||"#ffffff";
    if(l.type==="image") c.drawImage(await image(l.src),0,0,l.w,l.h);
    else if(l.type==="text") {
      c.textBaseline="top"; c.textAlign=l.align;
      c.font=(l.bold?"700 ":"400 ")+l.size+"px "+l.font;
      l.text.split("\n").forEach((line,n)=>c.fillText(line,l.align==="left"?0:l.align==="right"?l.w:l.w/2,n*l.size*1.18,l.w));
    } else if(l.shape==="ellipse") {
      c.beginPath(); c.ellipse(l.w/2,l.h/2,l.w/2,l.h/2,0,0,Math.PI*2); c.fill();
    } else c.fillRect(0,0,l.w,l.h);
    if(l.mask) {
      c.globalCompositeOperation="destination-out";
      c.drawImage(await image(l.mask),0,0,l.w,l.h);
    }
    await adjust(c,sw,sh,l.adjust);
    if (stale()) return null;
    ctx.save(); ctx.scale(scale,scale); transform(ctx,l);
    ctx.globalAlpha=l.opacity; ctx.globalCompositeOperation=l.blend;
    ctx.imageSmoothingQuality="high";
    if(l.shadow) {
      ctx.shadowOffsetY=l.shadow*scale*.45; ctx.shadowBlur=l.shadow*scale; ctx.shadowColor="#0007";
    }
    ctx.drawImage(local,0,0,l.w,l.h); ctx.restore();
    local.width=local.height=1;
  }
  return surface;
}

// Select only connected backdrop pixels. Disconnected highlights inside the subject stay intact.
export function backdrop(source, tolerance) {
  const w=source.width,h=source.height, n=w*h;
  const data=source.getContext("2d").getImageData(0,0,w,h).data;
  const queue=new Uint32Array(n), seen=new Uint8Array(n);
  const corners=[0,w-1,n-w,n-1].map(i=>data.slice(4*i,4*i+3));
  const mask=canvas(w,h), ctx=mask.getContext("2d"), result=ctx.createImageData(w,h);
  let length=0;
  function add(i) {
    if(seen[i]) return;
    seen[i]=1;
    const k=4*i;
    if(data[k+3] && !corners.some(rgb=>Math.max(Math.abs(data[k]-rgb[0]),Math.abs(data[k+1]-rgb[1]),
        Math.abs(data[k+2]-rgb[2]))<=tolerance)) return;
    result.data[k+3]=255;
    queue[length++]=i;
  }
  for(let x=0;x<w;x++){add(x);add(n-w+x);}
  for(let y=0;y<h;y++){add(y*w);add(y*w+w-1);}
  for(let p=0;p<length;p++){
    const i=queue[p];
    if(i%w) add(i-1);
    if(i%w<w-1) add(i+1);
    if(i>=w) add(i-w);
    if(i<n-w) add(i+w);
  }
  ctx.putImageData(result,0,0);
  return mask;
}

// Two one-dimensional passes keep feather and morphology memory linear in the image size.
export function refine(mask, kind, radius) {
  const w=mask.width,h=mask.height,ctx=mask.getContext("2d"),im=ctx.getImageData(0,0,w,h);
  const p=im.data;
  if(kind==="Invert") {
    for(let i=3;i<p.length;i+=4)p[i]=255-p[i];
  } else {
    let a=new Uint8ClampedArray(w*h), b=new Uint8ClampedArray(w*h);
    for(let i=0;i<a.length;i++)a[i]=p[4*i+3];
    for(const horizontal of [true,false]){
      const stride=horizontal?1:w, size=horizontal?w:h;
      for(let j=0;j<(horizontal?h:w);j++){
        const origin=horizontal?j*w:j;
        const read=x=>a[origin+clamp(x,0,size-1)*stride];
        let sum=0;
        if(kind==="Feather")for(let d=-radius;d<=radius;d++)sum+=read(d);
        for(let x=0;x<size;x++){
          let value;
          if(kind==="Feather"){
            value=sum/(2*radius+1);sum+=read(x+radius+1)-read(x-radius);
          }else{
            value=read(x);
            for(let d=-radius;d<=radius;d++)value=kind==="Grow"?Math.max(value,read(x+d)):Math.min(value,read(x+d));
          }
          b[origin+x*stride]=value;
        }
      }
      [a,b]=[b,a];
    }
    for(let i=0;i<a.length;i++)p[4*i+3]=a[i];
  }
  ctx.putImageData(im,0,0);
}
