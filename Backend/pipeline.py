import os
import shutil
import subprocess
from pathlib import Path

from apiclient.errors import HttpError
from moviepy import (
    AudioFileClip,
    CompositeAudioClip,
    VideoFileClip,
    afx,
    concatenate_audioclips,
)
from uuid import uuid4

from gpt import generate_metadata, generate_script, get_search_terms
from logstream import log
from local_visuals import VisualsCancelled, create_illustrations, plan_prompts, render_image_sequence
from search import search_for_stock_videos
from tiktokvoice import tts
from utils import (
    BASE_DIR,
    PROJECT_ROOT,
    SONGS_DIR,
    SUBTITLES_DIR,
    TEMP_DIR,
    choose_random_song,
)
from video import combine_videos, generate_subtitles, generate_video, save_video
from youtube import upload_video


class PipelineCancelled(Exception):
    pass


def _download_stock_clips(subject: str, script: str, ai_model: str,
                          amount: int, guard_cancelled, emit) -> list[str]:
    search_terms = get_search_terms(subject, amount, script, ai_model)
    video_urls = []
    for search_term in search_terms:
        guard_cancelled()
        found_urls = search_for_stock_videos(search_term, os.getenv("PEXELS_API_KEY"), 15, 10)
        for url in found_urls:
            if url not in video_urls:
                video_urls.append(url)
                break
    if not video_urls:
        raise RuntimeError("No videos found to download.")
    video_paths = []
    emit(f"[+] Downloading {len(video_urls)} videos...", "info")
    for video_url in video_urls:
        guard_cancelled()
        try:
            video_paths.append(save_video(video_url))
        except Exception:
            emit(f"[-] Could not download video: {video_url}", "error")
    emit("[+] Videos downloaded!", "success")
    return video_paths


def run_generation_pipeline(
    data: dict,
    is_cancelled,
    on_log,
    amount_of_stock_videos: int = 5,
) -> str:
    def emit(message: str, level: str = "info") -> None:
        log(message, level)
        if on_log:
            on_log(message, level)

    def guard_cancelled() -> None:
        if is_cancelled and is_cancelled():
            raise PipelineCancelled("Video generation was cancelled.")

    paragraph_number = int(data.get("paragraphNumber", 1))
    ai_model = data.get("aiModel")
    n_threads = data.get("threads")
    subtitles_position = data.get("subtitlesPosition")
    text_color = data.get("color")
    use_music = data.get("useMusic", False)
    automate_youtube_upload = data.get("automateYoutubeUpload", False)

    emit("[Video to be generated]", "info")
    emit("   Subject: " + data["videoSubject"], "info")
    emit("   AI Model: " + str(ai_model), "info")
    emit("   Custom Prompt: " + data["customPrompt"], "info")

    guard_cancelled()

    voice = data.get("voice", "")
    voice_prefix = voice[:2]

    if not voice:
        emit('[!] No voice was selected. Defaulting to "en_us_001"', "warning")
        voice = "en_us_001"
        voice_prefix = voice[:2]

    script = data.get("scriptText") or generate_script(
        data["videoSubject"],
        paragraph_number,
        ai_model,
        voice,
        data["customPrompt"],
    )

    if not script:
        raise RuntimeError(
            "Could not generate a script. Try a different model or prompt."
        )

    emit(f"[Narration script] {script}", "info")

    visual_mode = data.get("visualMode", os.getenv("VISUAL_MODE", "stock"))
    caption_style = data.get("captionStyle", "minimal")
    if caption_style not in {"minimal", "none", "classic"}:
        raise ValueError("Estilo de subtítulos no válido.")
    image_paths = []
    video_paths = []
    local_stock_dir = os.getenv("LOCAL_STOCK_DIR", "").strip()
    if visual_mode == "illustrated":
        count = int(data.get("sceneCount", 4))
        if not 1 <= count <= 8:
            raise ValueError("Usa entre una y ocho escenas.")
        prompts = data.get("scenePrompts") or plan_prompts(script, data["videoSubject"], ai_model, count)
        if not isinstance(prompts, list) or len(prompts) != count or not all(isinstance(p, str) and p.strip() for p in prompts):
            raise ValueError("El storyboard debe contener una descripción por escena.")
        try:
            image_paths = create_illustrations(prompts, is_cancelled, emit)
        except VisualsCancelled as err:
            raise PipelineCancelled(str(err)) from err
    elif visual_mode == "images":
        directory = Path(os.getenv("LOCAL_IMAGE_DIR", "images")).expanduser().resolve()
        image_paths = sorted(str(p) for p in directory.iterdir() if p.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"} and p.is_file())
        if not image_paths:
            raise RuntimeError("La carpeta de imágenes está vacía.")
    elif visual_mode != "stock":
        raise ValueError("Modo visual no válido.")
    elif local_stock_dir:
        stock_dir = Path(local_stock_dir).expanduser().resolve()
        video_paths = sorted(str(path) for path in stock_dir.iterdir()
                             if path.is_file() and path.suffix.lower() in {".mp4", ".mov", ".webm"})
        if not video_paths:
            raise RuntimeError(f"No local stock videos found in {stock_dir}")
        emit(f"[+] Using {len(video_paths)} local stock clips.", "info")
    else:
        video_paths = _download_stock_clips(data["videoSubject"], script, ai_model,
                                            amount_of_stock_videos, guard_cancelled, emit)

    emit("[+] Script generated!", "success")

    guard_cancelled()

    sentences = script.split(". ")
    sentences = list(filter(lambda x: x != "", sentences))
    paths = []

    for sentence in sentences:
        guard_cancelled()
        current_tts_path = str(TEMP_DIR / f"{uuid4()}.mp3")
        tts(sentence, voice, filename=current_tts_path)
        audio_clip = AudioFileClip(current_tts_path)
        paths.append(audio_clip)

    final_audio = concatenate_audioclips(paths)
    tts_path = str(TEMP_DIR / f"{uuid4()}.mp3")
    try:
        final_audio.write_audiofile(tts_path)
    finally:
        final_audio.close()
        for audio_clip in paths:
            audio_clip.close()

    subtitles_path = None
    try:
        if caption_style != "none":
            subtitles_path = generate_subtitles(
                audio_path=tts_path, sentences=sentences, audio_clips=paths,
                voice=voice_prefix, max_chars=10 if caption_style == "classic" else 32,
            )
    except Exception as err:
        emit(f"[-] Error generating subtitles: {err}", "error")
        subtitles_path = None

    if caption_style != "none" and not subtitles_path:
        raise RuntimeError(
            "Could not generate subtitles. Check AssemblyAI key or local subtitle settings."
        )

    temp_audio = AudioFileClip(tts_path)
    try:
        if image_paths:
            try:
                combined_video_path = render_image_sequence(image_paths, temp_audio.duration, n_threads or 2, is_cancelled)
            except VisualsCancelled as err:
                raise PipelineCancelled(str(err)) from err
        else:
            combined_video_path = combine_videos(video_paths, temp_audio.duration, 5, n_threads or 2)
    finally:
        temp_audio.close()

    try:
        final_video_path = generate_video(
            combined_video_path,
            tts_path,
            subtitles_path,
            n_threads or 2,
            subtitles_position,
            text_color or "#FFFF00",
            caption_style=caption_style,
        )
    except Exception as err:
        raise RuntimeError(
            f"Could not render final video. Check subtitle/font/ImageMagick setup. ({err})"
        ) from err

    title, description, keywords = generate_metadata(
        data["videoSubject"], script, ai_model
    )

    emit("[-] Metadata for YouTube upload:", "info")
    emit("   Title:", "info")
    emit(f"   {title}", "info")
    emit("   Description:", "info")
    emit(f"   {description}", "info")
    emit("   Keywords:", "info")
    emit(f"  {', '.join(keywords)}", "info")

    if automate_youtube_upload:
        client_secrets_file = str((BASE_DIR / "client_secret.json").resolve())
        skip_yt_upload = False
        if not os.path.exists(client_secrets_file):
            skip_yt_upload = True
            emit(
                "[-] Client secrets file missing. YouTube upload will be skipped.",
                "warning",
            )
            emit(
                "[-] Please download the client_secret.json from Google Cloud Platform and store this inside the /Backend directory.",
                "error",
            )

        if not skip_yt_upload:
            video_category_id = "28"
            privacy_status = "private"
            video_metadata = {
                "video_path": str((TEMP_DIR / final_video_path).resolve()),
                "title": title,
                "description": description,
                "category": video_category_id,
                "keywords": ",".join(keywords),
                "privacyStatus": privacy_status,
            }

            try:
                video_response = upload_video(
                    video_path=video_metadata["video_path"],
                    title=video_metadata["title"],
                    description=video_metadata["description"],
                    category=video_metadata["category"],
                    keywords=video_metadata["keywords"],
                    privacy_status=video_metadata["privacyStatus"],
                )
                emit(f"Uploaded video ID: {video_response.get('id')}", "success")
            except HttpError as err:
                emit(
                    f"An HTTP error {err.resp.status} occurred:\n{err.content}", "error"
                )

    final_output_path = str(PROJECT_ROOT / final_video_path)
    rendered_video_path = str(TEMP_DIR / final_video_path)
    render_threads = n_threads or (os.cpu_count() or 2)

    guard_cancelled()

    if use_music:
        song_path = choose_random_song()

        if not song_path:
            emit(
                "[-] Could not find songs in Songs/. Continuing without background music.",
                "warning",
            )
            use_music = False

        if use_music:
            video_clip = VideoFileClip(rendered_video_path)
            song_clip = None
            mixed_audio = None
            mixed_audio_path = str(TEMP_DIR / f"{uuid4()}_mixed_audio.m4a")
            try:
                original_duration = video_clip.duration
                original_audio = video_clip.audio
                song_clip = AudioFileClip(song_path).with_fps(44100)
                song_clip = song_clip.with_effects(
                    [afx.AudioLoop(duration=original_duration)]
                )
                song_clip = song_clip.with_volume_scaled(0.1).with_fps(44100)

                mixed_audio = CompositeAudioClip(
                    [original_audio, song_clip]
                ).with_duration(original_duration)
                mixed_audio.write_audiofile(
                    mixed_audio_path,
                    fps=44100,
                    codec="aac",
                    bitrate="192k",
                )
            finally:
                video_clip.close()
                if mixed_audio is not None:
                    mixed_audio.close()
                if song_clip is not None:
                    song_clip.close()

            try:
                subprocess.run(
                    [
                        "ffmpeg",
                        "-y",
                        "-i",
                        rendered_video_path,
                        "-i",
                        mixed_audio_path,
                        "-map",
                        "0:v:0",
                        "-map",
                        "1:a:0",
                        "-c:v",
                        "copy",
                        "-c:a",
                        "aac",
                        "-b:a",
                        "192k",
                        "-shortest",
                        final_output_path,
                    ],
                    check=True,
                    capture_output=True,
                    text=True,
                )
            except Exception:
                emit(
                    "[!] ffmpeg remux failed. Falling back to MoviePy render for music mix.",
                    "warning",
                )
                video_clip = VideoFileClip(rendered_video_path)
                song_clip = None
                try:
                    original_duration = video_clip.duration
                    original_audio = video_clip.audio
                    song_clip = AudioFileClip(song_path).with_fps(44100)
                    song_clip = song_clip.with_effects(
                        [afx.AudioLoop(duration=original_duration)]
                    )
                    song_clip = song_clip.with_volume_scaled(0.1).with_fps(44100)
                    comp_audio = CompositeAudioClip(
                        [original_audio, song_clip]
                    ).with_duration(original_duration)
                    video_clip = (
                        video_clip.with_audio(comp_audio)
                        .with_fps(30)
                        .with_duration(original_duration)
                    )
                    video_clip.write_videofile(
                        final_output_path,
                        threads=render_threads,
                        fps=30,
                        codec="libx264",
                        audio_codec="aac",
                        preset="medium",
                    )
                finally:
                    video_clip.close()
                    if song_clip is not None:
                        song_clip.close()
            finally:
                if os.path.exists(mixed_audio_path):
                    os.remove(mixed_audio_path)

    if not use_music:
        shutil.copy2(rendered_video_path, final_output_path)

    emit(f"[+] Video generated: {final_video_path}!", "success")

    # MoviePy clips are closed above. Do not terminate unrelated FFmpeg processes.

    return final_video_path
