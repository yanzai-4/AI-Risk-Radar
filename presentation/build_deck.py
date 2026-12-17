"""Builds the AI Risk Radar class presentation (15 slides plus 6 backup slides) as a .pptx file."""

from __future__ import annotations

import sys
from pathlib import Path

from deck_kit import (
    AMBER,
    AMBER_PALE,
    BORDER,
    DARK,
    DARK_2,
    DARK_LINE,
    FAINT,
    INK,
    MINT,
    MONO,
    MUTED,
    ON_DARK,
    ON_DARK_MUTED,
    PAPER,
    TEAL,
    TEAL_PALE,
    TEAL_SOFT,
    WHITE,
    P,
    R,
    arrow,
    box,
    code,
    code_height,
    dot,
    hline,
    pic,
    pic_fit,
    pill,
    set_background,
    table,
    text,
)
from pptx import Presentation
from pptx.util import Emu

HERE = Path(__file__).resolve().parent
ASSETS = HERE / "assets"

X0, X1 = 0.6, 12.73
CW = X1 - X0
SECTIONS = ("Problem", "Design", "Code", "Demo", "Next")
SECTION_X = (8.02, 8.97, 9.92, 10.88, 11.83)
TOTAL = 15
BACKUPS = 6
QR_D = 0.98
QR_X, QR_Y = X1 - QR_D, 0.68
URL = "riskradar.ryan-yan.site"
REPO_URL = "github.com/yanzai-4/AI-Risk-Radar"

# Four equal columns across the content width.
COL_W, COL_GAP = 2.82, 0.283
COLS = tuple(X0 + i * (COL_W + COL_GAP) for i in range(4))


def assets() -> dict[str, Path]:
    """Return every image the deck uses by name, failing early if one is missing."""
    files = {
        "bg": "bg-light.png",
        "bg_dark": "bg-galaxy.png",
        "bg_stage": "bg-stage.png",
        "trend_stage": "trend-stage.jpg",
        "logo": "logo.png",
        "qr": "qr.png",
        "input": "input.jpg",
        "globe": "icon-globe.png",
        "cursor": "icon-cursor.png",
        "check": "icon-check.png",
        "demo_describe": "demo-describe.jpg",
        "demo_read": "demo-read.jpg",
        "demo_explore": "demo-explore.jpg",
        "demo_ask": "demo-ask.jpg",
        "chart_years": "chart-years.jpg",
        "chart_heatmap": "chart-heatmap.jpg",
        "chart_graph": "chart-graph.jpg",
        "chart_flow": "chart-flow.jpg",
        "chart_map": "chart-map.jpg",
        "chart_disclosed": "chart-disclosed.jpg",
    }
    paths = {name: ASSETS / file for name, file in files.items()}
    missing = sorted(str(p) for p in paths.values() if not p.is_file())
    if missing:
        raise FileNotFoundError(f"missing deck assets: {missing}")
    return paths


def qr_badge(slide, img, *, dark: bool = False) -> None:
    """Draw the live-site QR code in the top-right corner."""
    box(slide, QR_X, QR_Y, QR_D, QR_D, fill=WHITE, line=None if dark else BORDER, radius=0.08)
    pic(slide, img["qr"], QR_X + 0.07, QR_Y + 0.07, QR_D - 0.14, QR_D - 0.14, radius=0)
    text(
        slide,
        QR_X - 1.72,
        QR_Y + QR_D - 0.23,
        1.6,
        0.2,
        "scan to try it",
        size=8.5,
        color=ON_DARK_MUTED if dark else MUTED,
        font=MONO,
        align="r",
    )


def chrome(
    slide, img, section: int | None, tag: str, title: str, page: int | str, *, dark: bool = False
) -> None:
    """Draw the shared frame; section None hides the progress steps, a str page is shown as is."""
    set_background(slide, img["bg_stage" if dark else "bg"])
    accent, ink, muted = (TEAL_SOFT, WHITE, ON_DARK_MUTED) if dark else (TEAL, INK, MUTED)
    text(
        slide,
        X0,
        0.42,
        7.0,
        0.25,
        tag.upper(),
        size=10.5,
        color=accent,
        bold=True,
        font=MONO,
        spc=150,
    )
    if section is not None:
        for i, (name, x) in enumerate(zip(SECTIONS, SECTION_X, strict=True)):
            active, done = i == section, i < section
            fill = (MINT if dark else TEAL) if active else (TEAL_SOFT if done else None)
            dot(
                slide,
                x,
                0.475,
                0.115,
                fill=fill,
                lw=0.75,
                line=None if active or done else (ON_DARK_MUTED if dark else FAINT),
            )
            text(
                slide,
                x + 0.17,
                0.44,
                0.85,
                0.2,
                name,
                size=9,
                color=ink if active else muted,
                bold=active,
                font=MONO,
            )
    text(slide, X0, 0.8, CW - 1.2, 0.62, title, size=30, color=ink, bold=True, anchor="m")
    qr_badge(slide, img, dark=dark)
    number = page if isinstance(page, str) else f"{page:02d} / {TOTAL:02d}"
    text(slide, X0, 7.02, 3.0, 0.2, "AI Risk Radar", size=9, color=muted, font=MONO)
    text(slide, X1 - 1.5, 7.02, 1.5, 0.2, number, size=9, color=muted, font=MONO, align="r")


def label(slide, x, y, w, value: str, *, color=TEAL) -> None:
    """Draw a small upper-case section label."""
    text(slide, x, y, w, 0.24, value.upper(), size=10, color=color, bold=True, font=MONO, spc=120)


def new_slide(prs, notes: str):
    """Add a blank slide carrying its speaker notes."""
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    slide.notes_slide.notes_text_frame.text = notes.strip()
    return slide


def step_cards(slide, steps, y, h, *, size=12.0) -> None:
    """Draw one row of numbered step cards joined by arrows; each step is (name, what, tag)."""
    w = (CW - (len(steps) - 1) * COL_GAP) / len(steps)
    for i, (name, what, tag) in enumerate(steps):
        x = X0 + i * (w + COL_GAP)
        box(slide, x, y, w, h)
        dot(slide, x + 0.25, y + 0.22, 0.46, label=str(i + 1), size=14)
        text(slide, x + 0.85, y + 0.22, w - 1.0, 0.46, name, size=19, bold=True, anchor="m")
        text(slide, x + 0.25, y + 0.86, w - 0.5, h - 1.0, what, size=size, color=MUTED, line=1.18)
        if tag:
            pill(slide, x + 0.25, y + h - 0.49, w - 0.5, 0.31, tag, size=9.5)
        if i < len(steps) - 1:
            arrow(
                slide,
                x + w + 0.04,
                y + h / 2,
                x + w + COL_GAP - 0.04,
                y + h / 2,
                color=TEAL,
                lw=2.0,
            )


# --------------------------------------------------------------------------- slides


def slide_title(prs, img) -> None:
    """Slide 1: title."""
    s = new_slide(
        prs,
        """
[Speaker A · 0:00-0:20]
Hi everyone. This is AI Risk Radar.
Every dot behind me is one real incident where an AI system caused harm. There are 1,832 of them.
You describe the AI product you want to launch. The app shows how similar products already failed, and what to do about it.
""",
    )
    set_background(s, img["bg_dark"])
    qr_badge(s, img, dark=True)
    pic(s, img["logo"], 0.8, 1.15, 0.62, 0.62, radius=0.12)
    text(
        s,
        1.6,
        1.33,
        5.0,
        0.3,
        "CS5130  ·  FINAL PROJECT",
        size=11.5,
        color=TEAL_SOFT,
        bold=True,
        font=MONO,
        spc=150,
    )
    text(s, 0.8, 2.2, 8.0, 1.15, "AI Risk Radar", size=66, color=WHITE, bold=True, anchor="m")
    text(
        s,
        0.8,
        3.45,
        7.2,
        0.95,
        "Describe your AI product. See how similar ones already failed.",
        size=23,
        color=ON_DARK_MUTED,
        line=1.2,
    )
    stats = (("1,832", "AI incidents"), ("7", "risk types"), ("2,124", "known fixes"))
    for i, (num, what) in enumerate(stats):
        x = 0.8 + i * 2.15
        box(s, x, 4.75, 1.97, 0.97, fill=DARK_2, line=DARK_LINE)
        text(s, x + 0.2, 4.87, 1.6, 0.4, num, size=21, color=WHITE, bold=True)
        text(s, x + 0.2, 5.3, 1.7, 0.28, what, size=11.5, color=ON_DARK_MUTED)
    text(s, 0.8, 6.52, 4.0, 0.3, URL, size=13, color=TEAL_SOFT, font=MONO)
    text(
        s,
        7.2,
        6.92,
        5.6,
        0.25,
        "Each dot is one incident. Similar incidents are placed close together.",
        size=9.5,
        color=ON_DARK_MUTED,
        align="r",
    )


def slide_problem(prs, img) -> None:
    """Slide 2: the problem."""
    s = new_slide(
        prs,
        """
[Speaker A · 0:20-1:10]
First, the problem.
An AI incident is a real case where an AI system harmed someone, or almost did. For example, a chatbot that gave dangerous medical advice.
On this chart, each dot is one incident, placed in the year it became public. In 2012 there were 8. In 2025 there were 474. That is 59 times as many.
The same patterns repeat: unsafe chatbot advice, deepfake fraud, biased hiring tools.
That means many of these failures are not new. The same mistake was already made, and it is on record.
""",
    )
    chrome(s, img, 0, "01 · Problem", "AI incidents are rising", 2, dark=True)
    lw_ = 8.0
    pic(s, img["trend_stage"], X0, 1.8, lw_, 3.2, line=DARK_LINE)
    text(
        s,
        X0,
        5.08,
        lw_,
        0.25,
        "Each dot is one incident, placed in the year it became public. 2026 is not over yet.",
        size=11,
        color=ON_DARK_MUTED,
    )
    box(s, X0, 5.45, lw_, 1.28, fill=DARK_2, line=DARK_LINE, radius=0.14)
    label(s, X0 + 0.3, 5.6, 5.0, "Definition · AI incident", color=TEAL_SOFT)
    text(
        s,
        X0 + 0.3,
        5.87,
        lw_ - 0.5,
        0.35,
        "A real case where an AI system harmed someone, or almost did.",
        size=15.5,
        bold=True,
        color=WHITE,
    )
    text(
        s,
        X0 + 0.3,
        6.27,
        lw_ - 0.6,
        0.3,
        "Example: a chatbot that gave dangerous medical advice.",
        size=12.5,
        color=ON_DARK_MUTED,
    )

    rx = X0 + lw_ + 0.45
    rw = X1 - rx
    text(s, rx, 1.9, rw, 0.9, "59×", size=58, color=MINT, bold=True, anchor="m")
    text(
        s,
        rx,
        2.85,
        rw,
        0.6,
        "more incidents became public in 2025 than in 2012 (8 → 474)",
        size=13.5,
        color=ON_DARK,
        line=1.2,
    )
    hline(s, rx, 3.63, rw, color=DARK_LINE)
    text(s, rx, 3.73, rw, 0.9, "1,832", size=58, color=WHITE, bold=True, anchor="m")
    text(
        s,
        rx,
        4.68,
        rw,
        0.6,
        "real incidents in a public database, built from 7,379 news reports",
        size=13.5,
        color=ON_DARK_MUTED,
        line=1.2,
    )
    box(s, rx, 5.45, rw, 1.28, fill=DARK_2, line=DARK_LINE, radius=0.14)
    text(s, rx + 0.25, 5.6, rw - 0.5, 0.35, "Recurring patterns", size=13.5, color=WHITE, bold=True)
    text(
        s,
        rx + 0.25,
        5.98,
        rw - 0.5,
        0.65,
        "Unsafe chatbot advice, deepfake fraud, biased hiring tools.",
        size=12,
        color=ON_DARK_MUTED,
        line=1.2,
    )


def slide_answer(prs, img) -> None:
    """Slide 3: users and what the app does."""
    s = new_slide(
        prs,
        """
[Speaker A · 1:10-2:00]
Before a team launches an AI product, they want to know what could go wrong.
That is hard to answer with a keyword search, because it only finds incidents that use the same words.
AI Risk Radar takes one paragraph about your product.
It returns a report with three parts: a score for each of 7 risk types, the 10 past incidents most similar to your product, and recommended fixes for the top 3 risks.
The users are AI product teams, compliance reviewers, and students of AI safety.
""",
    )
    chrome(s, img, 0, "01 · Problem", "Our solution", 3)
    label(s, X0, 1.8, 5.5, "Input · one paragraph")
    pic(s, img["input"], X0, 2.15, 5.5, 3.18, line=BORDER)
    arrow(s, 6.28, 3.74, 6.82, 3.74, color=TEAL, lw=2.0)

    rx, rw = 7.0, X1 - 7.0
    label(s, rx, 1.8, rw, "Output · a risk report")
    rows = (
        ("Scores for 7 risk types", "Bias, privacy, misinformation, misuse and more"),
        ("The 10 most similar past incidents", "Each linked to its news sources"),
        ("Recommended fixes for the top 3 risks", "Selected from 2,124 known fixes"),
    )
    for i, (head, sub) in enumerate(rows):
        y = 2.15 + i * 1.09
        box(s, rx, y, rw, 1.0)
        dot(s, rx + 0.28, y + 0.27, 0.46, label=str(i + 1), size=14)
        text(s, rx + 0.98, y + 0.17, rw - 1.2, 0.35, head, size=16.5, bold=True)
        text(s, rx + 0.98, y + 0.55, rw - 1.2, 0.3, sub, size=12.5, color=MUTED)

    label(s, X0, 5.62, 5.5, "Intended users")
    who = (("AI product teams", 1.64), ("Compliance reviewers", 1.96), ("AI safety students", 1.78))
    x = X0
    for name, w in who:
        pill(
            s,
            x,
            5.97,
            w,
            0.44,
            name,
            size=11.5,
            font="Host Grotesk",
            color=INK,
            fill=WHITE,
            line=BORDER,
        )
        x += w + 0.1
    box(s, rx, 5.62, rw, 1.11, fill=TEAL_PALE, line=None, radius=0.14)
    text(s, rx + 0.3, 5.76, rw - 0.6, 0.3, "Matched by meaning", size=14, bold=True, color=TEAL)
    text(
        s,
        rx + 0.3,
        6.1,
        rw - 0.6,
        0.55,
        "Incidents are matched by meaning, so a similar case is found even when it uses "
        "different words.",
        size=12.5,
        color=INK,
        line=1.2,
    )


def slide_architecture(prs, img) -> None:
    """Slide 4: layers and modules."""
    s = new_slide(
        prs,
        """
[Speaker A · 2:00-2:50]
Here is how it is built. Three layers.
On top is the web app. It runs in the browser and requests data from the backend.
The backend is Python. It has one service class per feature: the risk check, similar-incident search, statistics, and chat.
At the bottom is the data. A pandas pipeline loads the public files, cleans them, and saves them to storage. It runs ahead of time, not on each visit.
On the right is the code layout: 17 Python packages, each with one responsibility, and a tests folder with the same layout.
One rule: upper layers call lower layers, never the reverse.
Notice the three stores at the bottom. There is one for each way we retrieve data. That is the next slide.
""",
    )
    chrome(s, img, 1, "02 · Design", "Architecture", 4)
    lx, bx, bw = X0, 2.15, 5.85
    layers = (
        (1.8, 0.95, "Web app", "browser"),
        (3.2, 1.75, "Backend", "application logic"),
        (5.4, 1.33, "Data", "pipeline and storage"),
    )
    for y, _h, name, sub in layers:
        text(s, lx, y + 0.1, 1.45, 0.32, name, size=16, color=TEAL, bold=True)
        text(s, lx, y + 0.45, 1.45, 0.28, sub, size=11.5, color=MUTED)

    box(s, bx, 1.8, bw, 0.95, line=TEAL, lw=1.5)
    text(s, bx + 0.3, 1.93, 3.6, 0.32, "React web app", size=15.5, bold=True)
    text(
        s, bx + 0.3, 2.29, 4.2, 0.28, "Pages, charts and chat in your browser", size=12, color=MUTED
    )
    arrow(s, bx + bw / 2, 2.77, bx + bw / 2, 3.17)
    text(
        s,
        bx + bw / 2 + 0.15,
        2.86,
        2.7,
        0.22,
        "HTTP requests, JSON responses",
        size=9,
        color=MUTED,
        font=MONO,
    )

    box(s, bx, 3.2, bw, 1.75)
    text(s, bx + 0.3, 3.32, 2.5, 0.32, "Python backend", size=15.5, bold=True)
    pill(s, bx + bw - 1.25, 3.33, 0.95, 0.3, "FastAPI", size=9.5)
    features = (
        ("Risk check", "risk report"),
        ("Similar cases", "semantic search"),
        ("Statistics", "pandas"),
        ("Chat", "cited answers"),
    )
    fw = (bw - 0.6 - 3 * 0.12) / 4
    for i, (name, sub) in enumerate(features):
        fx = bx + 0.3 + i * (fw + 0.12)
        box(s, fx, 3.82, fw, 0.92, fill=TEAL_PALE, line=None)
        text(s, fx, 3.95, fw, 0.3, name, size=12.5, bold=True, color=TEAL, align="c")
        text(s, fx, 4.3, fw, 0.25, sub, size=10.5, color=MUTED, align="c")
    arrow(s, bx + 4.47, 4.97, bx + 4.47, 5.37)
    text(s, bx + 4.62, 5.06, 1.3, 0.22, "reads", size=9, color=MUTED, font=MONO)

    half = 2.75
    for x, name, sub, tag in (
        (bx, "Data pipeline", "pandas: load, clean, check", "runs ahead of time"),
        (bx + bw - half, "Storage", "one per retrieval method", "MySQL · Qdrant · Neo4j"),
    ):
        box(s, x, 5.4, half, 1.33, fill=DARK, line=None, radius=0.12)
        text(s, x + 0.3, 5.54, half - 0.5, 0.32, name, size=15.5, bold=True, color=ON_DARK)
        text(s, x + 0.3, 5.91, half - 0.4, 0.28, sub, size=11.5, color=ON_DARK_MUTED)
        text(s, x + 0.3, 6.3, half - 0.4, 0.22, tag, size=9, color=MINT, font=MONO)
    arrow(s, bx + half + 0.03, 6.06, bx + bw - half - 0.03, 6.06, color=TEAL, lw=2.0)

    px, pw = 8.4, X1 - 8.4
    box(s, px, 1.8, pw, 4.93)
    label(s, px + 0.28, 2.02, pw - 0.5, "17 Python packages")
    packages = (
        ("ingestion/", "load and clean raw files"),
        ("analytics/", "count and group for charts"),
        ("ml/", "train the risk-type model"),
        ("services/", "application features"),
        ("api/", "the API the web app calls"),
        ("tests/", "1,076 tests, same layout"),
    )
    for i, (name, job) in enumerate(packages):
        y = 2.45 + i * 0.58
        if i:
            hline(s, px + 0.28, y, pw - 0.56)
        text(s, px + 0.28, y + 0.16, 1.4, 0.28, name, size=12.5, bold=True, font=MONO)
        text(s, px + 1.72, y + 0.16, pw - 1.95, 0.28, job, size=12.5, color=MUTED)
    box(
        s,
        px + 0.28,
        6.03,
        pw - 0.56,
        0.5,
        fill=TEAL_PALE,
        line=None,
        paras="Upper layers call lower layers, never the reverse.",
        size=11,
        bold=True,
        color=TEAL,
    )


def slide_retrieval(prs, img) -> None:
    """Slide 5: the three retrieval methods and where the app uses each."""
    s = new_slide(
        prs,
        """
[Speaker A · 2:50-3:50]
We retrieve data in three ways, because users ask three kinds of questions.
First, a traditional SQL query on MySQL. It finds exact facts: show incident 631, or count the incidents in 2025. It serves the incident and company pages, the keyword search, and the statistics.
Second, RAG, retrieval-augmented generation. We convert your description to a vector, a list of numbers that captures its meaning, and find the ten nearest incidents in Qdrant. This finds similar cases even when the words differ. Then the language model writes the summary from those ten incidents only.
Third, GraphRAG. Neo4j stores incidents, companies and risk types as a graph. Starting from one incident, we follow the links to incidents that share a company, a risk subtype or a harmed party, and pass those to the language model.
In every case the model may cite only what retrieval returned. A validator rejects any other citation. In the chat, the agent picks the methods each question needs.
""",
    )
    chrome(s, img, 1, "02 · Design", "Three retrieval methods", 5)
    methods = (
        (
            "SQL query",
            "traditional structured query",
            "MySQL",
            "Finds exact facts",
            ("filters", "SQL query", "exact rows"),
            "“Show incident #631.” “How many incidents in 2025?”",
            "Incident and company pages, keyword search, statistics",
        ),
        (
            "RAG",
            "retrieval-augmented generation",
            "Qdrant + LLM",
            "Finds similar cases",
            ("your text", "vector search", "LLM answer"),
            "“Which past incidents look like my product?”",
            "Risk report: the 10 similar incidents and the written summary",
        ),
        (
            "GraphRAG",
            "RAG over a knowledge graph",
            "Neo4j + LLM",
            "Finds connected cases",
            ("incident", "graph links", "LLM answer"),
            "“What else went wrong at the same company?”",
            "Chat answers on related incidents; the “How incidents connect” chart",
        ),
    )
    mw, y0, h = (CW - 2 * 0.25) / 3, 1.8, 3.72
    stage_w, stage_gap = (0.78, 1.16, 0.98), 0.178
    for i, (name, full, store, finds, flow, question, used) in enumerate(methods):
        x = X0 + i * (mw + 0.25)
        ix, iw = x + 0.3, mw - 0.6
        box(s, x, y0, mw, h)
        text(s, ix, y0 + 0.2, iw - 1.4, 0.36, name, size=19, bold=True)
        pill(s, x + mw - 1.55, y0 + 0.23, 1.25, 0.3, store, size=9.5)
        text(s, ix, y0 + 0.6, iw, 0.22, full, size=9.5, color=MUTED, font=MONO)
        text(s, ix, y0 + 0.93, iw, 0.34, finds, size=16, bold=True, color=TEAL)
        fx, fy = ix, y0 + 1.45
        for j, (stage, sw) in enumerate(zip(flow, stage_w, strict=True)):
            if j:
                arrow(s, fx - stage_gap + 0.03, fy + 0.17, fx - 0.03, fy + 0.17, color=TEAL, lw=1.5)
            pill(
                s,
                fx,
                fy,
                sw,
                0.34,
                stage,
                size=8.5,
                fill=TEAL_PALE if j < 2 else DARK,
                color=TEAL if j < 2 else MINT,
            )
            fx += sw + stage_gap
        label(s, ix, y0 + 2.03, iw, "Answers")
        text(s, ix, y0 + 2.29, iw, 0.5, question, size=12.5, line=1.15)
        label(s, ix, y0 + 2.88, iw, "Used in")
        text(s, ix, y0 + 3.14, iw, 0.5, used, size=12.5, color=MUTED, line=1.15)

    by = y0 + h + 0.2
    bh = 6.73 - by
    box(s, X0, by, CW, bh, fill=TEAL_PALE, line=None, radius=0.14)
    notes = (
        (
            "Evidence-only answers",
            "The LLM may cite only what retrieval returned. A validator rejects any other citation.",
        ),
        (
            "Chosen per question",
            "In the chat, the agent picks the methods each question needs and can combine them.",
        ),
    )
    nw = (CW - 0.6 - 0.4) / 2
    for i, (head, what) in enumerate(notes):
        x = X0 + 0.3 + i * (nw + 0.4)
        text(s, x, by + 0.13, nw, 0.28, head, size=13.5, bold=True, color=TEAL)
        text(s, x, by + 0.43, nw, 0.5, what, size=11.5, line=1.15)


def slide_classes(prs, img) -> None:
    """Slide 6: class diagram."""
    s = new_slide(
        prs,
        """
[Speaker A · 3:50-4:35]
This is our class diagram. Read it from top to bottom.
RiskAssessmentService builds the risk report. It needs three helpers: one converts text to vectors, one predicts the risk type, and one writes the summary.
It does not know which class does each job. It only knows the interface: a list of methods a class must have.
The bottom row shows the classes that implement each interface.
On the right is inheritance. Tool is an abstract base class, and the ten chat tools are its subclasses. My teammate will show that in code.
""",
    )
    chrome(s, img, 1, "02 · Design", "Class diagram", 6)
    top_w = 3 * COL_W + 2 * COL_GAP
    for x, w, name, sub in (
        (COLS[0], top_w, "RiskAssessmentService", "builds the risk report"),
        (COLS[3], COL_W, "ChatAgent", "answers questions"),
    ):
        box(s, x, 1.8, w, 0.95, fill=DARK, line=None, radius=0.12)
        text(s, x, 1.95, w, 0.32, name, size=15, bold=True, color=ON_DARK, font=MONO, align="c")
        text(s, x, 2.33, w, 0.26, sub, size=12, color=ON_DARK_MUTED, align="c")

    roles = (
        (
            "interface",
            "Embedder",
            "converts text to vectors",
            (
                ("FastEmbedEmbedder", "text-to-vector model"),
                ("HashingEmbedder", "offline fallback"),
            ),
        ),
        (
            "interface",
            "RiskModel",
            "predicts the risk type",
            (("SklearnRiskModel", "our trained model"), ("test fake", "used in unit tests")),
        ),
        (
            "interface",
            "StructuredOutputPort",
            "writes the summary",
            (
                ("StructuredOutputRunner", "calls the LLM"),
                ("DisabledStructuredOutput", "template fallback"),
            ),
        ),
        (
            "abstract class",
            "Tool",
            "one chat tool",
            (
                ("SemanticSearchTool", "finds similar incidents"),
                ("IncidentLookupTool", "returns one incident by ID"),
                ("+ 8 more tools", ""),
            ),
        ),
    )
    for i, (kind, name, job, impls) in enumerate(roles):
        x, mid = COLS[i], COLS[i] + COL_W / 2
        arrow(s, mid, 2.78, mid, 3.2, dash=True)
        box(s, x, 3.22, COL_W, 1.3, fill=PAPER, line=TEAL, lw=1.25, dash=True)
        text(s, x, 3.35, COL_W, 0.22, f"«{kind}»", size=9.5, color=TEAL, font=MONO, align="c")
        text(s, x, 3.63, COL_W, 0.34, name, size=15.5, bold=True, align="c")
        text(s, x, 4.05, COL_W, 0.28, job, size=12, color=MUTED, align="c")
        arrow(s, mid, 4.98, mid, 4.56, color=TEAL, lw=1.5)
        box(s, x, 5.0, COL_W, 1.73)
        paras = []
        for cls, what in impls:
            mono = cls[0].isupper()
            paras.append(
                P(
                    R(
                        cls,
                        font=MONO if mono else "Host Grotesk",
                        bold=True,
                        color=INK if what else MUTED,
                    ),
                    after=1 if what else 0,
                )
            )
            if what:
                paras.append(P(R(what, color=MUTED), after=8))
        text(s, x + 0.22, 5.1, COL_W - 0.44, 1.53, paras, size=11, line=1.1, anchor="m")
    text(s, COLS[0] + COL_W / 2 + 0.12, 2.88, 1.0, 0.2, "uses", size=9.5, color=MUTED, font=MONO)
    text(
        s, COLS[0] + COL_W / 2 + 0.12, 4.66, 1.2, 0.2, "implements", size=9.5, color=TEAL, font=MONO
    )
    text(s, COLS[3] + COL_W / 2 + 0.12, 4.66, 1.2, 0.2, "inherits", size=9.5, color=TEAL, font=MONO)


def slide_decisions(prs, img) -> None:
    """Slide 7: four design decisions."""
    s = new_slide(
        prs,
        """
[Speaker A · 4:35-5:20]
Four design decisions.
One: services depend on interfaces, not implementations. We can replace one part without touching the rest, and tests plug in fakes.
Two: risk scores are repeatable. 85% of a score is our trained model's probability, and 15% comes from the retrieved incidents. The language model never scores.
Three: the data pipeline is idempotent. That means running it twice gives the same result as running it once. Each step skips input it has already processed, so a failed run can simply be started again.
Four: the app is robust to failures. Every external call has a timeout and retries. If the language model or the graph database is down, a fallback takes over and the rest of the app keeps working.
""",
    )
    chrome(s, img, 1, "02 · Design", "Design decisions", 7)
    decisions = (
        (
            "Interfaces, not implementations",
            "Each service receives its helpers through an interface. Only container.py creates "
            "the concrete classes.",
            "Parts can be replaced independently. Tests use fakes.",
        ),
        (
            "Repeatable risk scores",
            "Each score is 85% our model's probability and 15% the retrieved incidents. "
            "The LLM never scores.",
            "Same input, same score. Every score is traceable.",
        ),
        (
            "Idempotent pipeline",
            "Running the pipeline twice gives the same result as once. Each step skips "
            "unchanged input, and writes update rows by ID.",
            "Safe to re-run after a failure. No duplicate rows.",
        ),
        (
            "Robust to failures",
            "Every external call has a timeout and retries. If the LLM or the graph is down, "
            "a fallback takes over.",
            "A failure degrades one feature, not the whole app.",
        ),
    )
    for i, (head, what, why) in enumerate(decisions):
        x, iw = COLS[i], COL_W - 0.56
        box(s, x, 1.8, COL_W, 4.93)
        dot(s, x + 0.28, 2.05, 0.52, label=str(i + 1), size=16)
        text(s, x + 0.28, 2.78, iw, 0.72, head, size=18, bold=True, line=1.1)
        text(s, x + 0.28, 3.62, iw, 1.6, what, size=12, color=MUTED, line=1.25)
        box(s, x + 0.18, 5.4, COL_W - 0.36, 1.13, fill=TEAL_PALE, line=None, radius=0.1)
        label(s, x + 0.34, 5.53, 2.0, "Benefit")
        text(s, x + 0.34, 5.81, COL_W - 0.68, 0.62, why, size=11.5, bold=True, line=1.15)


def slide_data_flow(prs, img) -> None:
    """Slide 8: how data is handled."""
    s = new_slide(
        prs,
        """
[Speaker B · 5:20-6:15]
Before any of that works, we need clean data. Public data is messy, so every file goes through four steps.
Load: pandas reads six CSV files. If a required column is missing, the run stops with an error.
Clean: we trim spaces, convert text to dates, and merge different names for the same company.
Check: rows we cannot repair are dropped, and every repair and every drop is recorded.
Analyze: we group and count the clean rows for the charts.
Here are the real numbers. Of 8,191 news reports we kept 7,379. 812 had no URL, so there was no source to show. Of 2,206 fixes we kept 2,124 and repaired 402.
Three rules: check the columns first, record every repair and drop, and raise a clear error on invalid input.
""",
    )
    chrome(s, img, 1, "02 · Design", "Data pipeline", 8)
    steps = (
        (
            "Load",
            "pandas reads 6 CSV files. A missing required column stops the run.",
            "pd.read_csv",
        ),
        (
            "Clean",
            "Trim spaces, convert text to dates, merge names for the same company.",
            "str.strip · to_datetime",
        ),
        (
            "Check",
            "Rows that cannot be repaired are dropped. Every repair and drop is recorded.",
            "DataQualityReport",
        ),
        ("Analyze", "Group and count the clean rows for the charts.", "groupby · size"),
    )
    step_cards(s, steps, 1.8, 2.25)

    lw_ = 7.35
    box(s, X0, 4.27, lw_, 2.46)
    label(s, X0 + 0.28, 4.45, 5.0, "Rows in → rows kept")
    rows = (
        ("News reports", 8191, 7379, "812 had no URL"),
        ("Known fixes", 2206, 2124, "82 dropped, 402 repaired"),
        ("Incidents", 1834, 1832, "2 were duplicates"),
    )
    for i, (name, raw, kept, note) in enumerate(rows):
        y = 4.9 + i * 0.58
        text(s, X0 + 0.28, y, 1.45, 0.3, name, size=12.5, bold=True, anchor="m")
        box(s, X0 + 1.7, y + 0.07, 1.5, 0.16, fill=BORDER, line=None, radius=0.08)
        box(s, X0 + 1.7, y + 0.07, 1.5 * kept / raw, 0.16, fill=TEAL, line=None, radius=0.08)
        text(
            s,
            X0 + 3.35,
            y,
            1.65,
            0.3,
            f"{raw:,} → {kept:,}",
            size=11.5,
            bold=True,
            font=MONO,
            anchor="m",
        )
        text(s, X0 + 5.02, y, 2.25, 0.3, note, size=11, color=MUTED, anchor="m")

    rx, rw = X0 + lw_ + 0.2, CW - lw_ - 0.2
    box(s, rx, 4.27, rw, 2.46, fill=TEAL_PALE, line=None, radius=0.14)
    label(s, rx + 0.28, 4.45, rw - 0.5, "Three rules")
    rules = (
        "Check the columns before processing",
        "Record every repair and every drop",
        "Raise a clear error on invalid input",
    )
    for i, rule in enumerate(rules):
        y = 4.87 + i * 0.6
        dot(s, rx + 0.28, y + 0.03, 0.34)
        pic(s, img["check"], rx + 0.35, y + 0.1, 0.2, 0.2, radius=0)
        text(s, rx + 0.78, y, rw - 0.95, 0.4, rule, size=12.5, bold=True, anchor="m", line=1.05)


TOOL_BASE = '''
class Tool(ABC):
    """A named capability the planner can choose."""

    name: str
    required_args: tuple[str, ...] = ()

    def run(self, action, ctx):
        """Validate the arguments, then execute the tool."""
        self.validate(action)
        return self._run(action, ctx)

    @abstractmethod
    def _run(self, action, ctx):
        """Execute the tool with validated arguments."""
'''

TOOL_CHILD = '''
class IncidentLookupTool(Tool):
    """Returns the details of one incident by id."""

    name = "incident_lookup"
    required_args = ("incident_id",)

    def __init__(self, incidents: IncidentService):
        """Wrap the incident service."""
        self._incidents = incidents

    def _run(self, action, ctx):
        """Load the incident (unknown id: empty result)."""
        incident_id = int(action.incident_id or 0)
        detail = self._incidents.get_detail(incident_id)
        return ToolResult(tool=self.name, ...)
'''


def slide_code_oop(prs, img) -> None:
    """Slide 9: OOP in code."""
    s = new_slide(
        prs,
        """
[Speaker B · 6:15-7:05]
Now three pieces of real code. First, object-oriented design.
On the left is Tool, an abstract base class. It defines what every chat tool must have: a name, and a method called _run.
It also holds shared code. The run method validates the arguments, then calls _run.
On the right is one subclass, IncidentLookupTool. It only implements its own _run, and it inherits the validation. That is inheritance.
It keeps its data in a private field. That is encapsulation.
The chat agent calls run on any of the ten tools without knowing which one it is. That is polymorphism.
To add a tool, we add one class. Nothing else changes.
""",
    )
    chrome(s, img, 2, "03 · Code", "Object-oriented design", 9)
    w = (CW - 0.23) / 2
    h = code_height(15)
    code(s, X0, 1.8, w, h, "src/risk_radar/agent/tools.py  (abridged)", TOOL_BASE)
    code(s, X0 + w + 0.23, 1.8, w, h, "the same file: one of the ten tools  (abridged)", TOOL_CHILD)
    terms = (
        ("Abstraction", "Tool defines the interface."),
        ("Inheritance", "Subclasses inherit run()."),
        ("Encapsulation", "_incidents is private."),
        ("Polymorphism", "The agent calls run() on any tool."),
    )
    y = 1.8 + h + 0.17
    for i, (term, what) in enumerate(terms):
        x = COLS[i]
        box(s, x, y, COL_W, 6.73 - y)
        text(s, x + 0.22, y + 0.1, COL_W - 0.4, 0.28, term, size=13, bold=True, color=TEAL)
        text(s, x + 0.22, y + 0.4, COL_W - 0.4, 0.25, what, size=10.5, color=MUTED)


CLEAN_CODE = """
frame["url"] = _strip(frame["url"])
no_url = frame["url"].isna()
quality.add(table, "missing_url",
            int(no_url.sum()), "dropped")
frame = frame[~no_url]

frame["title"] = frame["title"].fillna(frame["url"])
"""

COUNT_CODE = """
_check_years(year_from, year_to)
frame = (
    df.assign(period=period.to_numpy())
    .groupby(["period", "risk_domain", "label_source"],
             as_index=False)
    .size()
    .rename(columns={"size": "count"})
)
"""


def slide_code_pandas(prs, img) -> None:
    """Slide 10: pandas in code."""
    s = new_slide(
        prs,
        """
[Speaker B · 7:05-7:55]
Second, data processing with pandas.
On the left is cleaning. We trim the URL column, find the rows with no URL, count them, and drop them. That count is the 812 from the data pipeline slide.
If only the title is missing, we keep the row and fill the title from the URL.
On the right is counting. First we check the input. If the start year is after the end year, we raise an error.
Then groupby puts rows with the same year and risk type together, and size counts each group.
The small tables show it: five incidents in, four counts out. Each count is one bar segment on the chart.
""",
    )
    chrome(s, img, 2, "03 · Code", "Data processing with pandas", 10)
    w = (CW - 0.23) / 2
    rx = X0 + w + 0.23
    h = code_height(8)
    label(s, X0, 1.72, w, "1   Clean")
    label(s, rx, 1.72, w, "2   Count")
    code(s, X0, 2.02, w, h, "src/risk_radar/ingestion/cleaning.py  (abridged)", CLEAN_CODE)
    code(
        s, rx, 2.02, w, h, "src/risk_radar/analytics/incident_analytics.py  (abridged)", COUNT_CODE
    )

    y = 2.02 + h + 0.17
    notes = (
        "Trim spaces. Blank cells become missing values.",
        "Count the rows with no URL: 812 in this run.",
        "Drop those rows. A missing title is filled from the URL.",
    )
    for i, note in enumerate(notes):
        dot(s, X0, y + i * 0.37, 0.28, label=str(i + 1), size=10)
        text(s, X0 + 0.43, y + i * 0.37, w - 0.5, 0.28, note, size=12, anchor="m")
    ey = y + 1.13
    box(s, X0, ey, w, 6.73 - ey, fill=AMBER_PALE, line=None, radius=0.12)
    text(
        s,
        X0 + 0.25,
        ey + 0.09,
        w - 0.5,
        0.26,
        "Invalid input raises a clear error",
        size=12,
        bold=True,
        color=AMBER,
    )
    errors = (
        "DataQualityError: reports.csv is missing required columns",
        "InputValidationError: year_from must be <= year_to",
    )
    for i, line in enumerate(errors):
        text(
            s,
            X0 + 0.25,
            ey + 0.4 + i * 0.19,
            w - 0.5,
            0.19,
            line,
            size=9.5,
            font=MONO,
            color=INK,
            line=1.0,
            anchor="m",
            wrap=False,
        )

    before = (
        ("Incident", "Year", "Risk type"),
        ("#101", "2024", "Misuse"),
        ("#102", "2024", "Misuse"),
        ("#103", "2024", "Privacy"),
        ("#104", "2025", "Misuse"),
        ("#105", "2025", "Privacy"),
    )
    after = (
        ("Year", "Risk type", "Count"),
        ("2024", "Misuse", "2"),
        ("2024", "Privacy", "1"),
        ("2025", "Misuse", "1"),
        ("2025", "Privacy", "1"),
    )
    table(s, rx, y, (0.95, 0.75, 1.15), before, row_h=0.275)
    table(s, X1 - 2.55, y, (0.75, 1.05, 0.75), after, row_h=0.275, bold_last=True)
    arrow(s, rx + 2.93, y + 0.83, X1 - 2.63, y + 0.83, color=TEAL, lw=2.0)
    text(
        s,
        rx,
        y + 1.74,
        w,
        0.28,
        "Rows are grouped by year and risk type. Each count is one bar segment.",
        size=11.5,
        color=MUTED,
    )


TEST_CODE = """
def test_yearly_trend_counts(analytics):          # normal
    result = analytics.trend(granularity="year")
    assert result.total == 5

def test_empty_inputs(incidents, entities):       # edge
    a = IncidentAnalytics(incidents.iloc[0:0], ...)
    assert a.trend(granularity="month").frame.empty

@pytest.mark.parametrize("call", [                # invalid
    lambda a: a.trend(granularity="week"),
    lambda a: a.top_organizations(n=0),
    lambda a: a.trend(granularity="year", year_from=2025, year_to=2024),
])
def test_validation_errors(analytics, call):
    with pytest.raises(InputValidationError):
        call(analytics)
"""


def slide_quality(prs, img) -> None:
    """Slide 11: tests and quality gates."""
    s = new_slide(
        prs,
        """
[Speaker B · 7:55-8:50]
Third, testing and code quality. Every change passes four checks.
One, tests. We have 1,076 pytest tests. All of them pass, and together they cover 97% of the lines of code. Here are three, for the pandas class you just saw.
A normal case: five incidents give a total of five.
An edge case: empty tables give an empty result, not an exception.
Invalid input: an unsupported time unit, zero companies, or a start year after the end year must each raise an error.
Two, documentation. All 1,692 classes and functions have a docstring.
Three, ruff checks the style and catches common bugs.
Four, GitHub Actions runs all of this on every push. If anything fails, the version is not released.
""",
    )
    chrome(s, img, 2, "03 · Code", "Testing and code quality", 11)
    w = 7.05
    h = code_height(16)
    code(s, X0, 1.8, w, h, "tests/unit/analytics/test_incident_analytics.py  (abridged)", TEST_CODE)
    kinds = (
        ("Normal", "known input, expected result"),
        ("Edge", "empty tables, empty result"),
        ("Invalid", "invalid input raises an error"),
    )
    y = 1.8 + h + 0.17
    kw = (w - 2 * 0.15) / 3
    for i, (kind, what) in enumerate(kinds):
        x = X0 + i * (kw + 0.15)
        box(s, x, y, kw, 6.73 - y)
        text(s, x + 0.18, y + 0.04, kw - 0.3, 0.24, kind, size=12, bold=True, color=TEAL)
        text(s, x + 0.18, y + 0.27, kw - 0.3, 0.2, what, size=10, color=MUTED)

    gx, gw = X0 + w + 0.25, CW - w - 0.25
    gates = (
        (
            "1,076",
            "pytest tests",
            "All pass, 97% of code lines covered. Normal, edge and invalid cases.",
        ),
        ("0", "missing docstrings", "All 1,692 classes and functions are documented."),
        ("ruff", "linting and formatting", "One code style. Common bugs are caught early."),
        (
            "CI",
            "continuous integration",
            "GitHub Actions runs every check on each push. A failure blocks the release.",
        ),
    )
    gh, gap = 1.13, 0.137
    for i, (big, head, what) in enumerate(gates):
        gy = 1.8 + i * (gh + gap)
        box(s, gx, gy, gw, gh)
        text(
            s,
            gx + 0.1,
            gy,
            1.5,
            gh,
            big,
            size=25,
            bold=True,
            color=TEAL,
            align="c",
            anchor="m",
            font=MONO if big in ("ruff", "CI") else "Host Grotesk",
        )
        text(s, gx + 1.62, gy + 0.17, gw - 1.8, 0.3, head, size=13.5, bold=True)
        text(s, gx + 1.62, gy + 0.5, gw - 1.8, 0.55, what, size=10.5, color=MUTED, line=1.12)


def slide_demo(prs, img) -> None:
    """Slide 13: live demo, four steps on the dark stage."""
    s = new_slide(
        prs,
        f"""
[Speakers A + B · 9:40-14:00 · LIVE DEMO; with the charts slide this is the 5-minute demo block]
Before the talk: open https://{URL} in a second tab.

1 Describe (A, 0:40): type one paragraph about an AI product, or click one of the examples under the box. Press Check risks.
2 Read (A, 1:15): the result page. Top risks: each bar has two parts, our model's probability and the share of similar incidents. The similar incidents and the summary are RAG. Open one similar incident. Scroll to "How the incidents connect" (the graph query) and "From your description to fixes", and hover a dot. Mention Export report.
3 Explore (B, 1:30): use each control once.
   - Trends, incidents per year: change the year range, click a risk-type chip.
   - Trends, year x risk type heatmap: switch "Include model guesses" on.
   - Say: the Trends charts are SQL rows aggregated with pandas groupby, the code from slide 10.
   - AI labs: the world map (switch the measure), then what the labs disclosed (click one company).
4 Ask (B, 0:45): back on the result, click "Ask about this", then "What should I fix first?". Point at the cited incidents: the answer may cite only what retrieval returned.

If the network fails: go back one slide and talk through the six charts.
""",
    )
    chrome(s, img, 3, "04 · Demo", "Live demo", 13, dark=True)
    steps = (
        ("demo_describe", "Describe", "Enter one paragraph and run the risk check"),
        ("demo_read", "Read", "Risk scores, similar incidents, fixes"),
        ("demo_explore", "Explore", "Trends and AI labs: charts with filters"),
        ("demo_ask", "Ask", "Follow-up questions, answered with citations"),
    )
    py, ph = 1.95, 1.59
    for i, (key, name, what) in enumerate(steps):
        x = COLS[i]
        pic(s, img[key], x, py, COL_W, ph, radius=0, line=DARK_LINE)
        if i:
            arrow(s, x - COL_GAP + 0.05, py + ph / 2, x - 0.05, py + ph / 2, color=TEAL_SOFT)
        dot(s, x, py + ph + 0.22, 0.5, fill=MINT, label=str(i + 1), color=DARK, size=14)
        text(
            s,
            x + 0.66,
            py + ph + 0.22,
            COL_W - 0.66,
            0.5,
            name,
            size=20,
            bold=True,
            color=WHITE,
            anchor="m",
        )
        text(s, x, py + ph + 0.87, COL_W, 0.7, what, size=13.5, color=ON_DARK_MUTED, line=1.15)

    by, bh = 5.6, 0.95
    box(s, X0, by, CW, bh, fill=DARK_2, line=DARK_LINE, radius=0.14)
    url_w = len(URL) * 17 * 0.6 / 72
    ux = X0 + (CW - 0.57 - url_w) / 2
    pic(s, img["globe"], ux, by + (bh - 0.4) / 2, 0.4, 0.4, radius=0)
    text(
        s,
        ux + 0.57,
        by,
        url_w + 0.4,
        bh,
        URL,
        size=17,
        bold=True,
        color=WHITE,
        font=MONO,
        anchor="m",
        wrap=False,
    )


def slide_charts(prs, img) -> None:
    """Slide 12: the six charts, what each one shows and how to control it."""
    s = new_slide(
        prs,
        """
[Speaker A · 8:50-9:40]
Before the demo, here are the six charts you are about to see.
Incidents per year: how many incidents became public each year. The colors are the seven risk types. You pick the years and the risk types.
Year by risk type: the same counts as a heatmap. Darker means more. Misuse rises sharply after 2023.
How incidents connect: your product in the middle, linked to its closest past incidents and their companies. This one comes from the graph.
From description to fixes: a flow from your text, to risk types, to fixes. A wider band means a higher score.
How people use AI: a world map of AI use by country, with four measures.
What AI companies disclosed: problems the companies reported themselves, by date, one lane per company.
Every chart has a control: a filter, a switch, a hover or a click.
Now the live site.
""",
    )
    chrome(s, img, 3, "04 · Demo", "Visualizations", 12)
    dark, light = "08151E", WHITE
    charts = (
        (
            "chart_years",
            dark,
            (0, 0.2, 0, 0),
            "Incidents per year",
            "Bars",
            "Incidents that became public each year. Colors show the risk type.",
            "pick the years and risk types",
        ),
        (
            "chart_heatmap",
            light,
            (0, 0, 0, 0),
            "Year × risk type",
            "Heatmap",
            "Which risk grew in which year. Darker means more incidents.",
            "turn model guesses on or off",
        ),
        (
            "chart_graph",
            dark,
            (0, 0, 0.012, 0),
            "How incidents connect",
            "Network",
            "Your product in the middle, linked to its closest past incidents and their companies.",
            "hover a dot to light up its links",
        ),
        (
            "chart_flow",
            dark,
            (0, 0, 0.016, 0),
            "From description to fixes",
            "Flow",
            "From your product to its risk types to fixes. A wider band means a higher risk score.",
            "click a risk type or a fix to open it",
        ),
        (
            "chart_map",
            dark,
            (0, 0, 0, 0),
            "How people use AI",
            "Map",
            "AI use by country. Brighter dots mean more use.",
            "switch the measure, search a country",
        ),
        (
            "chart_disclosed",
            dark,
            (0, 0, 0, 0),
            "What AI companies disclosed",
            "Timeline",
            "Problems that AI companies reported themselves, by date. One lane per company.",
            "filter by company and risk type",
        ),
    )
    cw, ch, pad = (CW - 0.6) / 3, 1.4, 0.06
    for i, (key, bg, trim, name, kind, what, control) in enumerate(charts):
        x = X0 + (i % 3) * (cw + 0.3)
        y = 1.78 + (i // 3) * 2.62
        box(s, x, y, cw, ch, fill=bg, line=BORDER, radius=0.1)
        pic_fit(s, img[key], x + pad, y + pad, cw - 2 * pad, ch - 2 * pad, trim=trim)
        text(s, x, y + ch + 0.08, cw - 0.9, 0.28, name, size=13.5, bold=True)
        text(
            s,
            x + cw - 0.9,
            y + ch + 0.12,
            0.9,
            0.22,
            kind.upper(),
            size=8.5,
            color=FAINT,
            font=MONO,
            align="r",
            spc=100,
        )
        text(s, x, y + ch + 0.38, cw, 0.4, what, size=10.5, color=MUTED, line=1.15)
        pic(s, img["cursor"], x, y + ch + 0.88, 0.18, 0.18, radius=0)
        text(s, x + 0.26, y + ch + 0.85, cw - 0.26, 0.24, control, size=10.5, color=TEAL)


def slide_limits(prs, img) -> None:
    """Slide 14: limitations and next steps."""
    s = new_slide(
        prs,
        """
[Speaker B · 14:00-15:00]
Three limitations.
First, each date is when the incident became public, not when it happened. So the trend partly reflects media coverage, not only real growth.
Second, over 95% of the reports are in English, so harm reported in other languages is under-counted.
Third, this is not a safety guarantee. If we find no similar incident, that does not mean the product is safe.
The next steps follow from that: add sources in other languages, send the model's low-confidence labels to human review, and let users save a check and get an alert when a new similar incident appears.
""",
    )
    chrome(s, img, 4, "05 · Next", "Limitations and next steps", 14)
    w = (CW - 0.3) / 2
    columns = (
        (
            X0,
            "Limitations",
            AMBER,
            AMBER_PALE,
            "!",
            (
                (
                    "Dates are publication dates",
                    "The trend partly reflects media coverage, not only real growth.",
                ),
                (
                    "Over 95% of reports are in English",
                    "Harm reported in other languages is under-counted.",
                ),
                ("Not a safety guarantee", "No similar incident found does not mean no risk."),
            ),
        ),
        (
            X0 + w + 0.3,
            "Next steps",
            TEAL,
            TEAL_PALE,
            "→",
            (
                (
                    "Add sources in other languages",
                    "Translate and load non-English incident reports.",
                ),
                (
                    "Human review of uncertain labels",
                    "Send the model's low-confidence labels to reviewers.",
                ),
                ("Saved checks with alerts", "Notify users when a new similar incident appears."),
            ),
        ),
    )
    for x, name, color, pale, mark, items in columns:
        label(s, x, 1.8, w, name, color=color)
        for i, (head, what) in enumerate(items):
            y = 2.17 + i * 1.55
            box(s, x, y, w, 1.4)
            dot(s, x + 0.3, y + 0.42, 0.56, fill=pale, label=mark, color=color, size=18)
            text(s, x + 1.12, y + 0.3, w - 1.35, 0.35, head, size=16.5, bold=True)
            text(s, x + 1.12, y + 0.72, w - 1.35, 0.55, what, size=12.5, color=MUTED, line=1.15)


def slide_thanks(prs, img) -> None:
    """Slide 15: thank you and Q&A."""
    s = new_slide(
        prs,
        """
[Both · Q&A, 5 minutes]
Thank you. We are happy to take questions. The QR code opens the live site, and the code is on GitHub.

Six backup slides follow this one. Jump to the one that fits the question.

Likely questions, short answers:
- How is a score calculated? Does the LLM score? -> backup B1. 85% of each score comes from our trained model, 15% from the most similar real incidents. We picked that mix by testing every mix from 0 to 100% on held-out incidents. The LLM only writes the summary, and it can cite only the incidents we retrieved.
- How does semantic search work? What is the retrieval step of RAG? -> backup B2. A model converts each text to a vector of 384 numbers. Texts about the same thing get close vectors. We keep the 10 closest incidents.
- How accurate is the model? -> backup B3. Macro-F1 is 0.64 across 7 unbalanced risk types, and accuracy is 76%. Random guessing would get a macro-F1 of about 0.14. These numbers measure agreement with the MIT AI Incident Tracker's labels, which come from an LLM pipeline, not from human reviewers. The model is strong on common types (misuse 0.87) and weak on rare ones (social harm 0.31, only 24 examples). That is why the score also uses the similar incidents, and why the app shows the top three risks: on held-out incidents the true type is among the top three 95% of the time.
- How does the chat work? Which tools use SQL, vector search or the graph? -> backup B4. The LLM picks tools, the tools run, and the answer may cite only what they found.
- What does GraphRAG add over RAG? RAG finds incidents with similar text. The graph finds incidents that share a company, a risk subtype or a harmed party, even when the text is different.
- How do you know the pipeline is idempotent? Each step stores a fingerprint of its input and skips input it has already processed. Tests run a step twice and check that the second run writes nothing.
- How does the app handle errors and failed services? Bad input returns a clear error message. Every external call has a timeout and retries. If the graph is down, the page still loads without the graph part and shows a warning. If the LLM is down, a template writes the summary and the page says so.
- Where does the data come from, and where is it stored? -> backup B5. The AI Incident Database and the MIT AI Risk Repository, plus other public datasets. MySQL holds the records, Qdrant searches by meaning, Neo4j holds the links.
- How is it deployed? -> backup B6. Every push to GitHub runs the linter and the tests, then updates the server on AWS. If the health check fails, the server rolls back automatically.
- What did AI tools do? We used one tool, Claude Code, and it wrote most of the code. We set the goal and the rules, and we checked its output with tests, the linter, separate code reviews and our own pass through the live site. Details are in the report.
""",
    )
    set_background(s, img["bg_dark"])
    text(
        s,
        0.8,
        1.33,
        5.0,
        0.3,
        "THANK YOU",
        size=11.5,
        color=TEAL_SOFT,
        bold=True,
        font=MONO,
        spc=150,
    )
    text(s, 0.8, 2.0, 7.0, 1.2, "Questions?", size=66, color=WHITE, bold=True, anchor="m")
    for i, (what, link) in enumerate((("Live site", URL), ("Code", REPO_URL))):
        y = 3.75 + i * 0.85
        text(s, 0.8, y, 2.0, 0.25, what.upper(), size=9.5, color=ON_DARK_MUTED, font=MONO, spc=120)
        text(s, 0.8, y + 0.27, 6.5, 0.35, link, size=17, color=MINT, font=MONO, bold=True)
    box(s, 9.35, 2.05, 2.9, 3.35, fill=WHITE, line=None, radius=0.16)
    pic(s, img["qr"], 9.6, 2.3, 2.4, 2.4, radius=0)
    text(s, 9.35, 4.85, 2.9, 0.3, "Open the live site", size=13, bold=True, align="c")
    text(
        s,
        0.8,
        6.75,
        11.7,
        0.3,
        "Data: AI Incident Database (CC BY-SA 4.0) · MIT AI Risk Repository (CC BY 4.0) · "
        "more sources listed on the site",
        size=9.5,
        color=ON_DARK_MUTED,
    )


# --------------------------------------------------------------------------- backup slides


def backup_chrome(slide, img, k: int, title: str) -> None:
    """Draw the frame of backup slide k: no progress steps, numbered B1 to Bn."""
    chrome(slide, img, None, f"Backup · B{k}", title, f"B{k} / B{BACKUPS}")


def side_note(slide, x, y, w, h, head: str, body: str) -> None:
    """Draw a pale card with a teal heading and one short paragraph."""
    box(slide, x, y, w, h, fill=TEAL_PALE, line=None, radius=0.14)
    text(slide, x + 0.3, y + 0.2, w - 0.6, 0.3, head, size=14, bold=True, color=TEAL)
    text(slide, x + 0.3, y + 0.58, w - 0.6, h - 0.7, body, size=13, line=1.2)


# Macro-F1 of four mixes of model and similar incidents on 25 held-out folds, production
# neighbour pool. Source: tools/evaluate_risk_model.py (design/M10-EVAL-RESULTS.md).
MIX_MODEL, MIX_SIMILAR, MIX_EVEN, MIX_SHIPPED = "0.632", "0.526", "0.599", "0.631"
# Of 25 held-out folds, the number where the served model beat the word-only logistic regression.
WC_WINS = "25"


def backup_score(prs, img) -> None:
    """Backup 1: how a risk score is made."""
    s = new_slide(
        prs,
        """
[Backup B1 · for: "How is the score calculated?" or "Does the LLM decide the score?"]
Each of the 7 risk types gets its own score, from 0 to 100.
85% is our trained model's probability: how likely it is that the text belongs to that risk type.
15% comes from the retrieved incidents: the risk types of the 10 closest incidents, where closer ones count more.
25 or more is High. 12 or more is Elevated.
The LLM never assigns a score. So the same input always gives the same score, and every score traces back to real incidents.
Why 85 and 15: we tested every mix from 0 to 100% in steps of 5, on incidents the model had not seen, over 25 train and test splits. Macro-F1 measures how often the top score names the right risk type, counting all seven types equally. The similar incidents alone get MIX_SIMILAR, and an even mix gets MIX_EVEN. From 85% model upward the result stays flat at about MIX_SHIPPED, the same as the model alone. So we took 85, the lowest value on the flat part. With it the right type is among the top three scores 95% of the time. We started with an even mix and changed it after this test.
The similar incidents stay in the score, and on the page, because they are the evidence the user can open and read.
""".replace("MIX_SIMILAR", MIX_SIMILAR)
        .replace("MIX_EVEN", MIX_EVEN)
        .replace("MIX_SHIPPED", MIX_SHIPPED),
    )
    backup_chrome(s, img, 1, "Risk score calculation")
    box(s, X0, 1.8, CW, 1.45, fill=TEAL_PALE, line=None, radius=0.14)
    text(
        s,
        X0,
        1.8,
        CW,
        1.45,
        P(
            R("score  =  "),
            R("85% × trained model", color=TEAL),
            R("  +  "),
            R("15% × similar incidents", color=TEAL),
        ),
        size=30,
        bold=True,
        align="c",
        anchor="m",
    )
    hw = (CW - 0.25) / 2
    halves = (
        (
            "Trained model",
            "Our trained model reads the text and gives each of the 7 risk types a probability.",
        ),
        (
            "Similar incidents",
            "The risk types of the 10 closest real incidents. Closer incidents count more.",
        ),
    )
    for i, (head, what) in enumerate(halves):
        x = X0 + i * (hw + 0.25)
        box(s, x, 3.45, hw, 1.65)
        dot(s, x + 0.3, 3.72, 0.56, label=("85", "15")[i], size=15)
        text(s, x + 1.1, 3.67, hw - 1.35, 0.35, head, size=17, bold=True)
        text(s, x + 1.1, 4.1, hw - 1.35, 0.85, what, size=13, color=MUTED, line=1.2)

    box(s, X0, 5.3, hw, 1.43)
    label(s, X0 + 0.3, 5.47, hw - 0.6, "Levels · score from 0 to 100")
    levels = (("High", "25 or more"), ("Elevated", "12 or more"), ("Low", "under 12"))
    lw_ = (hw - 0.6 - 2 * 0.12) / 3
    for i, (name, rule) in enumerate(levels):
        x = X0 + 0.3 + i * (lw_ + 0.12)
        box(s, x, 5.83, lw_, 0.7, fill=PAPER)
        text(s, x, 5.89, lw_, 0.28, name, size=13, bold=True, align="c")
        text(s, x, 6.18, lw_, 0.25, rule, size=11, color=MUTED, align="c")
    # Source: tools/evaluate_risk_model.py, 25 folds (design/M10-EVAL-RESULTS.md).
    mx = X0 + hw + 0.25
    box(s, mx, 5.3, hw, 1.43)
    label(s, mx + 0.3, 5.47, hw - 0.6, "Mixes tested on held-out incidents · macro-F1")
    mixes = (
        ("Model only", MIX_MODEL),
        ("Similar only", MIX_SIMILAR),
        ("50 + 50", MIX_EVEN),
        ("85 + 15", MIX_SHIPPED),
    )
    mw = (hw - 0.6 - 3 * 0.12) / 4
    for i, (name, score) in enumerate(mixes):
        x = mx + 0.3 + i * (mw + 0.12)
        best = i == len(mixes) - 1
        box(s, x, 5.83, mw, 0.7, fill=TEAL_PALE if best else PAPER, line=None if best else BORDER)
        text(s, x, 5.89, mw, 0.28, name, size=12, bold=True, align="c")
        text(
            s,
            x,
            6.18,
            mw,
            0.25,
            score,
            size=11.5,
            bold=best,
            color=TEAL if best else MUTED,
            font=MONO,
            align="c",
        )


def backup_meaning(prs, img) -> None:
    """Backup 2: how matching by meaning works."""
    s = new_slide(
        prs,
        """
[Backup B2 · for: "How do you find similar incidents?" or "How does the retrieval step of RAG work?"]
A text-to-vector model converts the description to a vector of 384 numbers. The vector captures what the text is about.
Every incident already has its own vector, stored in Qdrant.
We keep the 10 incidents whose vectors are closest.
Two texts about the same thing get close vectors, even when they share no words. A keyword search would miss those.
""",
    )
    backup_chrome(s, img, 2, "Semantic search")
    step_cards(
        s,
        (
            ("Convert", "A text-to-vector model converts the description to 384 numbers.", None),
            (
                "Compare",
                "All 1,832 incidents already have their own vectors, stored in Qdrant.",
                None,
            ),
            ("Keep 10", "The 10 incidents with the closest vectors go into the report.", None),
        ),
        1.8,
        2.45,
        size=13,
    )
    lw_ = 7.35
    box(s, X0, 4.5, lw_, 2.23)
    label(s, X0 + 0.3, 4.7, lw_ - 0.6, "Keyword search vs. semantic search")
    rows = (
        ("Keyword search", "finds “car” only when the text says “car”"),
        ("Semantic search", "also finds “vehicle” and “automobile”"),
    )
    for i, (name, what) in enumerate(rows):
        y = 5.2 + i * 0.68
        if i:
            hline(s, X0 + 0.3, y - 0.12, lw_ - 0.6)
        text(s, X0 + 0.3, y, 2.1, 0.4, name, size=14, bold=True, anchor="m")
        text(s, X0 + 2.5, y, lw_ - 2.8, 0.4, what, size=13, color=MUTED, anchor="m")
    side_note(
        s,
        X0 + lw_ + 0.2,
        4.5,
        CW - lw_ - 0.2,
        2.23,
        "Close vectors, similar meaning",
        "Two texts about the same thing get close vectors, even when they share no words.",
    )


def backup_model(prs, img) -> None:
    """Backup 3: how the risk-type model was chosen and how good it is."""
    s = new_slide(
        prs,
        """
[Backup B3 · for: "How accurate is the model?", "How did you validate it?" or "How would you improve it?"]
Short answer: macro-F1 is 0.64 across seven unbalanced risk types, and accuracy is 76%. Random guessing would get a macro-F1 of about 0.14. The model is strong on common types, like misuse at 0.87, and weak on rare ones, like social harm at 0.31, which has only 24 labeled examples. That is why the app shows the top three risks and the real similar incidents next to the scores.
Method: the model is trained on 1,496 incidents labeled by the MIT AI Incident Tracker, an LLM pipeline, not human reviewers. Our model only sees the title and description; the tracker read every news report. Validation is 5-fold stratified cross-validation. TF-IDF is refit inside each split, so no test text leaks into training. We compared four models and ranked them by macro-F1 on purpose, because accuracy hides the rare types: always guessing "misuse" already gets 38% accuracy but only 0.08 macro-F1.
Left chart: one bar per model, longer is better. The ± is the spread over the five splits, 0.03 to 0.06; on the slide it is the thin line at the end of each bar. The two grey bars are blind guesses with no model. The three models that only count words are within one spread of each other, so they are close to tied. The fourth uses the same logistic regression but also counts character patterns, pieces of words three to five letters long. That catches word variants, like "deepfake" and "deepfakes", that word counts treat as unrelated. It scores 0.64. To be sure the gain is real, we repeated the comparison on 25 splits: it beat the word-only model in WC_WINS of 25, by 0.03 on average. That is the model we serve.
Right chart, F1 by risk type: F1 is the balance of precision and recall for one type, and macro-F1 is the average of the seven. Highest is misuse, 0.87 with 566 examples; lowest is social harm, 0.31 with only 24. The two orange bars are the rare types. The weak spots come from too little data, not from a bug.
The mistakes make sense: misinformation and misuse are confused most, because a deepfake scam is both, but each incident has only one label.
What else we tried on the 25 splits: training on the 384-number vectors from semantic search instead of word counts scored lower, 0.58. Adding those vectors to the word counts scored 0.62, still below word counts plus character patterns. Tuning the mix of model and similar incidents also helped: 85/15 beats the old 50/50 by about 0.03 (backup B1).
How to improve: more labels for the rare types (our next step, human review of uncertain labels), and a human-checked sample to measure how noisy the tracker's labels are.
If they dig deeper: open the Model page on the live site. It shows these numbers, the confusion matrix and precision and recall per risk type.
""".replace("WC_WINS", WC_WINS),
    )
    backup_chrome(s, img, 3, "Risk-type model")
    # Source: GET /api/v1/models/active (v0.3.34): fold means, macro-F1 spread over the five
    # splits, no-model baselines, and F1 per risk type with its number of training incidents.
    models = (
        ("Words + characters", "logistic regression", 0.640, 0.031, "76%", "best"),
        ("Words only", "logistic regression", 0.609, 0.041, "74%", "model"),
        ("Words only", "linear SVM", 0.584, 0.057, "75%", "model"),
        ("Words only", "naive Bayes", 0.565, 0.060, "74%", "model"),
        ("Random guess", "no model", 0.143, 0.0, "24%", "baseline"),
        ("Always guess “misuse”", "no model", 0.078, 0.0, "38%", "baseline"),
    )
    types = (
        ("Misuse", 0.87, "566"),
        ("Safety and failures", 0.77, "313"),
        ("Bias and toxicity", 0.71, "243"),
        ("Privacy and security", 0.68, "112"),
        ("Misinformation", 0.67, "196"),
        ("Human-AI interaction", 0.49, "42"),
        ("Social harm", 0.31, "24"),
    )
    top, ph, lw_ = 1.8, 4.0, 7.0
    head_y, row_y = top + 0.62, top + 0.92

    # Left: one bar per model, macro-F1 from 0 to 0.7, with the spread as a whisker.
    box(s, X0, top, lw_, ph)
    label(s, X0 + 0.3, top + 0.2, lw_ - 0.6, "Four models and two blind guesses · macro-F1")
    nx, right = X0 + 0.3, X0 + lw_ - 0.3
    bx, scale_w, f1_max, rh = nx + 2.15, 2.05, 0.7, 0.44
    grid_h = len(models) * rh + 0.1
    for head, x, w, align in (
        ("Model", nx, 2.0, "l"),
        ("Macro-F1 ± spread over 5 splits", bx, 3.3, "l"),
        ("Accuracy", right - 0.9, 0.9, "r"),
    ):
        text(
            s,
            x,
            head_y,
            w,
            0.2,
            head.upper(),
            size=8.5,
            color=MUTED,
            font=MONO,
            spc=100,
            align=align,
        )
    for tick in (0.0, 0.2, 0.4, 0.6):
        tx = bx + tick / f1_max * scale_w
        box(s, tx, row_y, 0.008, grid_h, fill=BORDER, line=None, radius=0)
        text(
            s,
            tx - 0.3,
            row_y + grid_h + 0.02,
            0.6,
            0.18,
            f"{tick:g}",
            size=8.5,
            color=FAINT,
            font=MONO,
            align="c",
        )
    y = row_y
    for i, (name, kind_note, f1, spread, acc, kind) in enumerate(models):
        if i == 4:
            y += 0.1
        best, blind = kind == "best", kind == "baseline"
        if best:
            box(s, nx - 0.12, y + 0.02, right - nx + 0.24, rh - 0.04, fill=TEAL_PALE, line=None)
            pill(s, nx + 1.22, y + 0.235, 0.62, 0.17, "served", fill=WHITE, size=7.5)
        ink = MUTED if blind else INK
        text(s, nx, y + 0.045, 2.1, 0.22, name, size=12, bold=best, color=ink)
        text(s, nx, y + 0.245, 1.2, 0.16, kind_note, size=8.5, color=FAINT)
        end = f1 / f1_max * scale_w
        bar = TEAL if best else (BORDER if blind else TEAL_SOFT)
        box(s, bx, y + 0.135, end, 0.18, fill=bar, line=None, radius=0.04)
        if spread:
            half = spread / f1_max * scale_w
            hline(s, bx + end - half, y + 0.225, 2 * half, color=INK, lw=1.25)
            for cap in (bx + end - half, bx + end + half):
                box(s, cap - 0.006, y + 0.175, 0.012, 0.1, fill=INK, line=None, radius=0)
        value = f"{f1:.3f} ± {spread:.3f}" if spread else f"{f1:.3f}"
        if blind:  # keep the grid line from running through the number
            box(s, bx + end + 0.06, y + 0.12, 0.56, 0.2, fill=WHITE, line=None, radius=0)
        text(
            s,
            bx + end + (spread / f1_max * scale_w if spread else 0) + 0.1,
            y + 0.115,
            1.3,
            0.22,
            value,
            size=10.5,
            bold=best,
            color=TEAL if best else ink,
            font=MONO,
        )
        text(
            s,
            right - 0.9,
            y + 0.115,
            0.9,
            0.22,
            acc,
            size=10.5,
            bold=best,
            color=ink,
            font=MONO,
            align="r",
        )
        y += rh

    # Right: F1 of the served model per risk type; the two rare types stand out.
    gx, gw = X0 + lw_ + 0.25, CW - lw_ - 0.25
    box(s, gx, top, gw, ph)
    label(s, gx + 0.3, top + 0.2, gw - 0.6, "The served model, by risk type · F1")
    tnx, tright = gx + 0.3, gx + gw - 0.3
    tbx, tscale, trh = tnx + 1.72, 1.45, 0.385
    for head, x, w, align in (
        ("Risk type", tnx, 1.6, "l"),
        ("F1", tbx, 0.6, "l"),
        ("Examples", tright - 0.9, 0.9, "r"),
    ):
        text(
            s,
            x,
            head_y,
            w,
            0.2,
            head.upper(),
            size=8.5,
            color=MUTED,
            font=MONO,
            spc=100,
            align=align,
        )
    for i, (name, f1, examples) in enumerate(types):
        ty = row_y + i * trh
        weak = f1 < 0.6
        text(s, tnx, ty + 0.07, 1.7, 0.22, name, size=11.5, color=INK)
        box(s, tbx, ty + 0.1, tscale, 0.16, fill=PAPER, line=None, radius=0.04)
        box(
            s,
            tbx,
            ty + 0.1,
            f1 * tscale,
            0.16,
            fill=AMBER if weak else TEAL,
            line=None,
            radius=0.04,
        )
        text(
            s,
            tbx + tscale + 0.1,
            ty + 0.07,
            0.5,
            0.22,
            f"{f1:.2f}",
            size=10.5,
            bold=True,
            color=AMBER if weak else INK,
            font=MONO,
        )
        text(
            s,
            tright - 0.9,
            ty + 0.07,
            0.9,
            0.22,
            examples,
            size=10.5,
            color=AMBER if weak else MUTED,
            font=MONO,
            align="r",
        )
    text(
        s,
        tnx,
        row_y + len(types) * trh + 0.06,
        gw - 0.6,
        0.2,
        "Few examples, low score: the two rare types are the weak spot.",
        size=9.5,
        color=MUTED,
    )

    # Bottom: three facts that frame the two charts.
    facts = (
        ("1,496", "training incidents, labeled by the MIT AI Incident Tracker (an LLM pipeline)"),
        ("0.64", "macro-F1: the average F1 of the 7 risk types. A random guess scores 0.14"),
        ("5×", "cross-validation. Features are rebuilt in each split, so no test text leaks"),
    )
    fy = top + ph + 0.2
    fw, fh = (CW - 2 * 0.25) / 3, 6.73 - fy
    for i, (big, what) in enumerate(facts):
        fx = X0 + i * (fw + 0.25)
        box(s, fx, fy, fw, fh, fill=TEAL_PALE, line=None, radius=0.12)
        text(s, fx + 0.15, fy, 1.15, fh, big, size=21, bold=True, color=TEAL, align="c", anchor="m")
        text(s, fx + 1.35, fy, fw - 1.5, fh, what, size=10.5, color=INK, line=1.15, anchor="m")


def backup_chat(prs, img) -> None:
    """Backup 4: how the chat assistant answers."""
    s = new_slide(
        prs,
        """
[Backup B4 · for: "How does the chat work?", "Can it make things up?" or "Where are SQL, RAG and GraphRAG in the chat?"]
The chat answers in four steps.
Plan: the LLM picks the tools this question needs.
Run: the chosen tools run in parallel. If one fails, the answer still comes back, with a warning.
Merge: the incidents the tools found are merged, duplicates removed, best matches first.
Answer: the LLM writes the answer, and it may cite only those incidents.
There are ten tools, each a subclass of Tool from the code slide. The tag on each tool shows how it retrieves: SQL, vector search, or the graph. So one answer can combine all three.
""",
    )
    backup_chrome(s, img, 4, "Chat agent")
    step_cards(
        s,
        (
            ("Plan", "The LLM picks the tools this question needs.", None),
            ("Run", "The chosen tools run in parallel. A failed tool only adds a warning.", None),
            ("Merge", "Results are merged: duplicates removed, best matches first.", None),
            ("Answer", "The LLM writes the answer and may cite only those incidents.", None),
        ),
        1.8,
        2.3,
        size=13,
    )
    box(s, X0, 4.33, CW, 2.4)
    label(s, X0 + 0.3, 4.52, CW - 0.6, "10 tools, each a subclass of Tool · tag = how it retrieves")
    tools = (
        ("incident_lookup", "one incident by ID", "SQL"),
        ("risk_statistics", "yearly counts", "SQL"),
        ("company_benchmarks", "safety ratings", "SQL"),
        ("related_incidents", "linked incidents", "GRAPH"),
        ("organization_profile", "company record", "GRAPH"),
        ("semantic_search", "similar incidents", "VECTOR"),
        ("mitigation_search", "known fixes", "VECTOR"),
        ("ai_usage", "how people use AI", "VECTOR"),
        ("vendor_disclosures", "disclosures", "VECTOR"),
        ("atlas_techniques", "attack techniques", "VECTOR"),
    )
    tw = (CW - 0.6 - 4 * 0.12) / 5
    for i, (name, what, method) in enumerate(tools):
        x, y = X0 + 0.3 + (i % 5) * (tw + 0.12), 4.92 + (i // 5) * 0.86
        box(s, x, y, tw, 0.74, fill=TEAL_PALE, line=None)
        text(
            s, x + 0.15, y + 0.1, tw - 0.3, 0.26, name, size=10.5, bold=True, font=MONO, color=TEAL
        )
        text(s, x + 0.15, y + 0.4, tw - 0.8, 0.24, what, size=10, color=MUTED)
        text(
            s,
            x + tw - 0.7,
            y + 0.42,
            0.55,
            0.2,
            method,
            size=8,
            bold=True,
            font=MONO,
            color=INK,
            align="r",
        )


def backup_data(prs, img) -> None:
    """Backup 5: data sources and storage."""
    s = new_slide(
        prs,
        """
[Backup B5 · for: "Where does the data come from?" or "Where is it stored?"]
Two main sources. The AI Incident Database provides the incidents and their news reports. The MIT AI Risk Repository provides the 7 risk types and the list of known fixes.
We add other public datasets, such as AI use by country and company disclosures. All 33 datasets are listed on the Sources page, each with its license.
The clean data is stored in three places, one per retrieval method. MySQL holds the main records, for SQL queries. Qdrant is a vector index, for semantic search. Neo4j is a graph that links incidents to companies and risk types.
""",
    )
    backup_chrome(s, img, 5, "Data sources and storage")
    w = (CW - 0.3) / 2
    columns = (
        (
            X0,
            "Sources",
            WHITE,
            BORDER,
            INK,
            MUTED,
            (
                ("AI Incident Database", "1,832 incidents and 7,379 news reports"),
                ("MIT AI Risk Repository", "The 7 risk types and 2,124 known fixes"),
                (
                    "Other public datasets",
                    "AI use by country, company disclosures, safety ratings. "
                    "All 33 datasets are credited on the Sources page.",
                ),
            ),
        ),
        (
            X0 + w + 0.3,
            "Storage",
            DARK,
            None,
            ON_DARK,
            ON_DARK_MUTED,
            (
                ("MySQL · SQL queries", "The main records: incidents, reports, companies, fixes"),
                ("Qdrant · RAG", "A vector index: finds incidents with a similar meaning"),
                ("Neo4j · GraphRAG", "A graph: links incidents to companies and risk types"),
            ),
        ),
    )
    for x, name, fill, line, ink, muted, items in columns:
        label(s, x, 1.8, w, name)
        for i, (head, what) in enumerate(items):
            y = 2.17 + i * 1.55
            box(s, x, y, w, 1.4, fill=fill, line=line)
            text(s, x + 0.35, y + 0.25, w - 0.7, 0.35, head, size=16.5, bold=True, color=ink)
            text(s, x + 0.35, y + 0.68, w - 0.7, 0.6, what, size=12.5, color=muted, line=1.15)


def backup_deploy(prs, img) -> None:
    """Backup 6: how a code change reaches the live site."""
    s = new_slide(
        prs,
        """
[Backup B6 · for: "How is it deployed?" or "What happens when you push code?"]
Releases are automatic.
A push to GitHub runs the linter and all 1,076 tests. Any failure stops the release.
If everything passes, the code is copied to our server on AWS and the new version starts.
Then a health check runs. If it fails, the server rolls back to the previous version automatically.
The web app is hosted by AWS Amplify. The Python backend and the three databases run on one AWS server.
""",
    )
    backup_chrome(s, img, 6, "Deployment")
    step_cards(
        s,
        (
            ("Push", "A commit is pushed to GitHub.", None),
            (
                "Check",
                "GitHub Actions runs the linter and all 1,076 tests. A failure stops the release.",
                None,
            ),
            ("Deploy", "The new code is copied to the server on AWS.", None),
            (
                "Verify",
                "The new version starts and a health check runs. If it fails, the server "
                "rolls back automatically.",
                None,
            ),
        ),
        1.8,
        2.45,
        size=13,
    )
    label(s, X0, 4.55, CW, "Hosting")
    parts = (
        ("Website", "Built and hosted by AWS Amplify"),
        ("Backend", "Our Python app on one AWS server"),
        ("Databases", "MySQL, Qdrant and Neo4j on the same server"),
    )
    pw = (CW - 2 * 0.25) / 3
    for i, (head, what) in enumerate(parts):
        x = X0 + i * (pw + 0.25)
        box(s, x, 4.92, pw, 1.81)
        text(s, x + 0.35, 5.25, pw - 0.7, 0.35, head, size=17, bold=True)
        text(s, x + 0.35, 5.72, pw - 0.7, 0.7, what, size=13, color=MUTED, line=1.2)


MAIN = (
    slide_title,
    slide_problem,
    slide_answer,
    slide_architecture,
    slide_retrieval,
    slide_classes,
    slide_decisions,
    slide_data_flow,
    slide_code_oop,
    slide_code_pandas,
    slide_quality,
    slide_charts,
    slide_demo,
    slide_limits,
    slide_thanks,
)
BACKUP = (backup_score, backup_meaning, backup_model, backup_chat, backup_data, backup_deploy)


def build(out: Path) -> None:
    """Build the main slides, then the backup slides, and save the deck."""
    if (len(MAIN), len(BACKUP)) != (TOTAL, BACKUPS):
        raise RuntimeError(f"expected {TOTAL} + {BACKUPS} slides, got {len(MAIN)} + {len(BACKUP)}")
    prs = Presentation()
    prs.slide_width, prs.slide_height = Emu(12192000), Emu(6858000)
    img = assets()
    for make in (*MAIN, *BACKUP):
        make(prs, img)
    prs.core_properties.title = "AI Risk Radar"
    prs.core_properties.author = "AI Risk Radar team"
    prs.save(out)
    print(f"saved {out} ({out.stat().st_size / 1e6:.1f} MB, {len(prs.slides)} slides)")


if __name__ == "__main__":
    build(Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "AI-Risk-Radar.pptx")
