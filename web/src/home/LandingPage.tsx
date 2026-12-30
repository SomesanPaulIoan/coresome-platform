import { useState } from "react";
import {
  Activity, ArrowRight, ArrowUpRight, AudioLines, BookOpen, BrainCircuit, ChartNoAxesCombined,
  CircleHelp, Clapperboard, Code2, GraduationCap, LifeBuoy, SlidersHorizontal,
} from "lucide-react";
import { formatUsd } from "../api";
import { Link } from "../router";
import { Infrastructure } from "./Infrastructure";
import { Cloud, Journeys, useRates, type Rates } from "./Compute";
import { HeroMotion } from "./HeroMotion";
import { type Clip, PlayIcon, Poster, Screening } from "./Media";

type Play = { play: (clip: Clip) => void };

function Hero({ play, price, busy }: Play & {price?: number | null; busy: boolean}) {
  return (
    <section className="home-hero" aria-labelledby="home-title">
      <img className="hero-still" alt="" fetchPriority="high" width="1920" height="1080"
        src="/home/ridge-1120.webp" sizes="(max-width: 760px) 100vw, 82vw"
        srcSet="/home/ridge-640.webp 640w, /home/ridge-1120.webp 1120w, /home/ridge-1920.webp 1920w" />
      <HeroMotion obstructed={busy}/>
      <div className="home-width">
        <div className="hero-copy">
          <p className="home-overline">European GPU cloud</p>
          <h1 id="home-title">Your ideas.<br />Our infrastructure<span>.</span></h1>
          <p>Create films, run AI models, train neural networks and build with dedicated NVIDIA GPUs we own and operate in Europe.</p>
          <div className="home-actions">
            <Link to="/apps" className="home-button">Explore AI Apps <ArrowRight /></Link>
            <Link to="/gpu-cloud" className="home-button secondary">Explore GPU Cloud <ArrowUpRight /></Link>
          </div>
          <div className="hero-price"><Link to="/pricing">{price ? <>Dedicated GPUs from <strong>{formatUsd(price)}/hour.</strong> Pay as you go.</> : "View hourly pricing"}</Link>
            <Link to="/early-access">Founding Beta <ArrowUpRight size={13}/></Link></div>
        </div>
        <button className="hero-watch" onClick={() => play("ridge")} aria-label="Watch Light over the Ridge">
          <PlayIcon />
          <span><strong>Light over the Ridge</strong><small>Made in Coresome Creator Studio.</small></span>
        </button>
      </div>
    </section>
  );
}

function StudioRates({ packages, studioLoading: loading }: Rates) {
  return <div className="studio-options">
    {(["Essential", "Pro"] as const).map(tier => {
      const rates = packages.filter(({config}) => config.creative_workspace?.tier === tier).map(({config}) => config.hourly_usd);
      return <Link key={tier} to="/apps/video" className="studio-option">
        <h3>{tier} <ArrowUpRight size={18}/></h3>
        <p>{tier === "Essential" ? "One GPU for short clips and image animation with compact models such as Wan 2.2 TI2V 5B." : "Multiple GPUs for Wan 2.2 A14B models and conditioned shot continuation on compatible configurations."}</p>
        <span>{rates.length ? <>From <strong>{formatUsd(Math.min(...rates))}</strong> / hour</> : loading ? "Checking rates…" : "Check Studio pricing"}</span>
      </Link>;
    })}
  </div>;
}

const chapters = [
  ["Generate", "Start with a description, generate a shot and select the clip you want to keep."],
  ["Continue", "Use the last visible frame to guide the next shot. Switch between qualified models in a compatible workspace or animate an imported image."],
  ["Edit", "Arrange the clips on the timeline. Trim the ends, split a shot and add a transition."],
  ["Score", "Generate a soundtrack, layer in environmental sounds and add multilingual narration or captions."],
  ["Export", "Balance dialogue, music and ambience against the picture, preview the cut and export your finished MP4."],
];
function Studio({ play, rates }: Play & { rates: Rates }) {
  const [chapter, choose] = useState(0);
  return (
    <section className="home-studio" aria-labelledby="studio-title">
      <div className="home-width home-section">
        <div className="studio-intro">
          <div>
            <p className="home-overline">Creator Studio</p>
            <h2 id="studio-title">From idea to finished film.</h2>
            <div className="studio-features">
              <p><Clapperboard />Generate video from text or an image. Continue a shot from its last frame and switch models in a compatible workspace.</p>
              <p><AudioLines />Compose an original AI score, synthesize environmental sounds and add narration in five languages.</p>
              <p><SlidersHorizontal />Trim and split clips, add transitions and captions, then mix audio and video on a multitrack timeline and export an MP4.</p>
            </div>
            <Link to="/apps/video" className="home-link">Explore Creator Studio <ArrowRight /></Link>
          </div>
          <button className="studio-preview" onClick={() => play("workflow")}>
            <Poster name="studio" alt="The mountain sequence and music track in the Creator Studio timeline" />
            <span><PlayIcon />Watch the editing workflow <small>00:24</small></span>
          </button>
        </div>
        <div className="studio-tour">
          <div className="demo-controls" role="group" aria-label="Creator Studio workflow">{chapters.map(([name],i)=>
            <button key={name} onClick={()=>choose(i)} aria-pressed={i===chapter}><span>0{i+1}</span> {name}</button>)}</div>
          <p aria-live="polite">{chapters[chapter][1]}</p>
        </div>
        <StudioRates {...rates} />
        <p className="home-note">Both tiers include the full editor. Studio requires approval during Founding Beta. Your signed quote confirms hardware and price. <Link to="/docs/creator-studio-projects">Studio guide</Link></p>
      </div>
    </section>
  );
}

function Films({ play }: Play) {
  return (
    <section id="showcase" tabIndex={-1} className="home-films home-width home-section" aria-labelledby="films-title">
      <p className="home-overline">Screening room</p>
      <div className="home-heading"><h2 id="films-title">Made on Coresome.</h2>
        <button className="home-link reel-control" onClick={()=>play("reel")}><PlayIcon/> Watch the showreel</button></div>
      <div className="film-grid">
        <article>
          <button aria-label="Play Light over the Ridge" onClick={() => play("ridge")}>
            <Poster name="ridge" alt="A snow ridge lit by the rising sun above a sea of clouds" />
            <PlayIcon /><small>00:18</small>
          </button>
          <h3>Light over the Ridge</h3>
          <p className="film-facts">18.25 seconds · upscaled 1080p export · 4 × RTX 4090</p>
          <p className="film-cost"><strong>≈ $0.99</strong> in measured compute rental cost</p>
          <p>Internal qualification credit covered generation, editing and review. No customer paid for this demonstration. Actual costs vary.</p>
          <details>
            <summary>How we made it</summary>
            <p>One Wan 2.2 T2V-A14B FP8 shot and five conditioned continuations made six shots. ACE-Step 1.5 Turbo supplied the score over synthesized wind. Native generation used 832 × 480. The 832 × 468 picture was upscaled for the 18.25-second 1080p export. This preview is 720p.</p>
            <p>The 24 fps export runs for 438 frames. READY time was 42 minutes 35 seconds across two sessions.</p>
          </details>
          <Link className="home-link" to="/showcase/light-over-the-ridge">View project <ArrowRight/></Link>
        </article>
        <article>
          <button aria-label="Play the First Light coastline study" onClick={() => play("coast")}>
            <Poster name="coast" alt="Sunrise over turquoise water and a palm-lined beach" />
            <PlayIcon /><small>00:06</small>
          </button>
          <h3>First Light</h3>
          <p>The camera glides along the beach as the sun catches the palms. This silent 6.38-second study comes from a single Wan 2.2 text-to-video take.</p>
          <Link className="home-link" to="/showcase/first-light">View project <ArrowRight /></Link>
        </article>
      </div>
      <Link to="/showcase" className="home-link gallery-link">Explore all projects <ArrowRight/></Link>
    </section>
  );
}

const tools = [
  { title: "LLM Inference", path: "llm", icon: BrainCircuit, copy: "Select a model in Playground and stream replies. Serve qualified models through vLLM and supported APIs." },
  { title: "AI Fine-Tuning", path: "training", icon: GraduationCap, copy: "Choose a dataset, resume LoRA or QLoRA checkpoints and evaluate exported adapters." },
  { title: "Audio & Transcription", path: "audio", icon: AudioLines, copy: "Export TXT, SRT or VTT with Whisper Large v3. Music and narration are available separately in Creator Studio." },
  { title: "AI Development", path: "development", icon: Code2, copy: "Check GPU memory, test PyTorch code and run CUDA workloads in JupyterLab or Terminal." },
];

function Applications({play}: Play) {
  return (
    <section id="apps" tabIndex={-1} className="home-apps" aria-labelledby="apps-title">
      <div className="home-width home-section">
        <div className="home-heading">
          <div><p className="home-overline">AI applications</p><h2 id="apps-title">What will you build?</h2></div>
          <Link className="home-link" to="/apps">All AI apps <ArrowRight /></Link>
        </div>
        <div className="apps-examples">
          <Link to="/apps/image">
            <Poster name="observatory" alt="FLUX.2 Klein 4B output of a glass observatory in the Alps" />
            <div><small>FLUX.2 Klein 4B</small><h3>Image Generation <ArrowUpRight /></h3>
              <p>Turn a prompt into a still or refine an existing image.</p></div>
          </Link>
          <Link to="/apps/video">
            <Poster name="tram" alt="Wan 2.2 frame of a tram reflected on wet cobblestones" />
            <div><small>Wan 2.2 TI2V 5B</small><h3>Video Generation <ArrowUpRight /></h3>
              <p>Animate a reference image or direct a new scene.</p></div>
          </Link>
        </div>
        <div className="sample-links">
          <Link className="home-link" to="/showcase/blue-hour">See a Qwen product image <ArrowUpRight/></Link>
          <button type="button" className="home-link" onClick={()=>play("coast")}><PlayIcon/> Watch a Wan camera move</button>
        </div>
        <div className="home-tools">
          {tools.map(({ title, path, icon: Icon, copy }) =>
            <Link key={path} to={`/apps/${path}`}><Icon /><div><h3>{title}</h3><p>{copy}</p></div><ArrowUpRight /></Link>)}
        </div>
        <Link className="home-link sound-link" to="/showcase/mountain-score"><AudioLines/> Listen to the Creator Studio soundtrack <ArrowUpRight/></Link>
      </div>
    </section>
  );
}

const resources = [
  { title: "Quickstart", path: "/docs/quickstart", icon: BookOpen, copy: "Choose a GPU, launch an instance and connect to your workspace." },
  { title: "Creator Studio", path: "/docs/creator-studio-projects", icon: Clapperboard, copy: "Create a project, arrange clips and export your first video." },
  { id: "benchmarks", title: "Benchmarks", path: "/docs/compute-benchmarks", icon: ChartNoAxesCombined, copy: "Compare measured results for inference, training and generation." },
  { id: "faq", title: "Frequently asked questions", path: "/faq", icon: CircleHelp, copy: "Find answers about access, pricing and storage." },
  { id: "status", title: "Service status", path: "/status", icon: Activity, copy: "Check the current health of Coresome services." },
  { id: "support", title: "Support", path: "/contact", icon: LifeBuoy, copy: "Get help with your account or a deployment." },
];

function Documentation() {
  return <section id="docs" tabIndex={-1} className="home-width home-section" aria-labelledby="docs-title">
    <div className="home-heading">
      <div><p className="home-overline">Documentation</p><h2 id="docs-title">Guides and support.</h2></div>
      <Link className="home-link" to="/docs">Browse all docs <ArrowRight /></Link>
    </div>
    <div className="home-tools">
      {resources.map(({ id, title, path, icon: Icon, copy }) =>
        <Link key={path} id={id} to={path}><Icon /><div><h3>{title}</h3><p>{copy}</p></div><ArrowUpRight /></Link>)}
    </div>
  </section>;
}

export function Why() {
  return <section id="about" tabIndex={-1} className="why home-width home-section"><p className="home-overline">Why Coresome</p>
    <h2>Infrastructure you can build on.</h2><div>
      <article><h3>One fleet, two ways in.</h3><p>We own and operate the servers in Romania. Use an integrated app or choose your developer environment on the same fleet.</p></article>
      <article><h3>Know what you rent.</h3><p>See the hourly rate and included resources before deploying. Each selected GPU is dedicated to your instance.</p></article>
      <article><h3>Choose with evidence.</h3><p>Compare real workloads and qualified multi-GPU configurations. See what was measured, down to the model and hardware.</p></article>
    </div></section>;
}

export function LandingPage() {
  const rates = useRates();
  const [clip, setClip] = useState<Clip | null>(null);
  return (
    <main className="home" itemScope itemType="https://schema.org/WebSite">
      <meta itemProp="name" content="Coresome" />
      <link itemProp="url" href="https://coresome.eu/" />
      <Hero play={setClip} price={rates.rates[0]?.price} busy={!!clip} />
      <Infrastructure />
      <Journeys />
      <Cloud {...rates} />
      <Studio play={setClip} rates={rates} />
      <Films play={setClip} />
      <Applications play={setClip} />
      <Documentation />
      <Why />
      <section className="home-final" aria-labelledby="beta-title">
        <div className="home-width">
          <p className="home-overline">Founding Beta</p>
          <h2 id="beta-title">Get started with $10 in free compute credits.</h2>
          <p>Join the Founding Beta. Approved new customers receive credit when they activate their account.</p>
          <div className="home-actions">
            <Link className="home-button" to="/early-access">Request access &amp; claim $10 <ArrowRight /></Link>
            <Link to="/register" className="home-link">Use invitation</Link>
            <Link className="home-link" to="/login">Sign in <ArrowUpRight /></Link>
          </div>
        </div>
      </section>
      {clip && <Screening clip={clip} onClose={() => setClip(null)} />}
    </main>
  );
}
