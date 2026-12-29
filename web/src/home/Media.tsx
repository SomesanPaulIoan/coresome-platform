import { useEffect, useRef, useState } from "react";
import { Play, X } from "lucide-react";

const clips = {
  reel: {
    title: "Made on Coresome · Showreel",
    mp4: "/home/reel.mp4",
    description: "An edited montage of published Wan video, FLUX and Qwen image studies and a tram still. Cropped and scaled for the screen, with the original score and wind from Light over the Ridge.",
  },
  ridge: {
    title: "Light over the Ridge",
    mp4: "/home/ridge.mp4",
    description: "The camera follows a snow-covered ridge into the sunrise. Mountain wind and an original instrumental score accompany the flight.",
  },
  coast: {
    title: "First Light",
    mp4: "/docs/benchmarks/first-light.mp4",
    description: "A silent coastline study. The camera glides along a palm-lined beach at sunrise.",
  },
  workflow: {
    title: "Editing Light over the Ridge",
    mp4: "/home/workflow.mp4",
    description: "A silent browser recording from the first cut. The editor adds sound to the timeline, then previews the sequence. A short wait is omitted.",
  },
};

export type Clip = keyof typeof clips;

export function PlayIcon() {
  return <span aria-hidden="true" className="home-play"><Play size={19} fill="currentColor" /></span>;
}

export function Screening({ clip, onClose }: { clip: Clip; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  const [failed, setFailed] = useState(false);
  const { title, mp4, description } = clips[clip];
  useEffect(() => {
    const dialog = ref.current!;
    const trigger = document.activeElement;
    dialog.showModal();
    return () => {
      dialog.close();
      if (trigger instanceof HTMLElement) trigger.focus({ preventScroll: true });
    };
  }, []);
  return (
    <dialog ref={ref} className="home-player" aria-labelledby="film-title"
      onCancel={onClose} onClick={e => { if (e.target === e.currentTarget) onClose(); }}>
      <div>
        <header>
          <h2 id="film-title">{title}</h2>
          <button type="button" aria-label="Close video" onClick={onClose}><X /></button>
        </header>
        {failed ? <p role="alert">Playback failed. <a href={mp4}>Open the MP4</a></p> :
          <video aria-label={title} aria-describedby="film-description" controls playsInline muted autoPlay
            onError={event => { if (event.target === event.currentTarget) setFailed(true); }}>
            <source type="video/webm" src={`/home/${clip}.webm`} />
            <source type="video/mp4" src={mp4} onError={() => setFailed(true)} />
            {(clip === "ridge" || clip === "reel") && <track kind="captions" src={`/home/${clip}.vtt`} srcLang="en" label="English" />}
          </video>}
        <p id="film-description">{description}</p>
      </div>
    </dialog>
  );
}

export function Poster({ name, alt }: { name: "ridge" | "coast" | "studio" | "observatory" | "tram"; alt: string }) {
  const [small, large] = name === "studio" ? [720, 1440] : name === "ridge" ? [640, 1120] : [480, 832];
  return <img loading="lazy" decoding="async" alt={alt} src={`/home/${name}-${large}.webp`}
    srcSet={`/home/${name}-${small}.webp ${small}w, /home/${name}-${large}.webp ${large}w`}
    sizes="(max-width: 760px) 94vw, (max-width: 1440px) 48vw, 720px" />;
}
