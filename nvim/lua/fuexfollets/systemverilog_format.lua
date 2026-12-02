local M = {}

M.LINE_WIDTH = 100

local IDENT = "[%a_][%w_$]*"
local OPENER_PATTERNS = {
    "^%s*" .. IDENT .. "[%w_$:.]*%s+" .. IDENT .. "%s*%[?[^%]%(]*%]?%s*%($",
    "^%s*" .. IDENT .. "[%w_$:.]*%s*#%($",
    "^%s*" .. IDENT .. "[%w_$:.]*%s*#%(.*%)%s*" .. IDENT .. "%s*%($",
    "^%s*%)%s*" .. IDENT .. "%s*%($",
}

local function is_opener(line)
    if line:find("//", 1, true) or line:find("/*", 1, true) then
        return false
    end
    for _, pat in ipairs(OPENER_PATTERNS) do
        if line:match(pat) then
            return true
        end
    end
    return false
end

local function balanced(line)
    local _, opens = line:gsub("%(", "")
    local _, closes = line:gsub("%)", "")
    return opens == closes
end

local function indent_of(line)
    return line:match("^(%s*)")
end

-- Verible always breaks instances with 2+ connections; re-join those that fit.
function M.join_short_instances(lines, limit)
    local i = 1
    while i <= #lines do
        local joined_line = nil
        local last = i
        if is_opener(lines[i]) then
            local body = {}
            local j = i + 1
            while j <= #lines
                and lines[j]:match("^%s*%.")
                and not lines[j]:find("//", 1, true)
                and not lines[j]:find("/*", 1, true)
                and balanced(lines[j]) do
                body[#body + 1] = vim.trim(lines[j])
                j = j + 1
            end
            local closer = lines[j]
            local well_formed = #body > 0
                and closer ~= nil
                and closer:match("^%s*%)")
                and not closer:find("//", 1, true)
                and not closer:find("/*", 1, true)
                and indent_of(closer) == indent_of(lines[i])
            if well_formed then
                for k, b in ipairs(body) do
                    local has_comma = b:sub(-1) == ","
                    if (k < #body) ~= has_comma then
                        well_formed = false
                    end
                end
            end
            if well_formed then
                local candidate = lines[i] .. table.concat(body, " ") .. vim.trim(closer)
                if vim.fn.strdisplaywidth(candidate) <= limit then
                    joined_line = candidate
                    last = j
                end
            end
        end
        if joined_line then
            for _ = i, last - 1 do
                table.remove(lines, i)
            end
            lines[i] = joined_line
        else
            i = i + 1
        end
    end
    return lines
end

local function verible_path()
    local exe = vim.fn.exepath("verible-verilog-format")
    if exe ~= "" then
        return exe
    end
    local mason = vim.fn.stdpath("data") .. "/mason/bin/verible-verilog-format"
    if vim.fn.executable(mason) == 1 then
        return mason
    end
    return nil
end

function M.format(bufnr)
    bufnr = bufnr or vim.api.nvim_get_current_buf()
    local exe = verible_path()
    if not exe then
        vim.notify("verible-verilog-format not found", vim.log.levels.ERROR)
        return
    end

    local old = vim.api.nvim_buf_get_lines(bufnr, 0, -1, false)
    local result = vim.system({
        exe,
        "--column_limit=" .. M.LINE_WIDTH,
        "--stdin_name=" .. vim.api.nvim_buf_get_name(bufnr),
        "-",
    }, { stdin = table.concat(old, "\n") .. "\n", text = true }):wait()

    if result.code ~= 0 then
        vim.notify("verible-verilog-format failed:\n" .. (result.stderr or ""), vim.log.levels.ERROR)
        return
    end

    local new = vim.split(result.stdout, "\n", { plain = true })
    if new[#new] == "" then
        table.remove(new)
    end
    new = M.join_short_instances(new, M.LINE_WIDTH)

    if vim.deep_equal(old, new) then
        return
    end
    local view = vim.fn.winsaveview()
    vim.api.nvim_buf_set_lines(bufnr, 0, -1, false, new)
    vim.fn.winrestview(view)
end

M.filetypes = { verilog = true, systemverilog = true }

return M
