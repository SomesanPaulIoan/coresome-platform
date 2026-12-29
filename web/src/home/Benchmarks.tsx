import { ArrowUpRight } from "lucide-react";
import { Link } from "../router";

// Independent qualification runs, not a hardware ranking. The corresponding records
// and timing boundaries are listed in docs/PHASE_26_2_RELEASE.md.
export function Benchmarks() {
  return <section className="workload-results" aria-labelledby="results-title">
    <div className="home-heading">
      <h2 id="results-title">Measured workloads</h2>
      <Link to="/docs/benchmark-methodology" className="home-link">How we measure <ArrowUpRight/></Link>
    </div>
    <div className="result-grid">
      <article>
        <h3>LLM inference</h3>
        <p>Qwen3 32B AWQ · 2 × RTX 4080 SUPER</p>
        <strong>15.647 <span>output tokens/s</span></strong>
        <p>One request with 25 input and 64 output tokens. Decoding was timed after the first token, which arrived in 81.921 ms. Eight concurrent requests delivered 116.921 output tokens/s in total.</p>
        <details><summary>Runtime and context</summary>
          <p>vLLM 0.36.0, FP16 execution, two GPUs on one NUMA node. A separate prompt test reached 3,524 tokens within the 4,096-token limit.</p></details>
      </article>
      <article>
        <h3>LoRA fine-tuning</h3>
        <p>Qwen3 0.6B · 1 × RTX 5080</p>
        <strong>61.37 <span>training tokens/s</span></strong>
        <p>Resumed from checkpoint 3 through step 20 with 26 training examples and six validation examples. The adapter was exported successfully.</p>
        <details><summary>Training settings</summary>
          <p>FP16, 128-token sequence limit, microbatch of one and two gradient accumulation steps. This small test verifies the workflow. Model quality depends on your dataset.</p></details>
      </article>
      <article>
        <h3>GPU communication</h3>
        <p>PyTorch all-reduce · 4 × RTX 4090</p>
        <strong>29.56 <span>ms per operation</span></strong>
        <p>Each GPU contributed 64 MiB on the same host. This is the slowest participant’s median across ten measured iterations after three warmups.</p>
        <details><summary>Software and transport</summary>
          <p>PyTorch 2.14.0, CUDA 13.0 and NCCL 2.30.7. The test recorded shared-memory and socket transport. End-to-end training includes other work.</p></details>
      </article>
    </div>
    <p className="home-note">These are separate tests. Model, precision, context and concurrency affect performance. <Link to="/docs/compute-benchmarks">See all benchmarks, including image and video generation</Link>.</p>
  </section>;
}
