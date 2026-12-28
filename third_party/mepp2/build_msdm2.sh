#!/usr/bin/env bash
# Builds example_msdm2 (reference MSDM2) from MEPP2 on Ubuntu/Debian or WSL.
#   ./build_msdm2.sh linux     -> bin/example_msdm2
#   ./build_msdm2.sh windows   -> bin/example_msdm2.exe (static, cross-compiled with MinGW-w64)
# Packages: git g++ libcgal-dev libboost-filesystem-dev libeigen3-dev libgmp-dev libmpfr-dev
#           windows target also: g++-mingw-w64-x86-64-posix
set -euo pipefail
TARGET="${1:-linux}"
HERE="$(cd "$(dirname "$0")" && pwd)"
SRC="$HERE/src/MEPP2"; OUT="$HERE/build/$TARGET"
MEPP2_COMMIT=d977d0543180b986132518d566dac78c2b8c9980
mkdir -p "$HERE/bin" "$OUT" "$HERE/src"
if [ ! -d "$SRC/.git" ]; then git clone https://github.com/MEPP-team/MEPP2.git "$SRC"; fi
git -C "$SRC" checkout -q "$MEPP2_COMMIT"
MAIN="$SRC/Examples/CGAL/Surface_mesh/example_msdm2.cpp"
FLAGS=(-O3 -DNDEBUG -std=c++14 -frounding-math -DCGAL_EIGEN3_ENABLED -DFEVV_USE_CGAL
       -DBOOST_BIND_GLOBAL_PLACEHOLDERS -Dcimg_display=0)
INC=(-I"$SRC/External/CImg/CImg-2.4.2" -I"$SRC")
case "$TARGET" in
linux)
  g++ "${FLAGS[@]}" -DUNIX -I/usr/include/eigen3 "${INC[@]}" "$MAIN" -o "$HERE/bin/example_msdm2" \
      -lboost_filesystem -lboost_system -lmpfr -lgmp ;;
windows)
  CXX=x86_64-w64-mingw32-g++-posix
  # header-only libraries only, so that Linux system headers stay out of the way
  mkdir -p "$OUT/inc"
  ln -sfn /usr/include/boost "$OUT/inc/boost"
  ln -sfn /usr/include/CGAL "$OUT/inc/CGAL"
  ln -sfn /usr/include/eigen3/Eigen "$OUT/inc/Eigen"
  V=$(sed -n 's/^#define BOOST_LIB_VERSION "\([0-9_]*\)"/\1/p' /usr/include/boost/version.hpp | tr _ .)
  case "$V" in *.*.*) ;; *) V="$V.0" ;; esac
  FS="$HERE/src/boost-filesystem-$V"
  [ -d "$FS" ] || git clone --depth 1 -b "boost-$V" https://github.com/boostorg/filesystem.git "$FS"
  WIN=(-DWIN32 -DNOMINMAX -D_USE_MATH_DEFINES -D_WIN32_WINNT=0x0601 -DBOOST_ALL_NO_LIB
       -DBOOST_FILESYSTEM_STATIC_LINK -DBOOST_SYSTEM_STATIC_LINK -I"$OUT/inc")
  for f in codecvt_error_category directory exception operations path path_traits portability \
           unique_path utf8_codecvt_facet windows_file_codecvt; do
    "$CXX" -O2 -std=c++14 "${WIN[@]}" -DBOOST_FILESYSTEM_SOURCE -DBOOST_FILESYSTEM_NO_CXX20_ATOMIC_REF \
        -I"$FS/src" -c "$FS/src/$f.cpp" -o "$OUT/fs_$f.o"
  done
  "$CXX" "${FLAGS[@]}" "${WIN[@]}" -DCGAL_DISABLE_GMP -DCGAL_DISABLE_MPFR -DCGAL_USE_BOOST_MP \
      -Wa,-mbig-obj "${INC[@]}" -c "$MAIN" -o "$OUT/example_msdm2.o"
  "$CXX" -static -s "$OUT/example_msdm2.o" "$OUT"/fs_*.o -lws2_32 -lgdi32 -lbcrypt -ladvapi32 \
      -o "$HERE/bin/example_msdm2.exe" ;;
*) echo "usage: $0 linux|windows" >&2; exit 2 ;;
esac
ls -l "$HERE/bin"
