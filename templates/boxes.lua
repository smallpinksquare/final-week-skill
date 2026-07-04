-- boxes.lua — pandoc lua filter
-- 把 fenced div ::: essence / ::: method / ::: pitfall / ::: example 包成 LaTeX 色块环境
-- 框标题（本质视角/方法/易错点/例）由 header.tex 的 tcolorbox 自动加，md 里不用写。
-- md 用法：
--   ::: essence
--   ……本质视角内容……
--   :::
--   ::: pitfall
--   ……易错点内容……
--   :::
-- 非 LaTeX 输出原样保留 div，不影响。

local envs = { essence = true, method = true, pitfall = true, example = true }

function Div(el)
  local c = el.classes[1]
  if c and envs[c] then
    local out = { pandoc.RawBlock("latex", "\\begin{" .. c .. "}") }
    for _, b in ipairs(el.content) do out[#out + 1] = b end
    out[#out + 1] = pandoc.RawBlock("latex", "\\end{" .. c .. "}")
    return out
  end
  return el
end
