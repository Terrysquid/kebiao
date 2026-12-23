export function bindSheet(grid, selector, refresh, grow = () => false) {
    const feedback = grid.closest("form").querySelector("output")
    grid.onkeydown = event => {
        if (event.key !== "Enter" || event.isComposing || !event.target.matches("input")) return
        event.preventDefault()
        const cell = event.target.closest("td")
        const row = cell.parentElement.sectionRowIndex + (event.shiftKey ? -1 : 1)
        grid.rows[row]?.cells[cell.cellIndex].querySelector("input")?.focus()
    }

    grid.onfocusin = event => {
        if (event.target.matches(selector)) event.target.select()
    }

    grid.onmousedown = event => {
        const source = document.activeElement
        const target = event.target
        if (!event.shiftKey || event.button !== 0 || !grid.contains(source) || !source.matches(selector) || !target.matches(selector)) return
        const column = source.parentElement.cellIndex
        if (source === target || target.parentElement.cellIndex !== column) return
        event.preventDefault()
        const start = source.closest("tr").sectionRowIndex
        const end = target.closest("tr").sectionRowIndex
        for (let i = Math.min(start, end); i <= Math.max(start, end); i++) {
            grid.rows[i].cells[column].firstElementChild.value = source.value
        }
        refresh()
        feedback.textContent = ""
    }

    grid.onpaste = event => {
        if (!event.target.matches(selector)) return
        const text = event.clipboardData.getData("text/plain").replace(/\r\n?/g, "\n")
        if (!/[\t\n]/.test(text)) return
        event.preventDefault()
        const cell = event.target.closest("td")
        const start = cell.parentElement.sectionRowIndex
        const rows = text.replace(/\n$/, "").split("\n").map(line => line.split("\t"))
        const extra = start + rows.length - grid.rows.length
        if (rows.some(row => cell.cellIndex + row.length > 8) || (extra > 0 && !grow(extra))) {
            feedback.className = "error"
            feedback.textContent = "粘贴范围超出表格，请检查起始格和行列数"
            return
        }
        rows.forEach((row, i) => row.forEach((name, j) => {
            grid.rows[start + i].cells[cell.cellIndex + j].firstElementChild.value = name
        }))
        refresh()
        feedback.textContent = ""
    }
}
