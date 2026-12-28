# MSDM2 — reference implementation (MEPP2)

`bin/example_msdm2.exe` is the unmodified MEPP2 example `Examples/CGAL/Surface_mesh/example_msdm2.cpp`
(3 levels), built for Windows x64. It backs the metric **MSDM2 (MEPP2)**; the older metric **MSDM2** is a
Python port and has a different scale.

| | |
|---|---|
| Source | https://github.com/MEPP-team/MEPP2, commit `d977d0543180b986132518d566dac78c2b8c9980` |
| Libraries | CGAL 5.6, Boost 1.83, Eigen 3.4, CImg 2.4.2 (bundled with MEPP2) |
| Compiler | MinGW-w64 (static, no extra DLLs) |
| SHA-256 | `1f7c1d3daef283df87e5986587fa979a53dfc0a785bbc0f6e45d80cc4596ee20` |

Rebuild, on Ubuntu/Debian or WSL (required packages are listed in the script):

```bash
./build_msdm2.sh linux     # bin/example_msdm2
./build_msdm2.sh windows   # bin/example_msdm2.exe
```

The program is looked up in `$MSDM2_EXE`, then here in `bin/`, then in `PATH`.
`$MSDM2_TIMEOUT` sets the time limit per pair in seconds (default 3600).

Check: the Windows build was run under Wine against a Linux build on 21 pairs; the scores agree to all
6 printed digits (values that are zero up to rounding, below 1e-8, aside).

## License

The example and the MSDM2 filter are distributed by the University of Lyon and CNRS under
GPL-3.0-or-later (`LICENSE-GPL-3.0.txt`), and so is this binary. The corresponding source is the commit above
plus `build_msdm2.sh`. The program is run as a separate process.
