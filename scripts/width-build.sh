#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/.."
make -C vendor/YaneuraOu/source normal -j4 YANEURAOU_EDITION=YANEURAOU_ENGINE_MATERIAL TARGET_CPU=PENTIUM1995 COMPILER="$PWD/scripts/legacy-g++.sh" LTOFLAGS= LIBS= OBJDIR="$PWD/.local/width/obj" TARGET="$PWD/.local/width/shogi"
