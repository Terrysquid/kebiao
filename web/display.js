const form = document.querySelector("#display")
const fields = form.elements
const pickers = form.querySelectorAll("input[type=color]")
const reset = form.querySelector("#reset-layout")
let defaults

function syncHex(picker) {
    const hex = picker.nextElementSibling
    hex.value = picker.value
    hex.setCustomValidity("")
}

for (const picker of pickers) {
    const hex = picker.nextElementSibling
    picker.oninput = () => syncHex(picker)
    hex.oninput = () => {
        const color = hex.value.trim()
        const valid = /^#?[\da-f]{6}$/i.test(color)
        hex.setCustomValidity(valid ? "" : "请输入 6 位十六进制颜色值，例如 #FFF5E1")
        if (valid) picker.value = "#" + color.slice(-6)
    }
}

function fillLayout(layout) {
    for (const [name, value] of Object.entries(layout)) fields[name].value = value
}

reset.onclick = () => {
    fillLayout(defaults)
    form.querySelector("output").textContent = ""
}

export function fillDisplay(data, options) {
    defaults = options.defaults
    for (const [key, limits] of Object.entries(options.limits)) {
        Object.assign(fields[key], limits)
        fields[key].inputMode = "numeric"
    }
    const font = fields.font_file
    font.replaceChildren(new Option("系统字体", ""))
    for (const file of options.fonts) font.add(new Option(file, file))
    const selected = options.fonts.find(file => file.toLowerCase() === data.font_file.toLowerCase())
    if (data.font_file && !selected) font.add(new Option(data.font_file + "（未找到）", data.font_file))
    font.value = selected || data.font_file
    fields.schedule_side.value = data.schedule_side
    fields.in_class.value = data.in_class
    for (const picker of pickers) {
        picker.value = data.colors[picker.name]
        syncHex(picker)
    }
    fillLayout(data.layout)
}

export function displayValues() {
    const colors = {}
    const layout = {}
    for (const picker of pickers) colors[picker.name] = picker.value
    for (const name of Object.keys(defaults)) {
        const field = fields[name]
        layout[name] = field.type === "number" ? field.valueAsNumber : field.value
    }
    return {
        colors, layout,
        font_file: fields.font_file.value,
        schedule_side: fields.schedule_side.value,
        in_class: fields.in_class.value
    }
}
