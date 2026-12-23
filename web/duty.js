import {bindSheet} from "./sheet.js"

const form = document.querySelector("#duty")
const first = form.querySelector("#monday")
const header = form.querySelector("thead tr")
const grid = form.querySelector("tbody")
const feedback = form.querySelector("output")
const days = [..."一二三四五六日"].map(day => "周" + day)
const day = 86400000
const week = 7 * day
const lastMonday = Date.parse("9999-12-27")

const tasks = days.map(label => {
    const cell = document.createElement("th")
    const title = document.createElement("span")
    const input = document.createElement("input")
    cell.scope = "col"
    input.title = label + "分工"
    input.setAttribute("aria-label", input.title)
    input.placeholder = label
    input.oninput = () => {
        const task = input.value.trim()
        title.textContent = task ? label + "/" + task : label
    }
    input.onfocus = () => input.select()
    input.onkeydown = event => {
        if (event.key !== "Enter" || event.isComposing) return
        event.preventDefault()
        input.blur()
    }
    cell.append(title, input)
    header.insertBefore(cell, header.lastElementChild)
    return input
})

function currentMonday() {
    const now = new Date()
    return Date.UTC(now.getFullYear(), now.getMonth(), now.getDate() - (now.getDay() + 6) % 7)
}

function monthDay(time) {
    const date = new Date(time)
    return (date.getUTCMonth() + 1) + "月" + date.getUTCDate() + "日"
}

function setMonday(row, start) {
    const date = new Date(start).toISOString().slice(0, 10)
    row.dataset.monday = date
    row.cells[0].textContent = monthDay(start) + " – " + monthDay(start + 6 * day)
    row.cells[0].title = date
    days.forEach((label, i) => {
        row.cells[i + 1].firstElementChild.setAttribute("aria-label", date + " " + label)
    })
}

function addWeek(start, names = []) {
    const row = grid.insertRow()
    const dates = document.createElement("th")
    dates.scope = "row"
    row.append(dates)
    for (let i = 0; i < days.length; i++) {
        const input = document.createElement("input")
        input.value = names[i] ?? ""
        row.insertCell().append(input)
    }
    setMonday(row, start)
    const remove = document.createElement("button")
    remove.type = "button"
    remove.textContent = "×"
    remove.title = "删除这一周"
    remove.setAttribute("aria-label", remove.title)
    remove.onclick = () => {
        row.remove()
        refreshDates()
        feedback.textContent = ""
    }
    row.insertCell().append(remove)
}

function refreshDates() {
    const start = first.valueAsNumber
    first.setCustomValidity("")
    if (!first.value) return
    if (new Date(start).getUTCDay() !== 1) {
        first.setCustomValidity("请选择周一")
        return
    }
    if (start + (grid.rows.length - 1) * week > lastMonday) {
        first.setCustomValidity("最后一周超出可用日期范围")
        return
    }
    for (const row of grid.rows) setMonday(row, start + row.sectionRowIndex * week)
}

first.oninput = refreshDates

function extend(count) {
    if (!first.reportValidity()) return false
    const start = first.valueAsNumber + grid.rows.length * week
    if (start + (count - 1) * week > lastMonday) return false
    for (let i = 0; i < count; i++) addWeek(start + i * week)
    return true
}

form.querySelector("#add-week").onclick = () => {
    if (!extend(1)) return
    feedback.textContent = ""
    grid.lastElementChild.querySelector("input").focus()
}

bindSheet(grid, "input", () => {}, extend)

export function fillDuty(data) {
    tasks.forEach((input, i) => {
        input.value = data.tasks[i]
        input.oninput()
    })
    grid.replaceChildren()
    const dates = Object.keys(data.weeks).sort()
    const start = dates.length ? Date.parse(dates[0]) : currentMonday()
    const end = dates.length ? Date.parse(dates.at(-1)) : start
    first.valueAsNumber = start
    for (let time = start; time <= end; time += week) {
        addWeek(time, data.weeks[new Date(time).toISOString().slice(0, 10)])
    }
}

export function dutyValues() {
    const weeks = {}
    for (const row of grid.rows) {
        weeks[row.dataset.monday] = [...row.querySelectorAll("input")].map(input => input.value.trim() || null)
    }
    return {tasks: tasks.map(input => input.value.trim()), weeks}
}
