import { useEffect, useRef, useState } from "react";
import { Pause, Play } from "lucide-react";

// Start once, after the poster, on visible desktops only. Never download the feature here.
export function HeroMotion({ obstructed }: { obstructed: boolean }) {
  const hero = useRef<HTMLDivElement>(null);
  const video = useRef<HTMLVideoElement>(null);
  const [started, start] = useState(false);
  const [playing, setPlaying] = useState(false);
  const [visible, show] = useState(false);
  const [failed, fail] = useState(false);
  useEffect(() => {
    const target = hero.current!;
    const reduced = matchMedia("(prefers-reduced-motion: reduce)");
    const desktop = matchMedia("(min-width: 1025px) and (hover: hover)");
    const network = (navigator as Navigator & { connection?: { saveData: boolean; effectiveType?: string } }).connection;
    let inView = false, consumed = false, ready = false;
    function update() {
      if (!inView || document.hidden || reduced.matches || !desktop.matches) {
        video.current?.pause();
        if (reduced.matches) show(false);
      } else if (ready && !consumed && !network?.saveData && (!network?.effectiveType || network.effectiveType === "4g")) {
        consumed = true;
        start(true);
      }
    }
    const timer = window.setTimeout(() => { ready = true; update(); }, 2300);
    const observer = new IntersectionObserver(([entry]) => { inView = entry.isIntersecting; update(); });
    observer.observe(target);
    document.addEventListener("visibilitychange",update);
    reduced.addEventListener("change",update);
    desktop.addEventListener("change",update);
    return () => {
      clearTimeout(timer);
      observer.disconnect();
      document.removeEventListener("visibilitychange",update);
      reduced.removeEventListener("change",update);
      desktop.removeEventListener("change",update);
    };
  }, []);
  useEffect(() => { if (obstructed) video.current?.pause(); }, [obstructed]);
  return <div ref={hero} className="hero-motion">
    {started && !failed && <video aria-hidden="true" tabIndex={-1} ref={video} className={"hero-still " + (visible ? "visible" : "")}
      autoPlay={!obstructed} muted playsInline disablePictureInPicture
      onPlaying={()=>{show(true);setPlaying(true);}} onPause={()=>setPlaying(false)}
      onEnded={()=>{show(false);setPlaying(false);}} onError={e=>{if(e.currentTarget===e.target) fail(true);}}>
      <source src="/home/hero.webm" type="video/webm"/><source src="/home/hero.mp4" type="video/mp4" onError={()=>fail(true)}/>
    </video>}
    {started && !failed && <button className="motion-toggle" aria-label={playing?"Pause background video":"Play background video"}
      onClick={()=>{const v=video.current!; if(v.paused) void v.play().catch(()=>fail(true)); else v.pause();}}>
      {playing ? <Pause size={15}/> : <Play size={15}/>}</button>}
  </div>;
}
