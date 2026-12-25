import {fillSchedule, scheduleValues} from "./schedule.js"
import {fillDuty, dutyValues} from "./duty.js"

const address = document.querySelector(".address")
const ip = document.querySelector("#ip")
const port = document.querySelector("#port")
const forms = [...document.forms]
const pages = document.querySelectorAll("nav button")
const students = document.querySelector("#students")
const previous = new Map()
const pending = new Map()
ip.value = location.hostname
port.value = location.port

function addressChanged() {
    return ip.value.trim() !== location.hostname || port.value.trim() !== location.port
}

address.oninput = event => {
    event.target.setCustomValidity("")
    for (const form of forms) syncButton(form)
}

address.onkeydown = event => {
    if (event.key !== "Enter" || event.isComposing) return
    event.preventDefault()
    if (!addressChanged()) return
    const host = ip.value.trim()
    const number = port.value.trim()
    const parts = host.split(".")
    const local = /^(10|127|192\.168|172\.(1[6-9]|2\d|3[01]))\./.test(host)
    const valid = parts.length === 4 && parts.every(n => /^(0|[1-9]\d{0,2})$/.test(n) && Number(n) <= 255)
    if (host !== "localhost" && !(local && valid)) {
        ip.setCustomValidity("请输入本机或局域网 IPv4 地址")
        return ip.reportValidity()
    }
    if (!/^\d{4,5}$/.test(number) || Number(number) < 1024 || Number(number) > 65535) {
        port.setCustomValidity("请输入 1024 至 65535 之间的端口")
        return port.reportValidity()
    }
    if (forms.some(changed) && !confirm("切换白板会丢弃未保存的修改，继续吗？")) return
    location.href = "http://" + host + ":" + number + "/"
}

function addStudent(name = "", date = "") {
    const row = document.querySelector("#student").content.firstElementChild.cloneNode(true)
    row.children[0].value = name
    const birthday = row.children[1]
    birthday.value = date
    birthday.oninput = () => {
        birthday.value = birthday.value.replace(/^(\d{2})(\d{2})$/, "$1-$2")
    }
    row.querySelector("button").onclick = () => {
        row.remove()
        students.closest("form").querySelector("output").textContent = ""
    }
    students.append(row)
    return row.children[0]
}

document.querySelector("#birthdays .add").onclick = () => addStudent().focus()

function syncHex(picker) {
    const hex = picker.nextElementSibling
    hex.value = picker.value
    hex.setCustomValidity("")
}

function fill(form, data) {
    const fields = form.elements
    if (form.id === "schedule") return fillSchedule(data)
    if (form.id === "duty") return fillDuty(data)
    if (form.id !== "birthdays") {
        const {colors, ...settings} = data
        for (const [name, value] of Object.entries(settings)) fields[name].value = value
        for (const [name, color] of Object.entries(colors || {})) {
            fields[name].value = color
            syncHex(fields[name])
        }
    } else {
        fields.enabled.checked = data.enabled
        fields.time.value = data.time
        fields.duration_minutes.value = data.duration_minutes
        students.replaceChildren()
        for (const student of data.students) addStudent(student.name, student.date)
    }
}

function values(form) {
    const fields = form.elements
    if (form.id === "schedule") return scheduleValues()
    if (form.id === "duty") return dutyValues()
    if (form.id === "text") return Object.fromEntries(new FormData(form))
    if (form.id === "display") {
        const {background, text, break_text, ...settings} = Object.fromEntries(new FormData(form))
        return {colors: {background, text, break_text}, ...settings}
    }
    return {
        enabled: fields.enabled.checked,
        time: fields.time.value,
        duration_minutes: fields.duration_minutes.valueAsNumber,
        students: [...students.children].map(row => ({name: row.children[0].value, date: row.children[1].value}))
    }
}

function changed(form) {
    if (pending.has(form)) return pending.get(form)
    if (!previous.has(form)) return false
    return form.matches(":invalid") || JSON.stringify(values(form)) !== previous.get(form).draft
}

function syncButton(form) {
    form.querySelector("button[type=submit]").disabled = form.querySelector("fieldset").disabled || addressChanged()
}

async function update(form, send) {
    if (pending.has(form) || (!send && changed(form))) return
    const fields = form.querySelector("fieldset")
    const feedback = form.querySelector("output")
    const body = send ? {[form.id]: values(form), previous: previous.get(form).data} : null
    pending.set(form, send)
    fields.disabled = true
    syncButton(form)
    feedback.className = ""
    feedback.textContent = send ? "保存中…" : "读取中…"
    try {
        const response = await fetch("/api/" + form.id, send ? {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify(body)
        } : {})
        const result = await response.json()
        if (!response.ok) {
            feedback.className = "error"
            feedback.textContent = result.error
            return
        }
        const data = result[form.id]
        if (!send || form.id === "text" || form.id === "display") fill(form, data)
        fields.disabled = false
        previous.set(form, {data, draft: JSON.stringify(values(form))})
        feedback.textContent = send ? "已保存" : ""
    } catch {
        feedback.className = "error"
        feedback.textContent = "无法连接白板，请刷新重试"
    } finally {
        pending.delete(form)
        fields.disabled = !previous.has(form)
        syncButton(form)
    }
}

for (const form of forms) {
    form.onsubmit = event => {
        event.preventDefault()
        if (!form.querySelector("button[type=submit]").disabled) update(form, true)
    }
    form.oninput = event => {
        const input = event.target
        if (input.type === "color") syncHex(input)
        if (input.matches(".hex")) {
            const color = input.value.trim()
            const valid = /^#?[\da-f]{6}$/i.test(color)
            input.setCustomValidity(valid ? "" : "请输入 6 位十六进制颜色值，例如 #FFF5E1")
            if (valid) input.previousElementSibling.value = "#" + color.slice(-6)
        }
        form.querySelector("output").textContent = ""
    }
}

for (const page of pages) {
    page.onclick = () => {
        const active = document.getElementById(page.dataset.page)
        for (const item of pages) item.removeAttribute("aria-current")
        page.setAttribute("aria-current", "page")
        if (active.hidden) window.scrollTo(0, 0)
        document.title = "Kebiao · " + active.querySelector("legend").textContent
        for (const form of forms) form.hidden = form !== active
        update(active, false)
    }
}
pages[0].click()
