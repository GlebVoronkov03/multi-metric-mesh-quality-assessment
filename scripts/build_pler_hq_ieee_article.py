"""
Build docs/PLER_HQ_IEEE_article.docx — English IEEE-style draft merging
PLER-HQ corpus description and MOS subjective protocol.

Missing numerical results are marked as em dash + red TODO note.
Run from repo root:
    venv\\Scripts\\python.exe scripts\\build_pler_hq_ieee_article.py
"""
from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Inches, Pt, RGBColor, Twips

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
ASSETS = DOCS / "_ieee_assets"
OUT = DOCS / "PLER_HQ_IEEE_article.docx"

RED = RGBColor(0xC0, 0x00, 0x00)
BLACK = RGBColor(0x00, 0x00, 0x00)
FONT = "Times New Roman"


def set_run_font(run, size=10, bold=False, italic=False, color=None) -> None:
    run.font.name = FONT
    run._element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
    run.font.size = Pt(size)
    run.bold = bold
    run.italic = italic
    if color is not None:
        run.font.color.rgb = color


def add_run(p, text, size=10, bold=False, italic=False, color=None):
    r = p.add_run(text)
    set_run_font(r, size=size, bold=bold, italic=italic, color=color)
    return r


def para(doc, text="", *, size=10, bold=False, italic=False, center=False, first_line=True, space_after=6):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.line_spacing = 1.0
    p.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE
    if first_line and not center:
        p.paragraph_format.first_line_indent = Cm(0.5)
    else:
        p.paragraph_format.first_line_indent = Cm(0)
    if center:
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    if text:
        add_run(p, text, size=size, bold=bold, italic=italic)
    return p


def todo(p, note: str) -> None:
    add_run(p, "— ", size=10, color=RED)
    add_run(p, f"[TODO: {note}]", size=9, italic=True, color=RED)


def para_todo(doc, lead: str, note: str) -> None:
    p = para(doc, "", first_line=True)
    add_run(p, lead + " ")
    todo(p, note)


def heading(doc, text: str, level: int = 1) -> None:
    # IEEE-like numbered headings as plain bold runs (avoid Word Heading chrome)
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(12 if level == 1 else 8)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.first_line_indent = Cm(0)
    size = 11 if level == 1 else 10
    add_run(p, text, size=size, bold=True)


def caption(doc, text: str) -> None:
    p = para(doc, text, size=9, italic=True, center=True, first_line=False, space_after=8)
    return p


def add_fig(doc, filename: str, cap: str, width_cm: float = 8.2) -> None:
    path = ASSETS / filename
    p = para(doc, "", center=True, first_line=False, space_after=2)
    if path.exists():
        run = p.add_run()
        run.add_picture(str(path), width=Cm(width_cm))
    else:
        add_run(p, f"[missing figure: {filename}]", italic=True, color=RED)
    caption(doc, cap)


def make_table(doc, headers, rows, col_widths_cm=None):
    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for j, h in enumerate(headers):
        cell = table.rows[0].cells[j]
        cell.text = ""
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        add_run(p, h, size=8, bold=True)
    for i, row in enumerate(rows):
        for j, val in enumerate(row):
            cell = table.rows[i + 1].cells[j]
            cell.text = ""
            p = cell.paragraphs[0]
            # red TODO cells
            if isinstance(val, tuple):
                text, is_todo = val
                add_run(p, text, size=8, color=RED if is_todo else BLACK, italic=is_todo)
            else:
                add_run(p, str(val), size=8)
    if col_widths_cm:
        for row in table.rows:
            for j, w in enumerate(col_widths_cm):
                row.cells[j].width = Cm(w)
    para(doc, "", first_line=False, space_after=4)
    return table


def set_two_column(section) -> None:
    """Approximate IEEE conference two-column body."""
    sectPr = section._sectPr
    cols = sectPr.find(qn("w:cols"))
    if cols is None:
        cols = OxmlElement("w:cols")
        sectPr.append(cols)
    cols.set(qn("w:num"), "2")
    cols.set(qn("w:space"), "425")  # twips ~0.3"


def configure_page(doc: Document) -> None:
    section = doc.sections[0]
    section.orientation = WD_ORIENT.PORTRAIT
    section.page_width = Inches(8.5)
    section.page_height = Inches(11)
    section.top_margin = Inches(0.75)
    section.bottom_margin = Inches(0.75)
    section.left_margin = Inches(0.75)
    section.right_margin = Inches(0.75)
    # Title/abstract often single-column; we keep single-col for readability of draft,
    # then note two-column for camera-ready. Full 8–12 pp draft is easier to edit 1-col.
    # IVCNZ camera-ready is 2-col; draft uses 1-col IEEE fonts/spacing for editing.


def build() -> Path:
    ASSETS.mkdir(parents=True, exist_ok=True)
    doc = Document()
    configure_page(doc)

    # ----- Title block -----
    p = para(doc, "", center=True, first_line=False, space_after=4)
    add_run(
        p,
        "PLER-HQ: A Functionally Stratified Full-Reference Benchmark "
        "for Geometric Mesh Quality and a Four-Cell Laboratory MOS Protocol",
        size=14,
        bold=True,
    )

    p = para(doc, "", center=True, first_line=False, space_after=2)
    todo(p, "Author names and IEEE membership marks")

    p = para(doc, "", center=True, first_line=False, space_after=2)
    todo(p, "Affiliations (e.g., MTUCI / University of Waikato) and emails")

    p = para(doc, "", center=True, first_line=False, space_after=10)
    todo(p, "Corresponding author contact")

    # ----- Abstract -----
    heading(doc, "Abstract", 1)
    para(
        doc,
        "Full-reference (FR) assessment of triangle-mesh geometry remains limited by small "
        "reference pools, short distortion ladders, and corpora that mix texture/compression "
        "with shape change. We introduce PLER-HQ, a controlled FR benchmark of 50 reference "
        "meshes stratified into six functional failure classes (sampling control, canonical "
        "anchors, acquisition artifacts, thin features, hard edges, and perceptual masking). "
        "Four processing operators—Gaussian vertex noise, cotangent Laplacian smoothing, "
        "Garland–Heckbert QEM decimation, and a hybrid LOD+noise chain—each provide ten "
        "monotonic levels, yielding a full factorial of 2000 distorted meshes plus "
        "reference-vs-self anchors for metric normalization. Subjective validation uses a "
        "paired similarity Mean Opinion Score (MOS) on a 1-5 category scale (anchors from "
        "'not similar at all' to 'exact copy'), adapted from ITU-R BT.500 principles but not "
        "claimed as classical DSIS/DSCQS impairment labeling. Presentation is organized as a "
        "2×2 laboratory design: display modality (desktop monitor vs. OpenXR HMD) crossed with "
        "presentation mode (controlled 360° turntable vs. linked interactive orbit with "
        "azimuth coverage). Modes are not mixed within a session. We report the protocol, "
        "stimulus design, logging schema, and planned analyses correlating MOS with PLER-2.0 "
        "and baseline FR indices.",
        first_line=False,
    )
    p = para(doc, "", first_line=False)
    add_run(p, "Missing empirical block: ", italic=True)
    todo(p, "1–2 sentences summarizing final N, key PLCC/SROCC, and A-vs-B / Desktop-vs-VR findings once analysis is complete")

    p = para(doc, "", first_line=False, space_after=8)
    add_run(p, "Keywords—", bold=True, italic=True)
    add_run(
        p,
        "3D mesh quality assessment, full-reference metrics, Mean Opinion Score (MOS), "
        "geometric distortion, QEM decimation, virtual reality, ITU-R BT.500, PLER-HQ.",
        italic=True,
    )

    # ----- I. Introduction -----
    heading(doc, "I. Introduction", 1)
    para(
        doc,
        "Objective indices for mesh quality are useful only if they track human judgments of "
        "shape fidelity under realistic processing. Classical mesh quality-assessment (QA) "
        "corpora established the problem—noise, smoothing, and local masking on a handful of "
        "canonical models [1], [2]—but typically provide four to five references and ladders "
        "too short to recover stable psychometric curves. Colored and textured mesh QA "
        "expanded scale and viewing conditions, including VR [3] and large crowdsourced "
        "textured corpora [4], yet often confound geometry with color maps, UV packing, and "
        "codec mixtures. Generative 3D evaluation suites further shift the construct toward "
        "'plausible assets' rather than FR processing fidelity.",
    )
    para(
        doc,
        "PLER-HQ targets a complementary niche: triangle meshes as the representation; "
        "purely geometric processing operators with known parameters; a ten-level ladder; "
        "and ≥50 references chosen for functional failure modes of FR metrics rather than "
        "household semantics. The corpus size follows the factorial rule "
        "N_dist = N_ref × N_types × L = 50 × 4 × 10 = 2000 distorted meshes. Subjective "
        "sessions cannot score the full factorial; MOS is collected on a stratified subset "
        "(typically 15–20 pairs per observer) under controlled laboratory presentation.",
    )
    para(
        doc,
        "A second contribution is an operational four-cell MOS protocol. Quality of "
        "perceived 3D form depends on viewpoint [5]; therefore Mode A presents a "
        "synchronized 360° yaw of both panels in 12 s (30°/s), while Mode B allows linked "
        "interactive inspection with a minimum azimuth coverage before rating. Desktop and "
        "VR cohorts are separated by display modality. We explicitly avoid claiming full "
        "ITU-R BT.2021 conformance; VR screening borrows stereopsis-attention practices by "
        "analogy [6].",
    )
    p = para(doc, "", first_line=True)
    add_run(p, "Contributions. ", bold=True)
    add_run(
        p,
        "(i) PLER-HQ corpus specification and functional taxonomy; (ii) four geometric "
        "operators with reproducible ten-level ladders; (iii) paired similarity MOS protocol "
        "with four presentation cells and append-only logging; (iv) ",
    )
    todo(p, "planned/achieved correlation study vs PLER-2.0 and baselines — rewrite after results")

    # ----- II. Related work -----
    heading(doc, "II. Related Work", 1)
    heading(doc, "A. Classical Mesh QA", 2)
    para(
        doc,
        "LIRIS/EPFL General-Purpose [2] and LIRIS Masking [1] demonstrated visual masking on "
        "smooth vs. rough regions but used only four references and emphasized noise (and "
        "localized noise). IEETA simplification [7] covered LOD with three methods yet only "
        "two retention levels. CMDM [3] introduced colored-mesh DSIS in VR with four "
        "distortion types x four levels on five references—an important precedent for "
        "multi-view mesh QA, still limited in reference diversity and ladder length.",
    )
    para(
        doc,
        "A recurring pattern in classical mesh QA is reliance on a few 'famous' models "
        "(Armadillo, Venus, RockerArm, Bunny). Metrics that correlate well on such anchors "
        "can still fail systematically on thin strands, photogrammetric residual noise, or "
        "G0 crease networks. PLER-HQ therefore treats reference selection as a designed "
        "factor: each functional class is a hypothesis about where FR indices break.",
    )
    heading(doc, "B. Textured Mesh QA (2023-2024)", 2)
    para(
        doc,
        "Nehme et al. [4] released a large textured-mesh corpus with thousands of MOS and "
        "hundreds of thousands of compressed stimuli; SJTU-TMQA [8] and TSMD add laboratory "
        "and codec-oriented textured ladders. These resources are essential for "
        "geometry+texture pipelines but do not isolate controlled geometric processing "
        "orthogonal to UV/texture coding. Dynamic colored meshes (TDMD [9]) address temporal "
        "coding, not static FR geometry.",
    )
    para(
        doc,
        "For PLER-2.0 validation we need a complementary axis: when texture is absent or "
        "held constant, does the geometric index still track similarity judgments? Textured "
        "corpora cannot answer that cleanly because compression mixes geometry QP, texture "
        "QP, and packing. Best objective methods on SJTU-TMQA still reported correlations "
        "near ~0.6 in published summaries—evidence that textured QA remains open, and that "
        "a pure-geometry factorial remains scientifically useful rather than obsolete.",
    )
    heading(doc, "C. Recent Generative and Adjacent Benchmarks (2025-2026)", 2)
    para(
        doc,
        "HybridMQA [10] is a metric validated on textured/colored bases, underscoring that "
        "SOTA learning still under-covers pure geometric FR axes. MATE-3D [11], "
        "T23D-CompBench [12], DB-3DME [13], and HY3D-Bench [14] evaluate generative or "
        "VLM-judged assets. Digital-human and 4D suites (DHQA-4D [15], DDH-QA [16]) are "
        "semantically narrow. Point-cloud QA (BASICS [17], LS-PCQA [18], SJTU-PCQA, WPC, "
        "DPCD [19], PointQ-Bench [20]) uses a different representation and codec stack; "
        "MOS transfer to triangle meshes is not assumed.",
    )
    para(
        doc,
        "Adjacent SIGGRAPH/IQSP work on display realism and 3D-CG image assessment [28], [29] "
        "motivates careful control of viewing conditions but does not replace a mesh FR "
        "factorial. We cite them to situate laboratory MOS within a broader quality-of-"
        "experience research landscape, not as direct competitors to PLER-HQ.",
    )
    heading(doc, "D. Positioning of PLER-HQ", 2)
    para(
        doc,
        "Table I summarizes quantitative scale. No surveyed corpus jointly offers: triangle "
        "meshes; noise / smoothing / QEM / hybrid as processing (not bitstream) operators; "
        "L = 10; >=50 functionally stratified references; and a laboratory similarity MOS "
        "protocol with explicit presentation-mode factors.",
    )
    para(
        doc,
        "PLER-HQ is therefore positioned as a diagnostic FR benchmark for geometric "
        "processing fidelity. It is not a replacement for textured codec databases, nor a "
        "generative ranking suite. Objective evaluation can run on the full 2000-mesh "
        "factorial; subjective evaluation necessarily uses a stratified subset, which we "
        "treat as a first-class design choice rather than an afterthought.",
    )

    # Table I - comparison (abbreviated for article)
    caption(
        doc,
        "TABLE I. Quantitative comparison of selected 3D QA corpora. "
        "A dash marks not applicable. "
        "PLER-HQ row is the target specification of this work.",
    )
    make_table(
        doc,
        ["Dataset", "Year", "Repr.", "Refs", "Stimuli", "Protocol (brief)"],
        [
            ["LIRIS Masking [1]", "2009", "mesh", "4", "26", "MSIS / noise"],
            ["LIRIS/EPFL [2]", "2010", "mesh", "4", "88", "noise+smooth"],
            ["IEETA Simpl. [7]", "2009", "mesh", "5", "30", "LOD, 2 levels"],
            ["CMDM [3]", "2021", "color mesh", "5", "80", "DSIS, VR"],
            ["TMQA [4]", "2023", "tex. mesh", "55", "3k MOS / 343k", "DSIS, crowd"],
            ["SJTU-TMQA [8]", "2024", "tex. mesh", "21", "945", "lab PVS"],
            ["TSMD", "2024", "tex. mesh", "42", "210", "codec ladder"],
            ["TDMD [9]", "2024", "dyn. mesh", "8", "303", "dynamic"],
            ["MATE-3D [11]", "2025", "gen. tex.", "—", "1280", "multi-axis"],
            ["BASICS [17]", "2024", "PC", "75", "~1494", "PC codecs"],
            ["LS-PCQA [18]", "2023", "PC", "104", ">22k", "mostly pseudo"],
            ["PLER-HQ (ours)", "2026", "mesh", "50", "2000+MOS⊂", "sim. MOS 1–5"],
        ],
    )

    # ----- III. Corpus -----
    heading(doc, "III. The PLER-HQ Corpus", 1)
    heading(doc, "A. Design Goals", 2)
    para(
        doc,
        "PLER-HQ is a controlled FR benchmark for geometric quality of triangle meshes. "
        "Unlike generative repositories and textured-mesh compression datasets, the primary "
        "task is to score a processed mesh M′ = T_θ(M_ref) against its undegraded reference "
        "under identical clay shading (textures disabled during MOS). Fig. 1 and Fig. 2 "
        "summarize the FR principle and corpus architecture.",
    )
    add_fig(
        doc,
        "image1.png",
        "Fig. 1. FR pipeline: reference M_ref, operator T_θ, pair (M_ref, M′), correlation of "
        "objective score q with MOS s (PLCC/SROCC).",
        width_cm=14,
    )
    add_fig(
        doc,
        "image2.png",
        "Fig. 2. Corpus architecture: 50 references × 4 operators × L=10 → 2000 distorted "
        "meshes; MOS on a subset of the factorial.",
        width_cm=14,
    )

    heading(doc, "B. Fifty References and Functional Taxonomy", 2)
    para(
        doc,
        "Early corpora with ≲15 famous models systematically under-sample failure regimes: "
        "thin strands, G0 hard edges, photogrammetric residual, and face/body identity "
        "masking. Fifty references balance (i) coverage of six functional classes, "
        "(ii) computational cost of FR metrics on meshes with 10^6+ faces, and "
        "(iii) MOS subset sampling without degeneracy.",
    )
    para(
        doc,
        "Semantic asset labels (furniture, animal, etc.) are secondary. The catalog key "
        "category encodes the functional class that the reference must stress for metric "
        "or operator failure. Quotas (Table II, Fig. 3) intentionally overweight perceptual "
        "masking—the historically documented geometric-metric failure mode [1].",
    )
    caption(doc, "TABLE II. Functional class quotas (sum = 50).")
    make_table(
        doc,
        ["Class", "Quota", "What it stresses"],
        [
            ["Sampling control", "6", "Analytic primitives; tessellation invariance; UV poles"],
            ["Canonical anchors", "9", "Literature anchors (Bunny, Teapot, Suzanne, Stanford set, …)"],
            ["Acquisition artifacts", "8", "Holes, uneven density, sensor residual (bust, relief, LiDAR, …)"],
            ["Thin features", "6", "Hair strands, ribs, straps, 0.5 mm walls, gear spokes"],
            ["Hard edges / G0", "8", "Weapon, axe, Murano chair, bench, Fandisk, rocker-arm, …"],
            ["Perceptual masking", "13", "Face/body identity and saliency (doll, anatomy, characters, …)"],
        ],
    )
    add_fig(
        doc,
        "image3.png",
        "Fig. 3. Reference quotas by functional class (sum 50). Dashed line: uniform share ≈8.3.",
        width_cm=12,
    )
    para(
        doc,
        "Provenance mix (approximate): 10 personal photogrammetry/LiDAR/hard-surface assets; "
        "6 project assets; 24 literature references; 10 open assets (primitives, Spot, "
        "Thingi10K gears, printer test, anatomy figure). Licenses remain those of the "
        "source where applicable; personal scans are author-rights pending release terms.",
    )
    para(
        doc,
        "Mesh statistics (vertices, faces, Euler characteristic, non-manifold edge fraction, "
        "AABB diagonal, curvature proxies) are tabulated for references that fit in-memory "
        "processing. Multi-million-face photogrammetry assets (bust, relief, sarcophagus) are "
        "retained in the catalog for the objective factorial; for interactive MOS they may "
        "require decimated display proxies with an explicit log flag so that subjective and "
        "objective evaluations are not silently mismatched.",
    )

    heading(doc, "C. Distortion Operators", 2)
    para(
        doc,
        "Four operators T_θ implement orthogonal surface degradations in degradation.py "
        "(PyMeshLab, Open3D fallback). Parameters are normalized by model size so ladders "
        "are comparable across references.",
    )
    para(
        doc,
        "1) Gaussian vertex noise. Let D be the AABB diagonal. Relative amplitude σ_rel "
        "sets σ = σ_rel · D; each vertex is displaced by i.i.d. Gaussian noise. Topology "
        "is preserved. Seed = 42 for reproducibility. Models scanning/quantization residual.",
    )
    para(
        doc,
        "2) Cotangent Laplacian smoothing. Iterations k = 1…10 with cotangent weights "
        "(PyMeshLab apply_coord_laplacian_smoothing). Suppresses high-frequency detail "
        "(faces, relief) orthogonal to noise injection.",
    )
    para(
        doc,
        "3) QEM / LOD decimation (Garland–Heckbert). Face count targets a retention ratio r; "
        "implementation sets targetfacenum (targetperc is unreliable in recent PyMeshLab). "
        "This is a geometry proxy for simplification pipelines, not a bitstream codec.",
    )
    para(
        doc,
        "4) Hybrid. Fixed order: first decimation at r_i, then residual noise at σ_rel,i "
        "with matching ladder index i. Tests metric monotonicity under non-separable chains.",
    )
    caption(doc, "TABLE III. Ten-level ladders (full factorial uses all ten; MOS often samples {2,4,6,8,10}).")
    make_table(
        doc,
        ["Type", "Parameter", "Ten levels"],
        [
            ["Decimation", "face retention r", "0.80; 0.50; 0.35; 0.25; 0.15; 0.10; 0.05; 0.025; 0.01; 0.005"],
            ["Noise", "σ_rel vs AABB diag", "5e-4; 1e-3; 2e-3; 4e-3; 7e-3; 0.010; 0.015; 0.022; 0.032; 0.050"],
            ["Smoothing", "iterations k", "1…10"],
            ["Combined", "(r, σ_rel) paired", "same ladders, shared index i"],
        ],
    )
    add_fig(
        doc,
        "image4.png",
        "Fig. 4. Full factorial yields 500 meshes per distortion type (50×10).",
        width_cm=12,
    )

    heading(doc, "D. Why L = 10", 2)
    para(
        doc,
        "Short ladders (L ≤ 4–5) undersample JND spacing and destabilize PLCC/SROCC. Very "
        "long ladders (L ≥ 15) inflate MOS cost while neighboring steps become barely "
        "discriminable. L = 10 is a compromise used for the objective corpus; subjective "
        "sessions typically subsample five rungs covering near-threshold to anchor-worst.",
    )

    heading(doc, "E. Textures Policy", 2)
    para(
        doc,
        "The present experiment evaluates geometry only: textures are disabled at display "
        "(clay / deterministic shading). Existing MTL/PNG assets are retained for a future "
        "textured study; naked meshes may carry placeholder UV/AO albedo explicitly marked "
        "as non-authoritative for quality.",
    )

    heading(doc, "F. Qualitative Gap Summary", 2)
    para(
        doc,
        "Table IV (compressed) states what PLER-HQ is required to close relative to prior "
        "corpora: functional stratification, geometric operator factorial, long ladder, and "
        "laboratory similarity MOS with presentation factors.",
    )
    caption(doc, "TABLE IV. Qualitative gap (excerpt). Full matrix in project documentation.")
    make_table(
        doc,
        ["Property", "Typical prior corpora", "PLER-HQ target"],
        [
            ["#references", "4–5 (classical); larger if textured/gen.", "50 functional"],
            ["Operators", "1–4; often codec/texture mix", "noise, smooth, QEM, hybrid"],
            ["Ladder length", "2–5", "10 (MOS subset 5)"],
            ["Construct", "impairment / overall / gen. quality", "geom. similarity to ref"],
            ["Presentation", "often single view or free", "Mode A turntable + Mode B coverage"],
        ],
    )
    add_fig(
        doc,
        "image5.png",
        "Fig. 5. Property coverage matrix; bottom row = PLER-HQ target profile.",
        width_cm=14,
    )

    # ----- IV. Subjective experiment -----
    heading(doc, "IV. Subjective Experiment", 1)
    heading(doc, "A. Construct and Scale", 2)
    para(
        doc,
        "The scientific construct is geometric similarity of the right-hand distorted mesh "
        "to the left-hand reference under synchronized viewing. The scale is a five-point "
        "discrete category rating with similarity anchors (Table V), consistent with the "
        "ethics pack's 'paired comparison with discrete category rating, adapted from "
        "ITU-R BT.500.' It must not be labeled classical DSIS/DSCQS impairment wording.",
    )
    caption(doc, "TABLE V. Five-point similarity anchors (identical in desktop and VR UI).")
    make_table(
        doc,
        ["Score", "Anchor"],
        [
            ["1", "not similar at all"],
            ["2", "slightly similar"],
            ["3", "moderately similar"],
            ["4", "very similar"],
            ["5", "exact copy"],
        ],
    )

    heading(doc, "B. Four-Cell Factorial Presentation", 2)
    para(
        doc,
        "Two orthogonal factors are fixed per session and never mixed for the same observer "
        "within one session: (1) display modality—between subjects (desktop vs. VR); "
        "(2) presentation mode—one of A (auto) or B (interactive). Mixing A and B inside a "
        "session confounds presentation with MOS. Ethics targets larger N for desktop "
        "(order 100–300) than VR (order 50–150).",
    )
    caption(doc, "TABLE VI. Four protocol cells.")
    make_table(
        doc,
        ["Cell", "Modality", "Mode", "Key specificity"],
        [
            ["desktop_auto", "Desktop", "A auto", "Synced 360°/12 s; rate after first orbit"],
            ["desktop_interactive", "Desktop", "B interactive", "Linked mouse orbit; ≥3/6 azimuth sectors"],
            ["vr_auto", "VR HMD", "A auto", "Objects rotate; natural 6DoF head; stereo screen"],
            ["vr_interactive", "VR HMD", "B interactive", "Controller orbit + 3/6 coverage; telemetry"],
        ],
    )

    heading(doc, "C. Mode A — Controlled Turntable", 2)
    para(
        doc,
        "Both viewports share yaw. Rotation is exactly 360° about the vertical axis in 12 s "
        "(30°/s), counterclockwise when viewed from above, with ~18° camera elevation on "
        "desktop so top and bottom are visible. Left/right synchronization is mandatory. "
        "The rating scale unlocks after the first full orbit; cycles may repeat until the "
        "observer confirms. Parameters are slower than the 8 s / 45°/s turntable used in "
        "textured-mesh QA [4], matching the ethics upper bound of 10–12 s and reducing "
        "tracking loss / non-rigidity illusions at high angular speeds. Live WebGL/Unity "
        "rendering with identical clay shading is used in the laboratory kiosk; pre-baked "
        "MP4 pairs are optional for a later ethics-literal 'image-video' stage.",
    )
    para(
        doc,
        "At 30 fps, angular step is about 1 degree per frame, well below classical kinetic-"
        "depth inter-frame thresholds discussed in the motion-perception literature [24], [25]. "
        "Elevation is a fixed camera tilt, not a second rotation axis, avoiding dancer-silhouette "
        "ambiguity while still revealing top/bottom structure. Logging records response time and "
        "whether the first full orbit completed before rating (first_orbit_done).",
    )

    heading(doc, "D. Mode B — Linked Interactive Inspection", 2)
    para(
        doc,
        "Observers orbit and zoom with linked cameras (desktop mouse; VR controller). Pan "
        "into the mesh is limited. Rating unlocks after azimuth coverage of at least three "
        "of six 60 degree sectors, preventing single 'lucky' viewpoints while preserving agency. "
        "Trajectory and coverage fields are logged; Mode B is analyzed separately from Mode A.",
    )
    para(
        doc,
        "Mode B models naturalistic inspection, including VR controller use as anticipated in "
        "the ethics pack for HTC Vive. Comparing Mode A vs Mode B (within modality, across "
        "cohorts) asks whether free inspection changes MOS relative to a standardized orbit—"
        "a transfer question for CAD/VR applications. We emphasize again: A and B must not be "
        "interleaved inside one observer session.",
    )

    heading(doc, "E. Desktop and VR Modalities", 2)
    para(
        doc,
        "Desktop uses a flat panel (target laboratory geometry: large monitor, ~1.5–2 m "
        "viewing distance as in ethics) with monoscopic dual viewports. VR uses OpenXR "
        "(HTC Vive / compatible). Before VR demographics, a disparity discrimination "
        "screening (v1) is applied by analogy to stereoscopic observer practices in "
        "ITU-R BT.2021 [6]; we do not claim full BT.2021 method conformance. SSQ-like "
        "pre/post fields and tracking-loss telemetry are recorded for VR sessions.",
    )
    para(
        doc,
        "Desktop is the primary ethics sample size. It avoids binocular rivalry and HMD "
        "comfort limits while providing the anchor distribution for later VR comparison. "
        "VR adds stereopsis and 6DoF head motion; in Mode A objects still rotate under "
        "protocol control, while the head may move naturally without requiring active orbit.",
    )

    heading(doc, "F. Session Flow and Stimuli", 2)
    para(
        doc,
        "Flow: Welcome → (VR only) StereoScreen → Demographics (age, sex, 3D/VR experience) "
        "→ practice pair (cube, Noise level 2; not scored in MOS) → N pairs (15–20) → "
        "optional mid-break → Finish → JSONL/CSV. No back-navigation; each pair once. "
        "Admin selects pool, methods, levels, seed, and cell; the client writes "
        "display_modality and presentation_mode into every rating record.",
    )
    para(
        doc,
        "Stimulus pool is drawn from on-disk references/distortions (functional classes of "
        "PLER-HQ). Typical MOS design uses levels {2,4,6,8,10} and all four methods, "
        "reshuffled per session. Very heavy scans may require display proxies with "
        "display_proxy flagged in the log; objective metrics remain on full meshes.",
    )
    para(
        doc,
        "Ethics sample-size sketch (not a result): 200 observers x 18 pairs yields 3600 "
        "ratings. If the unique MOS subset contains, e.g., 180 pairs, each pair receives "
        "about 20 scores—enough for stable MOS under usual assumptions. The full 2000-mesh "
        "factorial remains for objective curves; subjective design deliberately does not "
        "attempt exhaustive coverage.",
    )

    heading(doc, "G. Data Logging and Software", 2)
    para(
        doc,
        "Ground truth is append-only JSONL flushed after each rating "
        "(results/mos_sessions/<SESSION>.jsonl), with CSV export at finish. Core fields: "
        "session_id, anonymous observer_id, demographics, presentation_mode, "
        "display_modality, rng_seed, trial_index, pair_id, slug, method, level, rating, "
        "rt_ms, first_orbit_done (Mode A) / coverage (Mode B), timestamp. No personal names. "
        "Stack: FastAPI mos_kiosk, Unity OpenXR client (shared desktop/VR codebase), optional "
        "Three.js web client. Portable lab kit and admin SOP exist separately and are not "
        "part of this article.",
    )
    para(
        doc,
        "Observers are instructed to judge geometric form similarity only; lighting is not a "
        "quality cue; comparison is always against the left reference, not an imaginary "
        "ideal. Remaining-trial counters and mode coaching tips are hidden on the UI to "
        "avoid demand characteristics on pacing and inspection strategy.",
    )

    heading(doc, "H. ITU Alignment (Claims and Non-Claims)", 2)
    para(
        doc,
        "We claim an adapted paired discrete similarity MOS guided by BT.500 laboratory "
        "practice (instruction, controlled viewing, outlier screening intent, reporting). "
        "We do not claim 'full ITU-R BT.2021 conformance' nor classical DSIS impairment "
        "labels. Desktop and VR results must not be pooled without modeling display_modality; "
        "Mode A and Mode B must not be pooled without modeling presentation_mode.",
    )
    para(
        doc,
        "BT.500 provides a family of methods (ACR, DSIS, DSCQS, paired comparison, etc.). "
        "Our method is closest to a controlled paired presentation with discrete categories, "
        "but the category labels are similarity anchors rather than impairment adjectives. "
        "BT.2021 informs VR observer screening and documentation of HMD/runtime; it does not "
        "redefine our rating construct as 3DTV DSIS.",
    )

    # ----- V. Results -----
    heading(doc, "V. Results", 1)
    para(
        doc,
        "This section is structured for the final analyses. Incomplete laboratory pilots "
        "exist on disk but are insufficient for scientific claims; therefore numerical "
        "cells below are placeholders.",
    )

    heading(doc, "A. Observer Samples", 2)
    caption(doc, "TABLE VII. Completed observers by protocol cell (after screening).")
    make_table(
        doc,
        ["Cell", "N recruited", "N retained", "Mean age", "Female / Male / Other"],
        [
            ["desktop_auto", ("— [TODO: N]", True), ("— [TODO]", True), ("— [TODO]", True), ("— [TODO]", True)],
            ["desktop_interactive", ("— [TODO]", True), ("— [TODO]", True), ("— [TODO]", True), ("— [TODO]", True)],
            ["vr_auto", ("— [TODO]", True), ("— [TODO]", True), ("— [TODO]", True), ("— [TODO]", True)],
            ["vr_interactive", ("— [TODO]", True), ("— [TODO]", True), ("— [TODO]", True), ("— [TODO]", True)],
            ["Total", ("— [TODO]", True), ("— [TODO]", True), ("— [TODO]", True), ("— [TODO]", True)],
        ],
    )
    para_todo(
        doc,
        "Screening exclusions (stereo fail, professional 3D artists if excluded by ethics, incomplete sessions):",
        "counts and criteria",
    )

    heading(doc, "B. MOS and Confidence Intervals", 2)
    para(
        doc,
        "For each (slug, method, level, display_modality, presentation_mode) cell with "
        "sufficient repeats, compute MOS and 95% CI; apply BT.500-style observer screening "
        "as documented in the analysis script.",
    )
    caption(doc, "TABLE VIII. Example MOS summary (replace with full analysis export).")
    make_table(
        doc,
        ["Method", "Level", "MOS±CI (A, desktop)", "MOS±CI (B, desktop)", "MOS±CI (VR cells)"],
        [
            ["Noise", "2", ("— [TODO]", True), ("— [TODO]", True), ("— [TODO]", True)],
            ["Noise", "10", ("— [TODO]", True), ("— [TODO]", True), ("— [TODO]", True)],
            ["Decimation", "2", ("— [TODO]", True), ("— [TODO]", True), ("— [TODO]", True)],
            ["Decimation", "10", ("— [TODO]", True), ("— [TODO]", True), ("— [TODO]", True)],
            ["Smoothing", "2/10", ("— [TODO]", True), ("— [TODO]", True), ("— [TODO]", True)],
            ["Combined", "2/10", ("— [TODO]", True), ("— [TODO]", True), ("— [TODO]", True)],
        ],
    )
    para_todo(doc, "Figure:", "psychometric curves MOS vs level per method/class (publishable plots)")

    heading(doc, "C. Correlation with Objective Metrics", 2)
    para(
        doc,
        "Primary objective index: PLER-2.0 (and documented variants). Baselines: ",
    )
    p = para(doc, "", first_line=True)
    todo(p, "list baselines actually computed (e.g., HD, RMS, MSDM2, FMPD, …) — fill from analysis pipeline")
    caption(doc, "TABLE IX. PLCC / SROCC vs MOS (pooled and per cell).")
    make_table(
        doc,
        ["Metric", "PLCC (all)", "SROCC (all)", "PLCC desktop_A", "PLCC VR_A"],
        [
            ["PLER-2.0", ("— [TODO]", True), ("— [TODO]", True), ("— [TODO]", True), ("— [TODO]", True)],
            ["Baseline 1", ("— [TODO]", True), ("— [TODO]", True), ("— [TODO]", True), ("— [TODO]", True)],
            ["Baseline 2", ("— [TODO]", True), ("— [TODO]", True), ("— [TODO]", True), ("— [TODO]", True)],
        ],
    )

    heading(doc, "D. Presentation and Modality Effects", 2)
    para_todo(
        doc,
        "Test whether MOS differs between Mode A and Mode B within desktop and within VR:",
        "statistical test, effect size, and interpretation",
    )
    para_todo(
        doc,
        "Test desktop vs VR within matched mode:",
        "statistical test; discuss HMD stereopsis / FOV confounds",
    )

    heading(doc, "E. Per-Class Behavior", 2)
    para_todo(
        doc,
        "Break down metric–MOS agreement by functional class (thin vs hard-edge vs masking):",
        "table or figure of SROCC by class",
    )

    # ----- VI. Discussion -----
    heading(doc, "VI. Discussion", 1)
    para(
        doc,
        "PLER-HQ separates geometric processing from textured/generative QA while retaining "
        "compatibility with literature anchors. Functional quotas deliberately oversample "
        "masking and hard features where classical FR indices fail. The four-cell MOS protocol "
        "acknowledges that viewpoint control is part of the measurement instrument [5].",
    )
    para_todo(
        doc,
        "Interpretation of obtained correlations and modality/mode effects:",
        "write after Table IX / statistical tests are filled",
    )
    para(
        doc,
        "Limitations. Full factorial objective evaluation on multi-million-face scans is "
        "expensive; MOS covers a subset. Heavy references may use display proxies. Mode B is "
        "a protocol variant relative to ethics language emphasizing controlled pairs; analyze "
        "separately. License of the public release (NC+permission vs dual-layer) remains under "
        "discussion and must respect upstream Stanford/Thingi10K/AIM@SHAPE terms.",
    )
    para(
        doc,
        "Another practical limit is browser/HMD GPU budget for dual viewports. Framing bugs "
        "(incorrect scale/center) can masquerade as 'low-quality references'; the kiosk "
        "therefore normalizes each pair by a shared AABB sphere fit. Low-poly slots such as "
        "the named low-poly automaton remain low-poly by asset design, not by render LOD.",
    )
    para(
        doc,
        "Publication wording. Do not claim full BT.2021 conformance or DSIS-by-the-book; "
        "state adapted BT.500-style paired similarity MOS with VR stereopsis screening by "
        "analogy.",
    )

    # ----- VII. Conclusion -----
    heading(doc, "VII. Conclusion", 1)
    para(
        doc,
        "We presented PLER-HQ, a 50-reference, six-class, four-operator × ten-level geometric "
        "FR mesh corpus (2000 distorted assets), and a laboratory similarity MOS protocol "
        "with four presentation cells (desktop/VR × auto/interactive). The corpus closes a "
        "documented gap left by classical small-N mesh QA and large textured/generative "
        "suites. Empirical MOS–metric results will complete the validation of PLER-2.0 on "
        "this controlled geometric axis.",
    )
    para_todo(
        doc,
        "Closing one-liner after results:",
        "strongest quantitative takeaway (best PLCC/SROCC and any modality caveat)",
    )

    # Extra planned-analysis detail to keep draft long enough for 8-12 pp editing
    heading(doc, "Appendix A. Planned Analysis Checklist", 1)
    para(
        doc,
        "This appendix is retained in the full draft so that missing empirical work is "
        "explicit. Camera-ready submissions may move it to supplementary material.",
        first_line=False,
    )
    caption(doc, "TABLE X. Analysis checklist (fill status in red until done).")
    make_table(
        doc,
        ["Item", "Status / value"],
        [
            ["Ethics approval ID(s)", ("— [TODO: HREC/REAC IDs]", True)],
            ["N per cell after screening", ("— [TODO]", True)],
            ["Outlier rule (BT.500-style)", ("— [TODO: document formula]", True)],
            ["MOS subset definition (pair list)", ("— [TODO: cite CSV/hash]", True)],
            ["PLER-2.0 version / commit", ("— [TODO]", True)],
            ["Baseline metric list", ("— [TODO]", True)],
            ["PLCC/SROCC table", ("— [TODO: Table IX]", True)],
            ["Mode A vs B test", ("— [TODO]", True)],
            ["Desktop vs VR test", ("— [TODO]", True)],
            ["Per-class SROCC figure", ("— [TODO]", True)],
            ["Public corpus URL / DOI", ("— [TODO: after release]", True)],
            ["Code / kiosk release tag", ("— [TODO]", True)],
        ],
    )

    heading(doc, "Appendix B. Operator Ladder Rationale (Extended)", 1)
    para(
        doc,
        "Noise lower end (sigma_rel = 5e-4) targets near-threshold amplitude on smooth "
        "primitives; upper end (0.05) is an intentional unacceptable anchor for 0-100 "
        "normalization against reference-vs-self. Decimation r = 0.005 retains only 0.5% of "
        "faces as a worst-case geometric collapse. Smoothing stops at 10 iterations to avoid "
        "spherical degeneration of organic shapes. Hybrid pairing uses the same index i so "
        "that 'level 7 hybrid' is interpretable as co-located severity on both axes rather "
        "than an arbitrary cross product.",
    )
    para(
        doc,
        "Implementation note: PyMeshLab 2025 targetperc proved unreliable in our pipeline; "
        "face-count targets are therefore absolute. Seeds are fixed (noise seed 42) so that "
        "regenerating the corpus reproduces vertex displacements. Combined order is always "
        "decimate-then-noise; reversing the order would be a different operator and is not "
        "part of PLER-HQ v1.",
    )

    # ----- Acknowledgment -----
    heading(doc, "Acknowledgment", 1)
    p = para(doc, "", first_line=False)
    todo(p, "Funding, ethics board IDs (HREC/REAC), and thanks")

    # ----- References -----
    heading(doc, "References", 1)
    refs = [
        "[1] G. Lavoue, \"A local roughness measure for 3D meshes and its application to visual masking,\" ACM Trans. Appl. Percept., 2009.",
        "[2] G. Lavoue and M. Corsini, \"A comparison of perceptually-based metrics for objective image quality assessment of 3D meshes,\" IEEE Trans. Multimedia, 2010.",
        "[3] Y. Nehme et al., \"Visual quality of 3D meshes with diffuse colors in virtual reality,\" IEEE Trans. Vis. Comput. Graphics, 2021.",
        "[4] Y. Nehme et al., \"Textured mesh quality assessment: Large-scale dataset and deep learning-based metrics,\" ACM Trans. Graph., 2023.",
        "[5] B. E. Rogowitz and H. Rushmeier, \"Are image quality metrics adequate to evaluate the quality of geometric objects?\" Proc. SPIE, 2001.",
        "[6] ITU-R Recommendation BT.2021, \"Subjective methods for the assessment of stereoscopic 3DTV systems.\"",
        "[7] S. Silva et al., \"Perceived quality of simplified 3D models,\" (IEETA simplification study), 2009.",
        "[8] Y. Chen et al., \"SJTU-TMQA: A quality assessment database for textured mesh,\" IEEE ICASSP, 2024.",
        "[9] Q. Yang et al., \"TDMD: A dynamic mesh quality assessment database,\" IEEE Trans. Vis. Comput. Graphics, 2024.",
        "[10] A. Sarvestani et al., \"HybridMQA,\" IEEE/CVF CVPR, 2025.",
        "[11] Y. Zhang et al., \"MATE-3D,\" IEEE/CVF ICCV, 2025.",
        "[12] T23D-CompBench / Rank2Score, arXiv:2509.23841, 2025.",
        "[13] DB-3DME, arXiv:2606.10142, 2026.",
        "[14] Hunyuan3D Team, HY3D-Bench, arXiv:2602.03907, 2026.",
        "[15] DHQA-4D, arXiv:2510.03874, 2025.",
        "[16] Z. Zhang et al., DDH-QA, arXiv:2212.12734.",
        "[17] A. Ak et al., \"BASICS,\" IEEE Trans. Multimedia, 2024.",
        "[18] Y. Liu et al., LS-PCQA (large-scale point cloud QA).",
        "[19] K. Yang et al., \"DPCD,\" IEEE ICME, 2025.",
        "[20] PointQ-Bench, arXiv:2605.28241, 2026.",
        "[21] ITU-R Recommendation BT.500, \"Methodology for the subjective assessment of the quality of television pictures.\"",
        "[22] ITU-T Recommendation P.910, \"Subjective video quality assessment methods for multimedia applications.\"",
        "[23] M. Garland and P. S. Heckbert, \"Surface simplification using quadric error metrics,\" Proc. SIGGRAPH, 1997.",
        "[24] H. Wallach and D. N. O'Connell, \"The kinetic depth effect,\" J. Exp. Psychol., 1953.",
        "[25] J. T. Todd, \"The perception of three-dimensional structure from rigid motion,\" 1984.",
        "[26] Stanford 3D Scanning Repository. http://graphics.stanford.edu/data/3Dscanrep/",
        "[27] Q. Zhou and A. Jacobson, Thingi10K, arXiv:1605.04797.",
        "[28] J. G. March et al., \"Quantifying reality,\" SIGGRAPH, 2026.",
        "[29] N. Kawabata, 3D CG image quality assessment, EI / IQSP, 2025.",
        "[30] --- [TODO: PLER-2.0 primary metric paper / thesis citation once finalized].",
    ]
    for ref in refs:
        p = para(doc, "", first_line=False, space_after=3)
        if ref.startswith("[30]"):
            add_run(p, ref, size=9, color=RED, italic=True)
        else:
            add_run(p, ref, size=9)

    # Draft note footer
    p = para(doc, "", first_line=False, space_after=2)
    add_run(
        p,
        "Draft note: single-column editing layout with IEEE fonts; reflow to IVCNZ two-column "
        "camera-ready template before submission. Red text marks missing numbers/authors.",
        size=8,
        italic=True,
        color=RED,
    )

    OUT.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(OUT))
    print(f"wrote {OUT}")
    return OUT


if __name__ == "__main__":
    build()
