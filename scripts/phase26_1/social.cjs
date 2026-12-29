// Render the social cards with the same local fonts, lockup and approved frames as the site.
const {chromium} = require(process.cwd()+"/web/node_modules/playwright");
const fs=require("node:fs/promises");
const {pathToFileURL}=require("node:url");
const src=pathToFileURL(process.cwd()+"/web/src").href;
const media=pathToFileURL(process.cwd()+"/web/public").href;
const ridge="home/ridge-1920.webp", studio="home/studio-1440.webp", coast="home/coast-832.webp";
const images={
  home:["European GPU cloud","Your ideas.<br>Our infrastructure.",ridge],
  gpu:["GPU rental in Europe","Dedicated GPU<br>compute.",null],
  studio:["Creator Studio","From idea to<br>finished film.",studio],
  gallery:["Project showcase","Made on<br>Coresome.",coast],
  ridge:["Creator Studio","Light over<br>the Ridge",ridge],
  coast:["Creator Studio","First Light",coast],
  lantern:["Video generation","Under the arch","docs/benchmarks/wan-a14b-lantern.jpg"],
  observatory:["Image generation","Alpine<br>observatory","docs/benchmarks/flux-klein-observatory.jpg"],
  "blue-hour":["Product imagery","Blue Hour","docs/benchmarks/qwen-2512-blue-hour.jpg"],
  sound:["Studio soundtrack","The sound of<br>the ridge",ridge],
  workflow:["Behind the film","Creative<br>workflow",studio],
  reel:["Showreel","Made on<br>Coresome.","home/tram-832.webp"],
};
(async()=>{
  const browser=await chromium.launch({channel:"chrome",args:["--disable-gpu"]});
  try{
    await fs.mkdir("web/public/social",{recursive:true});
    const p=await browser.newPage({viewport:{width:1200,height:630}});
    await p.goto(pathToFileURL(process.cwd()+"/web/index.html").href);
    for(const [key,[over,title,img]] of Object.entries(images)){
      const boards=Array.from({length:5},(_,i)=>`<div class="board" style="transform:translate(${i*35}px,${i*20}px) skewY(-21deg)"><i></i><i></i><i></i></div>`).join("");
      const markup=`<!doctype html><meta charset="utf-8"><style>
      @font-face{font-family:Jakarta;src:url("${src}/fonts/plus-jakarta-sans.woff2")}
      @font-face{font-family:Mono;src:url("${src}/fonts/ibm-plex-mono.woff2")}
      *{box-sizing:border-box}body{margin:0;color:white;background:#080e19;width:1200px;height:630px;position:relative;overflow:hidden;padding:62px 68px}
      .photo{position:absolute;top:0;right:0;height:100%;width:73%;object-fit:cover;object-position:center;mask-image:linear-gradient(90deg,transparent 0%,#0004 27%,#000 85%);z-index:-1}
      .brand{width:242px}.over{margin-top:110px;text-transform:uppercase;letter-spacing:3px;color:#90bfff;font:21px Mono}
      h1{font:650 81px/1.09 Jakarta;letter-spacing:-.05em;word-spacing:.04em;margin:19px 0 0;text-shadow:0 2px 32px #000b}
      small{position:absolute;bottom:55px;left:70px;font:18px Mono;color:#c5d5ea}
      .board{position:absolute;right:177px;top:204px;display:flex;align-items:center;justify-content:center;gap:14px;width:345px;height:146px;border:2px solid #6aaaff;background:#101e3a;box-shadow:-12px -10px 0 #30548e,-14px -12px 0 #8dbafd,0 30px 60px #102e7280}
      i{border-radius:50%;border:1px solid #9dbce9;background:repeating-conic-gradient(#2c569a 0 10deg,#101d39 11deg 20deg);width:90px;height:90px;display:grid;place-items:center}
      i:after{content:"";width:20px;height:20px;background:#578cff;border-radius:50%}
      </style>${img?`<img class="photo" src="${media}/${img}">`:boards}<img class="brand" src="${src}/brand/coresome-eu-horizontal-dark.svg"><div class="over">${over}</div><h1>${title}</h1><small>coresome.eu &nbsp; / &nbsp; Romania, EU</small>`;
      await p.setContent(markup);
      await p.evaluate(async()=>{await document.fonts.ready; await Promise.all([...document.images].map(x=>x.decode()));});
      await p.screenshot({path:"web/public/social/"+key+".jpg",quality:89});
    }
  }finally{await browser.close();}
})().catch(err=>{console.error(err.message);process.exit(1)});
