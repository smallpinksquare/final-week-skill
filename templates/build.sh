#!/usr/bin/env bash
# build.sh - 一键编译：讲解.md -> 讲解.pdf (pandoc + xelatex, 中文 ctex)
# 模板用法：拷贝 templates/ 下 4 个文件到项目，只需改下面 TITLE + SRC 两行 + cover.tex 文字。
# tex 全在 header.tex（一次写好），无需重写。

set -e
cd "$(dirname "$0")"

TITLE="【板块名称】"   # ← 页眉标题，改这里
SRC="讲解.md"          # ← 源 markdown 文件名，改这里
OUT="讲解.pdf"         # ← 输出 PDF 文件名，改这里

# 把 TITLE 注入 header.tex 的 @@TITLE@@ 占位符，生成临时头
sed "s/@@TITLE@@/$TITLE/g" header.tex > _header.tex

# Step 1: 生成 tex 文件（不直出 PDF，以便手动控制 xelatex 编译次数）
pandoc "$SRC" \
  -o "_build.tex" \
  --standalone \
  --toc --toc-depth=3 \
  --include-before-body=cover.tex \
  --include-in-header=_header.tex \
  --lua-filter=boxes.lua \
  -V documentclass=ctexart \
  -V CJKmainfont="SimSun" \
  -V CJKsansfont="SimHei" \
  -V CJKoptions="AutoFakeBold=true" \
  -V mainfont="Times New Roman" \
  -V monofont="Consolas" \
  -V fontsize=11pt \
  -V papersize=a4 \
  -V geometry:top=2.5cm,bottom=2.5cm,left=2.4cm,right=2.4cm \
  -V colorlinks=true \
  -V linkcolor=maincolor \
  -V urlcolor=maincolor \
  --highlight-style=tango

# Step 2: 运行 xelatex 3 遍（TOC 交叉引用需多次编译才能正确解析）
for i in 1 2 3; do
  xelatex -interaction=nonstopmode _build.tex
done

# Step 3: 输出最终 PDF
cp _build.pdf "$OUT"

# Step 4: 清理临时文件
rm -f _header.tex _build.tex _build.aux _build.log _build.toc _build.out

echo "Done: $OUT"
