#!/usr/bin/env python3
"""
final-week 统一跨平台 PDF 构建与双层质量检查程序（仅依赖 Python 3 标准库）。

用法：
  python3 build.py --input src/lecture.md --metadata src/metadata.json --output 复习讲义-科目.pdf

说明：
- 不开放任何 --theme / --font / --margin / --template 等视觉覆盖参数。
- 只读加载本脚本所在目录（templates/）中的 master.tex、header.tex、cover.tex、boxes.lua。
- 编译过程全部在系统临时目录中执行，第一层日志硬性检查通过后渲染 150 DPI 抽样 PNG 供模型做第二层看图检查，
  并以 os.replace() 原子输出最终 PDF。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REQUIRED_TEX_PACKAGES = [
    "ctex.sty",
    "fontspec.sty",
    "xeCJK.sty",
    "unicode-math.sty",
    "mathtools.sty",
    "tcolorbox.sty",
    "booktabs.sty",
    "longtable.sty",
    "colortbl.sty",
    "fvextra.sty",
    "fancyhdr.sty",
    "needspace.sty",
    "enumitem.sty",
    "titletoc.sty",
    "hyperref.sty",
    "geometry.sty",
    "xcolor.sty",
]

ALLOWED_METADATA_KEYS = {"title", "short_title", "subtitle", "date", "modules"}

TEX_ESCAPE_MAP = {
    "\\": r"\textbackslash{}",
    "{": r"\{",
    "}": r"\}",
    "$": r"\$",
    "&": r"\&",
    "#": r"\#",
    "_": r"\_",
    "%": r"\%",
    "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
}


class BuildError(Exception):
    def __init__(self, stage: str, message: str, details: dict | None = None):
        super().__init__(message)
        self.stage = stage
        self.message = message
        self.details = details or {}


def tex_escape(text: str) -> str:
    if any(ord(c) < 32 and c not in ("\t",) for c in text):
        raise BuildError("metadata", "metadata 字段中禁止包含换行或控制字符。")
    return "".join(TEX_ESCAPE_MAP.get(ch, ch) for ch in text.strip())


def find_binary(name: str, optional: bool = False) -> str | None:
    found = shutil.which(name)
    if found:
        return found
    extra_dirs = [
        "/opt/homebrew/bin",
        "/usr/local/bin",
        "/Library/TeX/texbin",
        "/usr/texbin",
    ]
    if platform.system() == "Windows":
        prog = os.environ.get("ProgramFiles", r"C:\Program Files")
        local = os.environ.get("LOCALAPPDATA", "")
        extra_dirs.extend([
            os.path.join(prog, "Pandoc"),
            os.path.join(local, "Pandoc"),
            os.path.join(local, "Programs", "MiKTeX", "miktex", "bin", "x64"),
        ])
        for year in ("2026", "2025", "2024", "2023"):
            extra_dirs.append(rf"C:\texlive\{year}\bin\windows")
    exe_names = [f"{name}.exe", name] if platform.system() == "Windows" else [name]
    for d in extra_dirs:
        for en in exe_names:
            cand = Path(d) / en
            if cand.is_file() and os.access(cand, os.X_OK):
                return str(cand)
    if optional:
        return None
    raise BuildError("toolchain", f"未找到必需的外部工具: {name}")


def verify_toolchain() -> dict[str, str | None]:
    tools = {
        "pandoc": find_binary("pandoc"),
        "xelatex": find_binary("xelatex"),
        "latexmk": find_binary("latexmk", optional=True),
        "pdftoppm": find_binary("pdftoppm"),
        "kpsewhich": find_binary("kpsewhich", optional=True),
        "pdftotext": find_binary("pdftotext", optional=True),
    }
    if tools["kpsewhich"]:
        proc = subprocess.run(
            [tools["kpsewhich"], *REQUIRED_TEX_PACKAGES],
            capture_output=True,
            text=True,
            shell=False,
        )
        found_lines = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]
        found_basenames = {Path(p).name for p in found_lines}
        missing = [pkg for pkg in REQUIRED_TEX_PACKAGES if pkg not in found_basenames]
        if missing:
            raise BuildError("toolchain", f"缺失必需的 TeX 宏包: {', '.join(missing)}")
    return tools


def load_and_escape_metadata(meta_path: Path) -> str:
    if not meta_path.is_file():
        raise BuildError("metadata", f"找不到元数据文件: {meta_path}")
    try:
        raw = json.loads(meta_path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise BuildError("metadata", f"metadata.json 不是合法的 UTF-8 JSON: {exc}") from exc

    if not isinstance(raw, dict):
        raise BuildError("metadata", "metadata.json 顶层必须是 JSON 对象。")

    unknown = set(raw.keys()) - ALLOWED_METADATA_KEYS
    if unknown:
        raise BuildError(
            "metadata",
            f"metadata.json 含有未授权字段: {', '.join(sorted(unknown))}（仅允许 title/short_title/subtitle/date/modules）",
        )

    title = raw.get("title")
    if not isinstance(title, str) or not title.strip():
        raise BuildError("metadata", "metadata.json 必须提供非空字符串字段 'title'。")
    if len(title) > 60:
        raise BuildError("metadata", "'title' 长度不能超过 60 个字符。")

    short_title = raw.get("short_title")
    if short_title is None or (isinstance(short_title, str) and not short_title.strip()):
        short_title = title[:24]
    elif not isinstance(short_title, str):
        raise BuildError("metadata", "'short_title' 必须是字符串。")
    if len(short_title) > 36:
        raise BuildError("metadata", "'short_title' 长度不能超过 36 个字符，以免侵入正文版心。")

    subtitle = raw.get("subtitle", "")
    if subtitle is None:
        subtitle = ""
    if not isinstance(subtitle, str) or len(subtitle) > 80:
        raise BuildError("metadata", "'subtitle' 必须是长度不超过 80 的字符串。")

    date_str = raw.get("date", "")
    if date_str is None:
        date_str = ""
    if not isinstance(date_str, str) or len(date_str) > 40:
        raise BuildError("metadata", "'date' 必须是长度不超过 40 的字符串。")

    modules = raw.get("modules", [])
    if modules is None:
        modules = []
    if not isinstance(modules, list) or not all(isinstance(x, str) and x.strip() for x in modules):
        raise BuildError("metadata", "'modules' 必须是非空字符串组成的数组（或省略）。")
    if len(modules) > 8:
        raise BuildError("metadata", "'modules' 最多列出 8 个核心模块标签。")

    modules_tex = r" \quad $\cdot$ \quad ".join(tex_escape(m) for m in modules)
    lines = [
        f"\\newcommand{{\\FWTitle}}{{{tex_escape(title)}}}",
        f"\\newcommand{{\\FWShortTitle}}{{{tex_escape(short_title)}}}",
        f"\\newcommand{{\\FWSubtitle}}{{{tex_escape(subtitle)}}}",
        f"\\newcommand{{\\FWDate}}{{{tex_escape(date_str)}}}",
        f"\\newcommand{{\\FWModules}}{{{modules_tex}}}",
        "",
    ]
    return "\n".join(lines)


def build_font_candidates() -> dict[str, list[tuple[str, str]]]:
    """
    返回六个字体角色的候选列表：每项为 (可读名称, LaTeX 配置语句片段)。
    最终会组合并通过真实 XeLaTeX 微型文档编译测试。
    """
    sys_name = platform.system()

    fandol_main = (
        "FandolSong-Regular.otf",
        r"\setCJKmainfont{FandolSong-Regular.otf}[BoldFont=FandolSong-Bold.otf,ItalicFont=FandolKai-Regular.otf]",
    )
    fandol_sans = (
        "FandolHei-Regular.otf",
        r"\setCJKsansfont{FandolHei-Regular.otf}[BoldFont=FandolHei-Bold.otf]",
    )
    fandol_mono = (
        "FandolHei-Regular.otf",
        r"\setCJKmonofont{FandolHei-Regular.otf}",
    )

    if sys_name == "Darwin":
        cjk_main = [
            (
                "Songti SC (+ Kaiti SC)",
                r"\setCJKmainfont{Songti SC}[BoldFont={Songti SC Bold},ItalicFont={Kaiti SC Regular},BoldItalicFont={Kaiti SC Bold}]",
            ),
            (
                "STSong (+ STKaiti)",
                r"\setCJKmainfont{STSong}[BoldFont={STHeiti},ItalicFont={STKaiti}]",
            ),
            fandol_main,
        ]
        cjk_sans = [
            (
                "PingFang SC",
                r"\setCJKsansfont{PingFang SC}[UprightFont={* Regular},BoldFont={* Semibold}]",
            ),
            ("Heiti SC", r"\setCJKsansfont{Heiti SC}"),
            ("STHeiti", r"\setCJKsansfont{STHeiti}"),
            fandol_sans,
        ]
        cjk_mono = [
            (
                "PingFang SC",
                r"\setCJKmonofont{PingFang SC}[UprightFont={* Regular},BoldFont={* Medium}]",
            ),
            ("Heiti SC", r"\setCJKmonofont{Heiti SC}"),
            fandol_mono,
        ]
        latin_main = [
            ("Times New Roman", r"\setmainfont{Times New Roman}"),
            ("Latin Modern Roman", r"\setmainfont{lmroman10-regular.otf}[BoldFont=lmroman10-bold.otf,ItalicFont=lmroman10-italic.otf,BoldItalicFont=lmroman10-bolditalic.otf]"),
        ]
        latin_mono = [
            ("Menlo", r"\setmonofont{Menlo}[Scale=0.92]"),
            ("Monaco", r"\setmonofont{Monaco}[Scale=0.92]"),
            ("Latin Modern Mono", r"\setmonofont{lmmono10-regular.otf}"),
        ]
    elif sys_name == "Windows":
        cjk_main = [
            ("SimSun (+ KaiTi)", r"\setCJKmainfont{SimSun}[BoldFont={Microsoft YaHei Bold},ItalicFont={KaiTi}]"),
            ("Noto Serif CJK SC", r"\setCJKmainfont{Noto Serif CJK SC}"),
            fandol_main,
        ]
        cjk_sans = [
            ("Microsoft YaHei", r"\setCJKsansfont{Microsoft YaHei}[BoldFont={Microsoft YaHei Bold}]"),
            ("SimHei", r"\setCJKsansfont{SimHei}"),
            fandol_sans,
        ]
        cjk_mono = [
            ("Microsoft YaHei", r"\setCJKmonofont{Microsoft YaHei}"),
            ("SimHei", r"\setCJKmonofont{SimHei}"),
            fandol_mono,
        ]
        latin_main = [
            ("Times New Roman", r"\setmainfont{Times New Roman}"),
            ("Latin Modern Roman", r"\setmainfont{lmroman10-regular.otf}[BoldFont=lmroman10-bold.otf,ItalicFont=lmroman10-italic.otf,BoldItalicFont=lmroman10-bolditalic.otf]"),
        ]
        latin_mono = [
            ("Consolas", r"\setmonofont{Consolas}[Scale=0.94]"),
            ("Cascadia Mono", r"\setmonofont{Cascadia Mono}[Scale=0.92]"),
            ("Latin Modern Mono", r"\setmonofont{lmmono10-regular.otf}"),
        ]
    else:
        cjk_main = [
            ("Noto Serif CJK SC", r"\setCJKmainfont{Noto Serif CJK SC}"),
            ("Source Han Serif SC", r"\setCJKmainfont{Source Han Serif SC}"),
            fandol_main,
        ]
        cjk_sans = [
            ("Noto Sans CJK SC", r"\setCJKsansfont{Noto Sans CJK SC}"),
            ("Source Han Sans SC", r"\setCJKsansfont{Source Han Sans SC}"),
            fandol_sans,
        ]
        cjk_mono = [
            ("Noto Sans CJK SC", r"\setCJKmonofont{Noto Sans CJK SC}"),
            ("Source Han Sans SC", r"\setCJKmonofont{Source Han Sans SC}"),
            fandol_mono,
        ]
        latin_main = [
            ("TeX Gyre Termes", r"\setmainfont{texgyretermes-regular.otf}[BoldFont=texgyretermes-bold.otf,ItalicFont=texgyretermes-italic.otf,BoldItalicFont=texgyretermes-bolditalic.otf]"),
            ("Latin Modern Roman", r"\setmainfont{lmroman10-regular.otf}[BoldFont=lmroman10-bold.otf,ItalicFont=lmroman10-italic.otf,BoldItalicFont=lmroman10-bolditalic.otf]"),
        ]
        latin_mono = [
            ("DejaVu Sans Mono", r"\setmonofont{DejaVu Sans Mono}[Scale=0.90]"),
            ("Liberation Mono", r"\setmonofont{Liberation Mono}[Scale=0.92]"),
            ("Latin Modern Mono", r"\setmonofont{lmmono10-regular.otf}"),
        ]

    math_fonts = [
        ("latinmodern-math.otf", r"\setmathfont{latinmodern-math.otf}"),
        ("Latin Modern Math", r"\setmathfont{Latin Modern Math}"),
    ]

    return {
        "cjk_main": cjk_main,
        "cjk_sans": cjk_sans,
        "cjk_mono": cjk_mono,
        "latin_main": latin_main,
        "latin_mono": latin_mono,
        "math": math_fonts,
    }


def probe_single_role(xelatex_bin: str, role: str, snippet: str, is_math: bool = False) -> bool:
    test_doc = [
        r"\documentclass[11pt,UTF8,fontset=none]{ctexart}",
        r"\usepackage{amsmath,amssymb,mathtools}",
        r"\usepackage{fontspec}",
        r"\usepackage{xeCJK}",
    ]
    if is_math:
        test_doc.append(r"\usepackage{unicode-math}")
    test_doc.extend([
        r"\tracinglostchars=3",
        snippet,
        r"\begin{document}",
    ])
    if role.startswith("cjk_main"):
        test_doc.append(r"中文正文测试 \textbf{粗体测试} \textit{楷体强调测试} 123。")
    elif role.startswith("cjk_sans"):
        test_doc.append(r"{\sffamily 中文无衬线标题 \textbf{标题粗体} ABC 123}")
    elif role.startswith("cjk_mono"):
        test_doc.append(r"{\ttfamily 代码中文注释测试 0x1A}")
    elif role.startswith("latin_main"):
        test_doc.append(r"English Serif \textbf{Bold} \textit{Italic} 0123456789.")
    elif role.startswith("latin_mono"):
        test_doc.append(r"\texttt{lw x1, 0(x2) // mono 0123}")
    elif is_math:
        test_doc.append(r"$\int_0^\infty \alpha_i + \beta_j = \sum_{k=1}^n x_k \implies \mathbb{R}^n$")
    test_doc.append(r"\end{document}")

    with tempfile.TemporaryDirectory(prefix="fw-fontprobe-") as tmpd:
        tex_file = Path(tmpd) / "probe.tex"
        tex_file.write_text("\n".join(test_doc), encoding="utf-8")
        proc = subprocess.run(
            [xelatex_bin, "-interaction=nonstopmode", "-halt-on-error", "-no-shell-escape", "probe.tex"],
            cwd=tmpd,
            capture_output=True,
            text=True,
            shell=False,
        )
        if proc.returncode != 0:
            return False
        log_path = Path(tmpd) / "probe.log"
        if not log_path.is_file():
            return False
        log_txt = log_path.read_text(encoding="utf-8", errors="replace")
        if "Missing character:" in log_txt or "fontspec Error" in log_txt:
            return False
        return True


def select_and_verify_fonts(xelatex_bin: str) -> tuple[dict[str, str], str]:
    candidates = build_font_candidates()
    cache_key = hashlib.sha256(
        (platform.platform() + "|" + xelatex_bin + "|" + json.dumps(candidates, ensure_ascii=False)).encode("utf-8")
    ).hexdigest()[:16]
    cache_file = Path(tempfile.gettempdir()) / f"final-week-fonts-{cache_key}.json"

    if cache_file.is_file():
        try:
            cached = json.loads(cache_file.read_text(encoding="utf-8"))
            if isinstance(cached.get("selected"), dict) and isinstance(cached.get("fonts_tex"), str):
                return cached["selected"], cached["fonts_tex"]
        except Exception:
            pass

    selected_names: dict[str, str] = {}
    selected_snippets: list[str] = []

    for role in ("latin_main", "latin_mono", "math", "cjk_main", "cjk_sans", "cjk_mono"):
        picked = None
        for label, snippet in candidates[role]:
            if probe_single_role(xelatex_bin, role, snippet, is_math=(role == "math")):
                picked = (label, snippet)
                break
        if not picked:
            tried = ", ".join(lbl for lbl, _ in candidates[role])
            raise BuildError("fonts", f"字体角色 '{role}' 所有候选均未能通过 XeLaTeX 实测编译（已尝试: {tried}）。")
        selected_names[role] = picked[0]
        selected_snippets.append(picked[1])

    fonts_tex = "\n".join(selected_snippets) + "\n"

    # 第二阶段：完整六角色联合微型测试文档实测编译
    joint_doc = "\n".join([
        r"\documentclass[11pt,UTF8,fontset=none]{ctexart}",
        r"\usepackage{amsmath,amssymb,mathtools}",
        r"\usepackage{fontspec}",
        r"\usepackage{xeCJK}",
        r"\usepackage{unicode-math}",
        r"\tracinglostchars=3",
        fonts_tex,
        r"\begin{document}",
        r"{\sffamily\bfseries 标题中英混排 Cache 与流水线 123}\par",
        r"正文宋体与 English 混排，\textbf{粗体强调}，\textit{斜体楷书}。\par",
        r"\texttt{add x3, x1, x4 \# 代码内中文注释}\par",
        r"$$S(n) = \int_0^1 \frac{\alpha_k + \beta_k}{\sqrt{1+x^2}}\,dx = \begin{pmatrix} 1 & 0 \\ 0 & 1 \end{pmatrix}$$",
        r"\end{document}",
    ])
    with tempfile.TemporaryDirectory(prefix="fw-fontjoint-") as tmpd:
        (Path(tmpd) / "joint.tex").write_text(joint_doc, encoding="utf-8")
        proc = subprocess.run(
            [xelatex_bin, "-interaction=nonstopmode", "-halt-on-error", "-no-shell-escape", "joint.tex"],
            cwd=tmpd,
            capture_output=True,
            text=True,
            shell=False,
        )
        log_txt = (Path(tmpd) / "joint.log").read_text(encoding="utf-8", errors="replace") if (Path(tmpd) / "joint.log").is_file() else ""
        if proc.returncode != 0 or "Missing character:" in log_txt:
            raise BuildError("fonts", "六类字体联合微型文档实测编译未通过，请检查本机字体或 TeX 宏包。")

    try:
        cache_file.write_text(
            json.dumps({"selected": selected_names, "fonts_tex": fonts_tex}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except Exception:
        pass

    return selected_names, fonts_tex


def extract_body_context(body_tex: Path, line_no: int, radius: int = 3) -> str:
    if not body_tex.is_file():
        return ""
    all_lines = body_tex.read_text(encoding="utf-8", errors="replace").splitlines()
    start = max(0, line_no - 1 - radius)
    end = min(len(all_lines), line_no + radius)
    chunk = [f"{idx + 1}: {all_lines[idx]}" for idx in range(start, end)]
    return "\n".join(chunk)


def check_xelatex_log(log_path: Path, body_tex: Path) -> list[dict]:
    if not log_path.is_file():
        raise BuildError("compile_log", "未生成 XeLaTeX 编译日志文件 master.log。")
    log_text = log_path.read_text(encoding="utf-8", errors="replace")

    fatal_issues: list[dict] = []
    minor_overfulls: list[dict] = []

    for m in re.finditer(r"Missing character:.*", log_text):
        fatal_issues.append({"kind": "missing_character", "detail": m.group(0).strip()})

    for pat, label in [
        (r"^! .*", "tex_error"),
        (r".*:\d+: LaTeX Error:.*", "latex_error"),
        (r".*:\d+: Undefined control sequence.*", "undefined_control_sequence"),
        (r"Package fontspec Error:.*", "fontspec_error"),
        (r"LaTeX Font Warning: Font shape .* undefined.*", "font_substitution_warning"),
        (r"LaTeX Warning: Reference .* undefined.*", "undefined_reference"),
        (r"LaTeX Warning: There were undefined references\.", "undefined_references_summary"),
        (r"LaTeX Warning: Label\(s\) may have changed\. Rerun.*", "unconverged_labels"),
        (r"Package rerunfilecheck Warning: File .* has changed.*", "unconverged_outline"),
        (r"Package fancyhdr Warning: \\headheight is too small.*", "fancyhdr_headheight"),
        (r"xdvipdfmx:warning: Object @page\..* already defined.*", "duplicate_anchor"),
        (r"pdfTeX warning \(ext4\): destination with the same identifier.*", "duplicate_destination"),
    ]:
        for m in re.finditer(pat, log_text, flags=re.MULTILINE):
            fatal_issues.append({"kind": label, "detail": m.group(0).strip()})

    for m in re.finditer(
        r"Overfull \\([hv])box \(([0-9.]+)pt too (?:wide|high)\)(?:.*?(?:lines?|at line) (\d+))?",
        log_text,
    ):
        axis, pts_str, line_str = m.group(1), m.group(2), m.group(3)
        pts = float(pts_str)
        ln = int(line_str) if line_str else 0
        rec = {
            "kind": f"overfull_{axis}box",
            "overflow_pt": pts,
            "line": ln,
            "detail": m.group(0).strip(),
        }
        if ln > 0:
            rec["body_context"] = extract_body_context(body_tex, ln)
        if pts > 0.5:
            fatal_issues.append(rec)
        else:
            minor_overfulls.append(rec)

    if fatal_issues:
        raise BuildError(
            "log_quality_gate",
            f"第一层编译日志检查未通过（共发现 {len(fatal_issues)} 项必须修正的问题）。禁止缩小全局字号或跳过检查，请修正对应公式断行、表格拆分或非法字符。",
            {"issues": fatal_issues[:20]},
        )

    return minor_overfulls


def get_pdf_page_count(pdf_path: Path, pdftoppm_bin: str) -> int:
    pdfinfo_bin = find_binary("pdfinfo", optional=True)
    if pdfinfo_bin:
        proc = subprocess.run([pdfinfo_bin, str(pdf_path)], capture_output=True, text=True, shell=False)
        if proc.returncode == 0:
            m = re.search(r"^Pages:\s+(\d+)", proc.stdout, flags=re.MULTILINE)
            if m:
                return int(m.group(1))
    # 回退：读取 master.log 输出页数
    log_path = pdf_path.with_suffix(".log")
    if log_path.is_file():
        txt = log_path.read_text(encoding="utf-8", errors="replace")
        m = re.search(r"Output written on .*?\((\d+) pages?", txt)
        if m:
            return int(m.group(1))
    return 1


def choose_sample_pages(pdf_path: Path, total_pages: int, pdftotext_bin: str | None) -> list[int]:
    if total_pages <= 12:
        return list(range(1, total_pages + 1))

    must_pages: set[int] = {1, 2, total_pages}
    if total_pages >= 3:
        must_pages.add(3)

    if pdftotext_bin:
        proc = subprocess.run([pdftotext_bin, str(pdf_path), "-"], capture_output=True, text=True, shell=False)
        if proc.returncode == 0:
            raw_pages = proc.stdout.split("\f")
            seen_labels: set[str] = set()
            max_line_len_page = (0, 1)
            for idx, ptxt in enumerate(raw_pages, start=1):
                if idx > total_pages:
                    break
                if "目" in ptxt and "录" in ptxt and idx <= 6:
                    must_pages.add(idx)
                    if idx + 1 <= total_pages:
                        must_pages.add(idx + 1)
                for kw in ("本质视角", "方法", "易错点", "例题", "题目分析", "陷阱"):
                    if kw in ptxt and kw not in seen_labels:
                        seen_labels.add(kw)
                        must_pages.add(idx)
                longest = max((len(ln) for ln in ptxt.splitlines()), default=0)
                if longest > max_line_len_page[0]:
                    max_line_len_page = (longest, idx)
            must_pages.add(max_line_len_page[1])

    target_min = 8 if total_pages <= 40 else 12
    step = max(1, total_pages // target_min)
    for p in range(1, total_pages + 1, step):
        must_pages.add(p)

    return sorted(p for p in must_pages if 1 <= p <= total_pages)


def render_sample_pages(pdftoppm_bin: str, pdf_path: Path, pages: list[int], preview_dir: Path) -> list[str]:
    if preview_dir.exists():
        shutil.rmtree(preview_dir)
    preview_dir.mkdir(parents=True, exist_ok=True)

    rendered: list[str] = []
    for p in pages:
        out_prefix = preview_dir / f"page-{p:03d}"
        subprocess.run(
            [
                pdftoppm_bin,
                "-f",
                str(p),
                "-l",
                str(p),
                "-r",
                "150",
                "-png",
                "-singlefile",
                str(pdf_path),
                str(out_prefix),
            ],
            check=True,
            capture_output=True,
            shell=False,
        )
        png_file = out_prefix.with_suffix(".png")
        if not png_file.is_file() or png_file.stat().st_size == 0:
            raise BuildError("visual_render", f"渲染第 {p} 页 PNG 失败。")
        rendered.append(str(png_file))
    return rendered


def run_xelatex_convergence(tools: dict[str, str | None], build_dir: Path, texinputs_env: dict[str, str]) -> None:
    if tools["latexmk"]:
        cmd = [
            tools["latexmk"],
            "-norc",
            "-xelatex",
            "-interaction=nonstopmode",
            "-halt-on-error",
            "-file-line-error",
            "-latexoption=-no-shell-escape",
            "master.tex",
        ]
        proc = subprocess.run(cmd, cwd=build_dir, env=texinputs_env, capture_output=True, text=True, shell=False)
        if proc.returncode != 0:
            log_file = build_dir / "master.log"
            body_tex = build_dir / "body.tex"
            if log_file.is_file():
                check_xelatex_log(log_file, body_tex)
            raise BuildError(
                "compile",
                "latexmk 编译失败。",
                {"stdout_tail": proc.stdout[-2000:], "stderr_tail": proc.stderr[-2000:]},
            )
        return

    # 无 latexmk 环境的 2~5 轮直接 XeLaTeX 收敛回退
    def state_digest() -> str:
        h = hashlib.sha256()
        for ext in (".aux", ".toc", ".out"):
            fp = build_dir / f"master{ext}"
            if fp.is_file():
                h.update(fp.read_bytes())
        return h.hexdigest()

    prev_hash = ""
    converged = False
    for r in range(1, 6):
        proc = subprocess.run(
            [
                tools["xelatex"],
                "-interaction=nonstopmode",
                "-halt-on-error",
                "-file-line-error",
                "-no-shell-escape",
                "master.tex",
            ],
            cwd=build_dir,
            env=texinputs_env,
            capture_output=True,
            text=True,
            shell=False,
        )
        if proc.returncode != 0:
            log_file = build_dir / "master.log"
            if log_file.is_file():
                check_xelatex_log(log_file, build_dir / "body.tex")
            raise BuildError("compile", f"XeLaTeX 第 {r} 轮编译失败。", {"stdout_tail": proc.stdout[-2000:]})
        cur_hash = state_digest()
        log_txt = (build_dir / "master.log").read_text(encoding="utf-8", errors="replace")
        needs_rerun = ("Rerun to get" in log_txt) or ("has changed. Rerun" in log_txt)
        if r >= 2 and cur_hash == prev_hash and not needs_rerun:
            converged = True
            break
        prev_hash = cur_hash

    if not converged:
        raise BuildError("compile", "XeLaTeX 连续编译 5 轮后目录或交叉引用仍未收敛。")


def build_pdf(input_md: Path, metadata_json: Path, output_pdf: Path, preview_dir: Path | None) -> dict:
    if not input_md.is_file():
        raise BuildError("input", f"找不到源 Markdown 文件: {input_md}")

    templates_dir = Path(__file__).resolve().parent
    for req_file in ("master.tex", "header.tex", "cover.tex", "boxes.lua"):
        if not (templates_dir / req_file).is_file():
            raise BuildError("templates", f"技能模板目录缺失核心文件: {templates_dir / req_file}")

    tools = verify_toolchain()
    metadata_tex = load_and_escape_metadata(metadata_json)
    selected_fonts, fonts_tex = select_and_verify_fonts(tools["xelatex"])  # type: ignore[arg-type]

    with tempfile.TemporaryDirectory(prefix="final-week-build-") as tmp_str:
        build_dir = Path(tmp_str)
        (build_dir / "fonts.tex").write_text(fonts_tex, encoding="utf-8")
        (build_dir / "metadata.tex").write_text(metadata_tex, encoding="utf-8")
        shutil.copyfile(templates_dir / "master.tex", build_dir / "master.tex")

        # 单次调用 Pandoc：开启 +raw_html+raw_tex 让 AST 显式识别原始标签/注释，
        # 交由 boxes.lua Pass 1 静默剥离纯 HTML 注释（如 <!--FW_END-->）并报错拦截其他原生 HTML/LaTeX 排版指令
        body_tex = build_dir / "body.tex"
        pandoc_cmd = [
            tools["pandoc"],  # type: ignore[list-item]
            str(input_md.resolve()),
            "--from=markdown-smart+fenced_divs+tex_math_dollars+raw_html+raw_tex-raw_attribute-yaml_metadata_block-pandoc_title_block-latex_macros",
            "--to=latex",
            f"--lua-filter={templates_dir / 'boxes.lua'}",
            "--top-level-division=section",
            "--number-sections",
            "--wrap=none",
            f"--output={body_tex}",
        ]
        p_proc = subprocess.run(pandoc_cmd, cwd=input_md.resolve().parent, capture_output=True, text=True, shell=False)
        if p_proc.returncode != 0:
            raise BuildError(
                "pandoc_ast_filter",
                "Pandoc 语义转换或 boxes.lua 校验未通过。",
                {"stderr": p_proc.stderr.strip(), "stdout": p_proc.stdout.strip()},
            )

        # 通过 TEXINPUTS 只读挂载技能自带 templates 目录与源 Markdown 所在目录（供按需加载 src/figures/ 配图）
        sep = ";" if platform.system() == "Windows" else ":"
        src_dir = str(input_md.resolve().parent)
        orig_texinputs = os.environ.get("TEXINPUTS", "")
        texinputs_val = sep.join([str(build_dir), str(templates_dir), src_dir, orig_texinputs])
        env = dict(os.environ)
        env["TEXINPUTS"] = texinputs_val

        run_xelatex_convergence(tools, build_dir, env)

        compiled_pdf = build_dir / "master.pdf"
        if not compiled_pdf.is_file() or compiled_pdf.stat().st_size == 0:
            raise BuildError("compile", "编译结束但未产出非空的 master.pdf。")

        minor_overfulls = check_xelatex_log(build_dir / "master.log", body_tex)

        total_pages = get_pdf_page_count(compiled_pdf, tools["pdftoppm"])  # type: ignore[arg-type]
        sample_pages = choose_sample_pages(compiled_pdf, total_pages, tools["pdftotext"])

        if preview_dir is None:
            slug = hashlib.sha256(str(output_pdf.resolve()).encode("utf-8")).hexdigest()[:10]
            preview_dir = Path(tempfile.gettempdir()) / f"final-week-preview-{slug}"
        rendered_pngs = render_sample_pages(tools["pdftoppm"], compiled_pdf, sample_pages, preview_dir)  # type: ignore[arg-type]

        # 原子替换输出目标 PDF
        output_pdf.parent.mkdir(parents=True, exist_ok=True)
        staging_pdf = output_pdf.with_name(f".{output_pdf.name}.{os.getpid()}.tmp")
        try:
            shutil.copy2(compiled_pdf, staging_pdf)
            os.replace(staging_pdf, output_pdf)
        finally:
            if staging_pdf.exists():
                staging_pdf.unlink(missing_ok=True)

    return {
        "ok": True,
        "output_pdf": str(output_pdf.resolve()),
        "total_pages": total_pages,
        "fonts_selected": selected_fonts,
        "minor_overfull_le_0_5pt_count": len(minor_overfulls),
        "visual_qa_required": True,
        "preview_dir": str(preview_dir),
        "sampled_physical_pages": sample_pages,
        "preview_pngs": rendered_pngs,
        "next_step": "请逐张查看 preview_pngs 完成十项版面视觉检查；确认无误后删除 preview_dir 临时目录。",
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="final-week 固定样式 PDF 构建与双层质量检查工具（不开放任何样式覆盖参数）"
    )
    parser.add_argument("--input", required=True, help="源 Markdown 文件路径（如 src/lecture.md）")
    parser.add_argument("--metadata", required=True, help="封面与页眉 JSON 文件路径（如 src/metadata.json）")
    parser.add_argument("--output", required=True, help="输出 PDF 文件路径（如 复习讲义-科目.pdf）")
    parser.add_argument(
        "--preview-dir",
        default=None,
        help="可选：指定 150 DPI 页面预览 PNG 的 /tmp 临时存放目录（严禁指向用户科目目录内）",
    )
    args = parser.parse_args()

    input_md = Path(args.input).resolve()
    metadata_json = Path(args.metadata).resolve()
    output_pdf = Path(args.output).resolve()
    preview_dir = Path(args.preview_dir).resolve() if args.preview_dir else None

    if preview_dir is not None:
        # 防止模型误将预览 PNG 输出进用户科目目录造成垃圾文件
        if preview_dir.is_relative_to(output_pdf.parent) or preview_dir.is_relative_to(input_md.parent):
            print(
                json.dumps(
                    {
                        "ok": False,
                        "stage": "preview_dir_guard",
                        "error": "严禁将 --preview-dir 指向用户科目目录或期末复习讲义目录内，预览图必须放在系统 /tmp 目录中。",
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                file=sys.stderr,
            )
            return 2

    try:
        result = build_pdf(input_md, metadata_json, output_pdf, preview_dir)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except BuildError as exc:
        print(
            json.dumps(
                {
                    "ok": False,
                    "stage": exc.stage,
                    "error": exc.message,
                    "details": exc.details,
                },
                ensure_ascii=False,
                indent=2,
            ),
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    sys.exit(main())
