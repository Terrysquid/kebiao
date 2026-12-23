import {bindSheet} from "./sheet.js"

const form = document.querySelector("#schedule")
const grid = form.querySelector("tbody")
const days = [...form.querySelectorAll("[data-day]")]
const newTime = form.querySelector("#new-time")
const overrides = form.querySelector("#overrides")
const breaks = form.querySelector("#breaks")
const feedback = form.querySelector("output")

function addEntry(list, template, value) {
    const row = document.querySelector(template).content.firstElementChild.cloneNode(true)
    row.children[0].value = value
    row.querySelector("button").onclick = () => {
        row.remove()
        checkEntries(list)
        feedback.textContent = ""
    }
    list.append(row)
    return row
}

function addOverride(date = "", target = "") {
    const row = addEntry(overrides, "#override", date)
    const select = row.querySelector("select")
    select.add(new Option("请选择", ""))
    for (const day of days) select.add(new Option(day.textContent, day.dataset.day))
    select.add(new Option("放假", "holiday"))
    select.value = target
    return row.children[0]
}

function addBreak(name = "", visible = false) {
    const row = addEntry(breaks, "#break", name)
    row.children[1].checked = visible
    return row.children[0]
}

function checkEntries(list) {
    const seen = new Set()
    const message = list === overrides ? "该日期已有调课安排" : "休息时段名称重复"
    for (const row of list.children) {
        const input = row.children[0]
        const value = input.value.trim()
        input.setCustomValidity(value && seen.has(value) ? message : "")
        seen.add(value)
    }
    if (list === breaks) {
        for (const cell of grid.querySelectorAll(".course")) {
            cell.classList.toggle("pause", seen.has(cell.value.trim()))
        }
    }
}

form.querySelector("#add-override").onclick = () => addOverride().focus()
form.querySelector("#add-break").onclick = () => addBreak().focus()
overrides.oninput = () => checkEntries(overrides)
breaks.oninput = () => checkEntries(breaks)
form.querySelector("details").addEventListener("invalid", event => event.currentTarget.open = true, true)

function addPeriod(start, courses, index = -1) {
    const row = grid.insertRow(index)
    const time = document.createElement("input")
    time.type = "time"
    time.required = true
    time.value = start
    time.readOnly = start === "00:00"
    time.setAttribute("aria-label", "开始时间")
    row.insertCell().append(time)
    days.forEach((day, i) => {
        const input = document.createElement("input")
        input.className = "course"
        input.value = courses[i] ?? ""
        input.setAttribute("aria-label", day.textContent + " " + start)
        row.insertCell().append(input)
    })
    const actions = row.insertCell()
    if (!time.readOnly) {
        const remove = document.createElement("button")
        remove.type = "button"
        remove.title = "删除时间点"
        remove.setAttribute("aria-label", "删除时间点")
        remove.textContent = "×"
        remove.onclick = () => {
            row.remove()
            checkTimes()
            feedback.textContent = ""
        }
        actions.append(remove)
    }
    return row
}

function checkTimes() {
    let previous = ""
    for (const input of grid.querySelectorAll("[type=time]")) {
        input.setCustomValidity(input.value && input.value <= previous ? "开始时间必须晚于上一行" : "")
        previous = input.value
    }
}

function insertPeriod() {
    const start = newTime.value
    newTime.setCustomValidity(start ? "" : "请选择开始时间")
    if (!newTime.reportValidity()) {
        newTime.setCustomValidity("")
        return
    }
    const times = [...grid.querySelectorAll("[type=time]")]
    if (times.some(input => !input.reportValidity())) return
    if (times.some(input => input.value === start)) {
        newTime.setCustomValidity("该时间点已存在")
        return newTime.reportValidity()
    }
    const index = times.filter(input => input.value < start).length
    const courses = [...grid.rows[index - 1].querySelectorAll(".course")].map(input => input.value)
    const row = addPeriod(start, courses, index)
    newTime.value = ""
    checkEntries(breaks)
    feedback.textContent = ""
    row.querySelector(".course").focus()
}

form.querySelector("#insert").onclick = insertPeriod
newTime.oninput = () => newTime.setCustomValidity(newTime.value ? "请先插入时间点或清空此项" : "")
newTime.onkeydown = event => {
    if (event.key === "Enter") {
        event.preventDefault()
        insertPeriod()
    }
}

grid.oninput = event => {
    const input = event.target
    if (input.type === "time") {
        checkTimes()
        input.closest("tr").querySelectorAll(".course").forEach((cell, i) => {
            cell.setAttribute("aria-label", days[i].textContent + " " + input.value)
        })
    } else {
        const pause = [...breaks.children].some(row => row.children[0].value.trim() === input.value.trim())
        input.classList.toggle("pause", pause)
    }
}

bindSheet(grid, ".course", () => checkEntries(breaks))

export function fillSchedule(data) {
    grid.replaceChildren()
    breaks.replaceChildren()
    overrides.replaceChildren()
    data.periods.forEach((start, i) => addPeriod(start, days.map(day => data.week[day.dataset.day][i])))
    for (const [date, target] of Object.entries(data.overrides)) addOverride(date, target)
    for (const name of data.breaks) addBreak(name, data.visible_breaks.includes(name))
    checkEntries(breaks)
}

export function scheduleValues() {
    const rows = [...grid.rows]
    const periods = rows.map(row => row.cells[0].firstElementChild.value)
    const week = {}
    days.forEach((day, i) => {
        week[day.dataset.day] = rows.map(row => row.cells[i + 1].firstElementChild.value.trim() || null)
    })
    const pauses = [...breaks.children]
    return {
        periods, week,
        breaks: pauses.map(row => row.children[0].value.trim()),
        visible_breaks: pauses.filter(row => row.children[1].checked).map(row => row.children[0].value.trim()),
        overrides: Object.fromEntries([...overrides.children].map(row => [row.children[0].value, row.children[1].value]))
    }
}
