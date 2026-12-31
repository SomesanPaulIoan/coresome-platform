# Private finishing experiments

## From generated pictures to a timeline

`scripts.phase299.master ROOT TARGET.mp4 rig2-first/stride` checks the closed internal receipt, exact worker, grid, length, artifact digest and input clock. For a five-second standalone take it encodes [0,120) at 24 fps. Ten seconds uses [0,240). Only the four rows at each edge are removed, with corresponding chroma rows. Delivery is a fresh H.264 encode. Decode the result, check the number and timestamp of every picture and compare each side of each cut against the selected source. Endpoint luma error must remain below five levels. The original, including any extra context, stays available.

For a chain add the child take names and `--chain`. The first five-second parent uses [1,121) to include the last picture seen by the child. Later clips remove every one of their 9 or 17 context pictures. Each immediate source name and hash must match. This produces the requested duration on a continuous clock. It does not repair errors made during inference.

## One guided colour selection

On the 4090 walking take, select the teal fabric at (1260, 450) on the first 1920 × 1080 picture. Use a colour sample, a connected selection and optical flow to track the region. The first implementation picked up reflected colour on the inside of the forearm around picture 25. Removing narrow connections and checking the component against the transported prior mask kept that reflection out of the revised selection. The reflection itself remains teal. This can look inconsistent after recolouring.

[Revised track and output receipts](evidence/phase299/violet.json) cover 120 pictures. Minimum overlap with the transported estimate was 0.9674. Maximum luma deviation was 0.49 levels. The pre-encode check compared every RGB sample outside the feather with the input and found zero changes. Compression can still change decoded neighbours. No human ground-truth mask was used. This is a colour-guided edit on one distinct garment, with a fail-closed check when tracking breaks. It does not establish semantic segmentation, physical relighting or reliable occlusions. The room preserves both versions of the mask. Reproduce in a new directory with `scripts.phase299.wardrobe ROOT OUT`. Neither study is a new customer operation.
