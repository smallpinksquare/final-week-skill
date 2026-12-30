-- boxes.lua — final-week 严格语义校验与排版组件转换过滤器
-- 职责：
-- 1. 仅允许 1~3 级标题（拦截 4 级及更深标题）
-- 2. 仅允许 6 种规定语义 Div（essence/method/pitfall/example/analysis/trap）
-- 3. 拦截提示框嵌套、连续堆放 3 个及以上提示框、提示框内放表格或超长整章内容
-- 4. 将代码块统一转换为无彩色高亮、自动折行的纯文本灰底框
-- 5. 将不超过 6 列的表格统一转换为固定列宽自动折行、带浅蓝灰居中表头的 booktabs + longtable

local allowed_divs = {
  essence = "本质视角",
  method = "方法",
  pitfall = "易错点",
  example = "例题",
  analysis = "题目分析",
  trap = "陷阱"
}

local function abort_filter(msg)
  io.stderr:write("[boxes.lua Error] " .. msg .. "\n")
  os.exit(2)
end

-- 1. 校验标题层级
function Header(el)
  if el.level > 3 then
    abort_filter(string.format(
      "禁止使用 %d 级标题（最多允许 1~3 级标题），请改用列表或段首粗体: %s",
      el.level, pandoc.utils.stringify(el)
    ))
  end
  return el
end

-- 2. 校验顶层连续提示框数量（禁止连续 3 个及以上并列）
function Pandoc(doc)
  local streak = 0
  for _, blk in ipairs(doc.blocks) do
    if blk.t == "Div" and blk.classes[1] and allowed_divs[blk.classes[1]] then
      streak = streak + 1
      if streak >= 3 then
        abort_filter("禁止连续堆放 3 个及以上提示框，请在框间补充正文过渡或合并同类提示。")
      end
    else
      streak = 0
    end
  end
  return doc
end

-- 3. 校验并转换六种规定语义提示框
function Div(el)
  local c = el.classes[1]
  if not c or not allowed_divs[c] then
    abort_filter(string.format(
      "未授权的 Div 标签 '%s'（仅允许 essence / method / pitfall / example / analysis / trap）",
      tostring(c)
    ))
  end

  local total_chars = utf8.len(pandoc.utils.stringify(el)) or 0
  if total_chars > 1400 then
    abort_filter(string.format(
      "单个 '%s' 提示框字符数达 %d（上限 1400），禁止把整节正文或超长综合大题全塞进一个框里，请将主体拆回普通正文。",
      c, total_chars
    ))
  end

  pandoc.walk_block(el, {
    Div = function(inner)
      local ic = inner.classes[1]
      if ic then
        abort_filter("禁止在提示框内部嵌套另一个 Div 或提示框。")
      end
    end,
    Header = function(h)
      abort_filter(string.format(
        "禁止在提示框内部使用章节标题（检测到 %d 级标题 '%s'），框内小分点请用粗体或列表。",
        h.level, pandoc.utils.stringify(h)
      ))
    end,
    Table = function(_)
      abort_filter("禁止在提示框内部放置表格（longtable 在盒内会破坏分页），请将表格移至提示框外部正文区域。")
    end
  })

  local out = {
    pandoc.RawBlock("latex", "\\needspace{5\\baselineskip}\\begin{" .. c .. "}")
  }
  for _, b in ipairs(el.content) do
    out[#out + 1] = b
  end
  out[#out + 1] = pandoc.RawBlock("latex", "\\end{" .. c .. "}")
  return out
end

-- 4. 代码块统一渲染为低干扰灰底细框纯文本容器（自动折行、禁止执行内部 TeX 命令）
function CodeBlock(el)
  local safe_text = el.text:gsub("\\end{Verbatim}", "\\end {Verbatim}")
  local latex = table.concat({
    "\\needspace{4\\baselineskip}\\begin{fwcodebox}",
    "\\begin{Verbatim}[fontsize=\\fontsize{9pt}{13pt}\\selectfont,breaklines=true,breakanywhere=true,tabsize=4]",
    safe_text,
    "\\end{Verbatim}",
    "\\end{fwcodebox}"
  }, "\n")
  return pandoc.RawBlock("latex", latex)
end

-- 辅助：估算单元格可见视觉宽度（中文字符计 2.0，ASCII 计 1.05）
local function visual_width(blocks)
  local s = pandoc.utils.stringify(blocks)
  local w = 0
  local ok = pcall(function()
    for _, code in utf8.codes(s) do
      if code > 127 then
        w = w + 2.0
      else
        w = w + 1.05
      end
    end
  end)
  if not ok then
    w = #s * 1.2
  end
  return w
end

-- 辅助：将单元格内部 Blocks 转换为单格安全的 LaTeX 文本
local function blocks_to_latex(blocks)
  local doc = pandoc.Pandoc(blocks)
  local tex = pandoc.write(doc, "latex")
  tex = tex:gsub("^%s+", ""):gsub("%s+$", "")
  tex = tex:gsub("\n\n+", "\\newline ")
  return tex
end

-- 5. 表格统一转换为无竖线、固定列宽自动折行、带浅蓝灰居中表头的 booktabs + longtable
function Table(tbl)
  local ncols = #tbl.colspecs
  if ncols == 0 then return tbl end
  if ncols > 6 then
    abort_filter(string.format(
      "表格列数为 %d（超过上限 6 列），请拆分为上下两张表或改用分组列表。",
      ncols
    ))
  end

  local max_w = {}
  for i = 1, ncols do max_w[i] = 4.0 end

  local function scan_rows(rows, weight_boost)
    for _, row in ipairs(rows) do
      for i, cell in ipairs(row.cells) do
        if i <= ncols then
          local cw = visual_width(cell.contents) * (weight_boost or 1.0)
          if cw > max_w[i] then max_w[i] = cw end
        end
      end
    end
  end

  if tbl.head and tbl.head.rows then
    scan_rows(tbl.head.rows, 1.15)
  end
  for _, body in ipairs(tbl.bodies) do
    scan_rows(body.body, 1.0)
  end

  -- 阻尼比例分配，防止单个长文本列挤压短列，并确保 \sum w_i <= \linewidth - 2n\tabcolsep
  local eff_w = {}
  local sum_w = 0.0
  for i = 1, ncols do
    eff_w[i] = math.min(max_w[i], 14.0) + math.sqrt(math.max(0.0, max_w[i] - 14.0)) * 2.2
    sum_w = sum_w + eff_w[i]
  end

  local col_defs = {}
  local ratios = {}
  local ratio_sum = 0.0
  for i = 1, ncols do
    if i < ncols then
      local r = math.floor((eff_w[i] / sum_w) * 1000 + 0.5) / 1000.0
      ratios[i] = r
      ratio_sum = ratio_sum + r
    else
      ratios[i] = math.max(0.08, 1.0 - ratio_sum)
    end
    local align = tbl.colspecs[i][1]
    local prefix = ">{\\raggedright\\arraybackslash}"
    if align == "AlignRight" then
      prefix = ">{\\raggedleft\\arraybackslash}"
    elseif align == "AlignCenter" then
      prefix = ">{\\centering\\arraybackslash}"
    end
    col_defs[#col_defs + 1] = string.format(
      "%sp{\\dimexpr %.3f\\linewidth - 2\\tabcolsep\\relax}",
      prefix, ratios[i]
    )
  end

  local lines = {}
  lines[#lines + 1] = "\\needspace{8\\baselineskip}"
  lines[#lines + 1] = "{\\fontsize{10pt}{15pt}\\selectfont\\setlength{\\aboverulesep}{0pt}\\setlength{\\belowrulesep}{0pt}\\renewcommand{\\arraystretch}{1.25}"
  lines[#lines + 1] = "\\begin{longtable}[]{" .. table.concat(col_defs, "") .. "}"

  local caption_tex = ""
  if tbl.caption and tbl.caption.long and #tbl.caption.long > 0 then
    caption_tex = blocks_to_latex(tbl.caption.long)
  end
  if caption_tex ~= "" then
    lines[#lines + 1] = "\\caption{\\fontsize{9.5pt}{14pt}\\selectfont\\color{mutedcolor}" .. caption_tex .. "}\\\\"
  end

  local head_row_lines = {}
  if tbl.head and tbl.head.rows and #tbl.head.rows > 0 then
    for _, row in ipairs(tbl.head.rows) do
      local cells_tex = {}
      for i = 1, ncols do
        local cell = row.cells[i]
        local ctex = cell and blocks_to_latex(cell.contents) or ""
        cells_tex[#cells_tex + 1] = "\\rule[-1.1ex]{0pt}{3.5ex}{\\sffamily\\bfseries\\color{bodycolor}" .. ctex .. "}"
      end
      head_row_lines[#head_row_lines + 1] = "\\rowcolor{theadbg}" .. table.concat(cells_tex, " & ") .. " \\\\"
    end
  end

  if #head_row_lines > 0 then
    lines[#lines + 1] = "\\specialrule{0.8pt}{0pt}{0pt}"
    for _, hl in ipairs(head_row_lines) do lines[#lines + 1] = hl end
    lines[#lines + 1] = "\\specialrule{0.4pt}{0pt}{3pt}"
    lines[#lines + 1] = "\\endfirsthead"

    lines[#lines + 1] = "\\specialrule{0.8pt}{0pt}{0pt}"
    for _, hl in ipairs(head_row_lines) do lines[#lines + 1] = hl end
    lines[#lines + 1] = "\\specialrule{0.4pt}{0pt}{3pt}"
    lines[#lines + 1] = "\\endhead"
  else
    lines[#lines + 1] = "\\specialrule{0.8pt}{0pt}{3pt}"
    lines[#lines + 1] = "\\endfirsthead"
    lines[#lines + 1] = "\\specialrule{0.8pt}{0pt}{3pt}"
    lines[#lines + 1] = "\\endhead"
  end

  lines[#lines + 1] = "\\specialrule{0.8pt}{3pt}{0pt}"
  lines[#lines + 1] = "\\endfoot"

  for _, body in ipairs(tbl.bodies) do
    local nrows = #body.body
    for r_idx, row in ipairs(body.body) do
      local cells_tex = {}
      for i = 1, ncols do
        local cell = row.cells[i]
        local ctex = cell and blocks_to_latex(cell.contents) or ""
        cells_tex[#cells_tex + 1] = ctex
      end
      if r_idx < nrows then
        lines[#lines + 1] = table.concat(cells_tex, " & ") .. " \\\\[3pt]"
        lines[#lines + 1] = "\\arrayrulecolor{rulecolor}\\specialrule{0.3pt}{1pt}{3pt}\\arrayrulecolor{bodycolor}"
      else
        lines[#lines + 1] = table.concat(cells_tex, " & ") .. " \\\\"
      end
    end
  end

  lines[#lines + 1] = "\\end{longtable}}"
  return pandoc.RawBlock("latex", table.concat(lines, "\n"))
end
