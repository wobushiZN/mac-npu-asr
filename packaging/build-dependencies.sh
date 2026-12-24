#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
resources="${1:?使用方式：build-dependencies.sh <应用资源目录>}"
cache="$PWD/.tools/dmg-build"
downloads="$cache/downloads"
ffmpeg_version=9.1
ffmpeg_archive="ffmpeg-$ffmpeg_version.tar.xz"
standard_revision=97bfdb28134c114088ec335596aa6bca53f9204f
ane_revision=b7e39069e59e29745dfe97471ff0d035b276b8c6
mkdir -p "$downloads" "$cache" "$resources/bin" "$resources/wheels" "$resources/FFmpeg"

download() {
    local name="$1" url="$2" sha256="$3"
    if [[ -f "$downloads/$name" ]] && (
        cd "$downloads" && printf '%s  %s\n' "$sha256" "$name" | shasum -a 256 -c -
    ); then
        return
    fi
    curl -fsSL --retry 3 "$url" -o "$downloads/$name.part"
    (
        cd "$downloads"
        printf '%s  %s\n' "$sha256" "$name.part" | shasum -a 256 -c -
    )
    mv "$downloads/$name.part" "$downloads/$name"
}

build_ffmpeg() {
    download "$ffmpeg_archive" "https://ffmpeg.org/releases/$ffmpeg_archive" \
        1a4d394ae63d190a526cd052eb4415c156b5c5e2df37efab41a7de0b8fde2433
    local source="$cache/ffmpeg-$ffmpeg_version"
    local build="$cache/ffmpeg-arm64"
    local flags=(--disable-autodetect --disable-network --disable-doc --disable-debug
        --disable-ffplay --disable-gpl --disable-nonfree --disable-indevs --disable-outdevs
        --disable-encoders --enable-encoder=pcm_f32le
        --disable-muxers --enable-muxer=pcm_f32le
        --disable-demuxers --enable-demuxer=mov,mp3,wav,pcm_f32le)
    tar -xf "$downloads/$ffmpeg_archive" -C "$cache"
    mkdir -p "$build"
    (
        cd "$build"
        "$source/configure" "${flags[@]}"
        make -j "$(sysctl -n hw.logicalcpu)" ffmpeg ffprobe
    )
    cp -p "$build/ffmpeg" "$build/ffprobe" "$resources/bin/"
    cp -p "$downloads/$ffmpeg_archive" "$source/COPYING.LGPLv2.1" "$source/LICENSE.md" "$resources/FFmpeg/"
    {
        printf 'FFmpeg %s (LGPL 2.1 or later)\nhttps://ffmpeg.org/\n\n' "$ffmpeg_version"
        printf 'Unmodified source archive: %s\n\n./configure' "$ffmpeg_archive"
        printf ' %s' "${flags[@]}"
        printf '\nmake ffmpeg ffprobe\n'
    } > "$resources/FFmpeg/BUILD.txt"
}

build_wheels() {
    download standard-asr.tar.gz "https://codeload.github.com/standard-voice/standard_asr/tar.gz/$standard_revision" \
        6aa764961546ccaa18b524815c9f1df68d06884cf0c862d66b5918c723f03ec8
    download ane.tar.gz "https://codeload.github.com/standard-voice/std_qwen3asr_ane/tar.gz/$ane_revision" \
        6e69651ea9019e25953621b6b7c5db9babc11193f569aa3154f16d54ef81deb7
    tar -xzf "$downloads/standard-asr.tar.gz" -C "$cache"
    tar -xzf "$downloads/ane.tar.gz" -C "$cache"
    if [[ ! -x .tools/uv ]]; then
        curl -fsSL https://astral.sh/uv/install.sh | UV_UNMANAGED_INSTALL="$PWD/.tools" sh
    fi
    .tools/uv build --wheel --out-dir "$resources/wheels" "$cache/standard_asr-$standard_revision"
    .tools/uv build --wheel --out-dir "$resources/wheels" "$cache/std_qwen3asr_ane-$ane_revision"
    local standard_wheel=("$resources"/wheels/standard_asr-*.whl)
    local ane_wheel=("$resources"/wheels/std_qwen3asr_ane-*.whl)
    printf 'standard-asr @ ./.tools/wheels/%s\n' "${standard_wheel[0]##*/}" > "$resources/wheels/dmg-overrides.txt"
    printf 'std-qwen3asr-ane[diarization] @ ./.tools/wheels/%s\n' "${ane_wheel[0]##*/}" > "$resources/wheels/dmg-requirements.txt"
}

case "${2:-all}" in
    ffmpeg) build_ffmpeg ;;
    wheels) build_wheels ;;
    all) build_ffmpeg; build_wheels ;;
    *) exit 2 ;;
esac
