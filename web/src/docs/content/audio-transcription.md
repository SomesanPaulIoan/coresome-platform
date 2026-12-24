# Audio transcription with Whisper

The Audio & Transcription workspace provides a guided faster-whisper Large v3 workflow on a dedicated Coresome GPU. It accepts audio, produces timestamped segments and exports text formats without exposing a public inference endpoint.

## Objective

Upload a short authorized audio file, transcribe it with automatic or selected language detection, inspect timestamped output and download TXT, SRT or VTT.

## Prerequisites

- An approved account and a READY Audio & Transcription instance.
- A compatible GPU from the current application catalog.
- A short audio file you are authorized to process; the guided interface lists accepted formats.
- Enough encrypted SSD for the audio, temporary decoding files and outputs.

## Recommended configuration

One RTX 4080, RTX 4080 SUPER, RTX 4090 or RTX 5080 is sufficient for the qualified Whisper Large v3 profile where the catalog lists it. The standard package includes up to 8 vCPU, RAM equal to nominal GPU memory and 20 GiB encrypted SSD.

Audio files and generated transcripts stay under the encrypted workspace. Model weights come from the qualified shared cache and do not consume your customer SSD quota. For long recordings, plan temporary decode and output space before uploading.

## Supported GPU requirements

Use the application's qualified GPU configurations. The qualification covers the pinned faster-whisper image and model revision; uploading a custom model or changing the inference package in the base image is outside that guarantee.

## Step-by-step instructions

### 1. Deploy and open the application

Open **Apps**, choose **Audio & Transcription**, select a compatible GPU and deploy. Wait for **READY**, then open the guided workspace. Opening the application does not create another GPU reservation.

### 2. Upload audio

Choose a file or drag it into the upload area. The qualified workspace supports WAV, MP3, M4A, FLAC, OGG, Opus, WebM and MP4 audio containers. The large model expects actual audio; a container with an empty or unsupported audio stream can fail during decoding.

Wait for the upload to report completion. The storage indicator shows workspace usage; an incomplete upload is not a valid transcription input.

### 3. Choose language and transcribe

Leave language detection on **Auto** for mixed or unknown speech, or select a supported language such as Romanian (`ro`) or English (`en`) when you know it. Start the job and monitor its progress. The model must load on first use, so the first request can be slower than later requests in the same instance.

### 4. Inspect and export

Review the transcript and timestamped segments in the result area. Download the output as:

- **TXT** for plain text;
- **SRT** for subtitle timing;
- **VTT** for WebVTT web captions.

Each output is the transcript of the uploaded audio. Verify names, numbers and domain terms before relying on an automated result.

### 5. Verify GPU use and files

From **Web Terminal**:

~~~bash
nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv
find /workspace -maxdepth 3 -type f \( -name '*.txt' -o -name '*.srt' -o -name '*.vtt' \) -printf '%p %s bytes\n'
~~~

The worker should show an allocated GPU process while running, and exported files should be visible under the workspace and File Manager.

## Expected output

A concise test clip produces transcript segments with timestamps and at least one downloadable TXT, SRT or VTT file. The exact text and timings depend on audio quality, language, model state and decoding; the workspace reports measured execution rather than promising a fixed speed.

## Troubleshooting

- **Upload rejected:** check the listed container and file size, and confirm the transfer finished.
- **Decode failure:** convert the source to a standard WAV or FLAC file and try again. Corrupt or DRM-protected media is not a supported input.
- **Wrong language:** select the known language rather than relying on automatic detection for very short or noisy clips.
- **GPU not visible:** wait for READY, inspect `nvidia-smi`, and use the supplied image.
- **Output quota reached:** download and remove unnecessary files, or increase reserved SSD before a larger project.

## Cleanup

Download the transcript formats you need. Use **Stop** to release the GPU while retaining the encrypted workspace, or **Terminate** to destroy the audio and outputs permanently. If the material is confidential, delete it from the workspace when you have finished and terminate the instance if it is no longer needed.

## Cost considerations

Billing follows the READY instance, not the number of minutes of audio. Model load and repeated jobs in the same instance share the GPU reservation. Batch a set of short recordings when appropriate, then Stop when the session is complete. Stopped storage remains billable until termination.
