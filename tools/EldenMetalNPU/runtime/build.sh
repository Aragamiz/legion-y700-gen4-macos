#!/bin/bash
# SPDX-License-Identifier: BSD-2-Clause-Patent
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p ../build
flags=(-arch arm64 -mmacosx-version-min=14.4 -std=c++17 -O3 -Wall -Wextra -Werror)
xcrun clang++ "${flags[@]}" -dynamiclib -fobjc-arc TrialDevice.mm -o ../build/select.dylib -framework IOKit -framework Foundation -framework Metal
xcrun clang++ "${flags[@]}" -fobjc-arc GridProbe.mm -o ../build/gridprobe -framework Metal -framework Foundation
xcrun clang++ "${flags[@]}" -fobjc-arc PlaneProbe.mm -o ../build/planeprobe -framework Metal -framework Foundation
xcrun clang++ "${flags[@]}" -fobjc-arc ConvProbe.mm -o ../build/convprobe -framework Metal -framework Foundation
xcrun clang++ "${flags[@]}" -fobjc-arc DmaProbe.mm -o ../build/dmaprobe -framework Metal -framework Foundation -framework IOKit
xcrun clang++ "${flags[@]}" -fobjc-arc VectorProbe.mm -o ../build/vectorprobe -framework Metal -framework Foundation
